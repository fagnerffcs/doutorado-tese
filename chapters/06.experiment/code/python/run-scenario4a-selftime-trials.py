#!/usr/bin/env python3
import argparse
import atexit
import csv
from datetime import datetime, timezone
import json
import random
import re
import subprocess
import time
import urllib.parse
import urllib.request

NUM_TRIALS = 30
RANDOM_SEED = 42
TIMEOUT_SECONDS = 300
POLLING_INTERVAL_SECONDS = 4
INITIAL_PROPAGATION_SLEEP = 3
APP_NAMESPACE = "otel-demo"
MONITORING_NAMESPACE = "monitoring"
CHAOS_NAMESPACE = "chaos-mesh"
RESULTS_FILE = "scenario4a_selftime_trials.csv"
EVIDENCE_LOG_FILE = "scenario4a_selftime_evidence_audit.jsonl"

TARGET_POOL = ["payment", "cart", "shipping", "currency"]
SEARCH_POOL = ["frontend", "checkout", "payment", "cart", "shipping", "currency"]

pf_tempo = None
tempo_port = 3200
tempo_endpoint = f"http://localhost:{tempo_port}"

STRICT_PEER_PATTERNS = {
    "payment": re.compile(r"(?:paymentservice|oteldemo\.paymentservice|payment:8080|payment\.otel-demo|/charge)", re.IGNORECASE),
    "shipping": re.compile(r"(?:shippingservice|oteldemo\.shippingservice|shipping:8080|shipping\.otel-demo|get-quote|getquote|ship-order|shiporder)", re.IGNORECASE),
    "currency": re.compile(r"(?:currencyservice|oteldemo\.currencyservice|currency:8080|currency\.otel-demo|currencyservice/convert|/convert)", re.IGNORECASE),
    "cart": re.compile(r"(?:cartservice|oteldemo\.cartservice|cart:8080|cart\.otel-demo|getcart|additem|emptycart)", re.IGNORECASE)
}

IGNORED_EXTERNAL_PEERS = re.compile(r"(?:flagd|quote:8080|otel-collector|jaeger|kafka|valkey|redis)", re.IGNORECASE)


def run_cmd(cmd, timeout=15):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def ensure_port_forward(force_restart=False):
    global pf_tempo
    if force_restart and pf_tempo is not None:
        try:
            pf_tempo.terminate()
        except Exception:
            pass
        pf_tempo = None

    if pf_tempo is None or pf_tempo.poll() is not None:
        subprocess.run(f"fuser -k {tempo_port}/tcp 2>/dev/null", shell=True, timeout=5)
        pf_tempo = subprocess.Popen(
            ["kubectl", "port-forward", "svc/tempo", f"{tempo_port}:3200", "-n", MONITORING_NAMESPACE],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        time.sleep(2)


def stop_port_forward():
    if pf_tempo:
        try:
            pf_tempo.terminate()
        except Exception:
            pass


atexit.register(stop_port_forward)


def ensure_cluster_stability():
    print("[HEALTH-CHECK] Validating Tempo endpoint readiness...", flush=True)
    for attempt in range(6):
        try:
            ensure_port_forward(force_restart=(attempt > 0))
            req = urllib.request.Request(f"{tempo_endpoint}/ready")
            with urllib.request.urlopen(req, timeout=3) as resp:
                if resp.status == 200:
                    print("[HEALTH-CHECK] Tempo is live and healthy.", flush=True)
                    return True
        except Exception:
            time.sleep(3)
    return False


def wait_for_workload_recovery():
    for svc in TARGET_POOL:
        run_cmd(f"kubectl rollout status deployment/{svc} -n {APP_NAMESPACE} --timeout=30s 2>/dev/null", timeout=35)


def build_balanced_trial_schedule(num_trials, seed=RANDOM_SEED):
    rng = random.Random(seed)
    chaos_types = ["network-delay", "pod-kill", "cpu-stress"]
    all_combinations = [(t, c) for c in chaos_types for t in TARGET_POOL]
    schedule = []
    while len(schedule) < num_trials:
        block = list(all_combinations)
        rng.shuffle(block)
        schedule.extend(block)
    schedule = schedule[:num_trials]
    rng.shuffle(schedule)
    return schedule


def is_exact_target_pod(pod_name, labels, target_service):
    pod_lower = pod_name.lower()
    if any(ex in pod_lower for ex in ("valkey", "redis", "load-generator", "loadgenerator", "frontend-proxy")):
        return False
    for k in ("app.kubernetes.io/component", "app.kubernetes.io/name", "opentelemetry.io/name", "app"):
        if labels.get(k, "").lower() == target_service:
            return True
    return pod_lower == target_service or pod_lower.startswith(f"{target_service}-")


def resolve_target_pods(target_service):
    res = run_cmd(f"kubectl get pods -n {APP_NAMESPACE} --field-selector=status.phase=Running -o json 2>/dev/null")
    matched_pods, l_key, l_val = [], None, None
    if res and res.stdout:
        try:
            data = json.loads(res.stdout)
            for item in data.get("items", []):
                pod_name = item.get("metadata", {}).get("name", "")
                labels = item.get("metadata", {}).get("labels", {})
                if is_exact_target_pod(pod_name, labels, target_service):
                    matched_pods.append(pod_name)
                    for k in ("app.kubernetes.io/name", "app.kubernetes.io/component", "app"):
                        if labels.get(k, "").lower() == target_service:
                            l_key, l_val = k, labels[k]
                            break
        except Exception:
            pass
    return matched_pods, l_key, l_val


def generate_chaos_manifest(target_service, chaos_type):
    pods, l_key, l_val = resolve_target_pods(target_service)
    if pods:
        pod_list_yaml = "\n".join([f"        - {p}" for p in pods])
        selector_block = f"""  selector:
    namespaces:
      - {APP_NAMESPACE}
    pods:
      {APP_NAMESPACE}:
{pod_list_yaml}"""
    elif l_key and l_val:
        selector_block = f"""  selector:
    namespaces:
      - {APP_NAMESPACE}
    labelSelectors:
      "{l_key}": "{l_val}\""""
    else:
        selector_block = f"""  selector:
    namespaces:
      - {APP_NAMESPACE}
    labelSelectors:
      app.kubernetes.io/name: {target_service}"""

    if chaos_type == "network-delay":
        return f"""apiVersion: chaos-mesh.org/v1alpha1
kind: NetworkChaos
metadata:
  name: dynamic-network-delay
  namespace: {APP_NAMESPACE}
spec:
  action: delay
  mode: all
{selector_block}
  delay:
    latency: "2000ms"
    jitter: "100ms"
  direction: to
  duration: "180s"
"""
    elif chaos_type == "pod-kill":
        return f"""apiVersion: chaos-mesh.org/v1alpha1
kind: PodChaos
metadata:
  name: dynamic-pod-kill
  namespace: {APP_NAMESPACE}
spec:
  action: pod-kill
  mode: one
{selector_block}
"""
    elif chaos_type == "cpu-stress":
        return f"""apiVersion: chaos-mesh.org/v1alpha1
kind: StressChaos
metadata:
  name: dynamic-cpu-stress
  namespace: {APP_NAMESPACE}
spec:
  mode: one
{selector_block}
  stressors:
    cpu:
      workers: 2
      load: 100
  duration: "180s"
"""


def clean_cluster():
    res = run_cmd(f"kubectl delete networkchaos,podchaos,stresschaos --all -n {APP_NAMESPACE} --ignore-not-found --timeout=10s 2>/dev/null", timeout=15)
    if res is None or res.returncode != 0:
        for kind in ("networkchaos", "podchaos", "stresschaos"):
            rem = run_cmd(f"kubectl get {kind} -n {APP_NAMESPACE} -o jsonpath='{{.items[*].metadata.name}}' 2>/dev/null", timeout=5)
            if rem and rem.stdout.strip():
                for name in rem.stdout.strip().split():
                    run_cmd(f"kubectl patch {kind}/{name} -n {APP_NAMESPACE} --type=merge -p '{{\"metadata\":{{\"finalizers\":[]}}}}' 2>/dev/null", timeout=5)
        run_cmd(f"kubectl delete networkchaos,podchaos,stresschaos --all -n {APP_NAMESPACE} --ignore-not-found --timeout=5s 2>/dev/null", timeout=10)


def inject_chaos_manifest(manifest_path):
    for attempt in range(1, 5):
        res = run_cmd(f"kubectl create -f {manifest_path}", timeout=15)
        if res and res.returncode == 0:
            return True
        clean_cluster()
        run_cmd(f"kubectl rollout status deployment/chaos-controller-manager -n {CHAOS_NAMESPACE} --timeout=20s 2>/dev/null", timeout=25)
        time.sleep(3)
    return False


def prime_tempo_baseline(seen_traces):
    ensure_port_forward()
    now = time.time()
    start_sec = int(now - 90)
    end_sec = int(now) + 2
    for svc in SEARCH_POOL:
        for q in [
            {"tags": f"service.name={svc}", "minDuration": "600ms", "start": start_sec, "end": end_sec, "limit": 30},
            {"tags": f"service.name={svc} status=error", "start": start_sec, "end": end_sec, "limit": 30},
            {"tags": f"service.name={svc} error=true", "start": start_sec, "end": end_sec, "limit": 30}
        ]:
            url = f"{tempo_endpoint}/api/search?{urllib.parse.urlencode(q)}"
            try:
                req = urllib.request.Request(url, headers={"Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=3) as resp:
                    for t in json.loads(resp.read().decode()).get("traces", []):
                        tid = t.get("traceID")
                        if tid:
                            seen_traces.add(tid.lower())
            except Exception:
                pass


def calculate_exclusive_self_time(span, spans_dict):
    children_intervals = [
        [spans_dict[cid]["start"], spans_dict[cid]["end"]]
        for cid in span["children"] if cid in spans_dict
    ]
    if not children_intervals:
        return span["duration"]
    children_intervals.sort(key=lambda x: x[0])
    merged = [children_intervals[0]]
    for current in children_intervals[1:]:
        prev = merged[-1]
        if current[0] <= prev[1]:
            prev[1] = max(prev[1], current[1])
        else:
            merged.append(current)
    children_duration_ms = sum(m[1] - m[0] for m in merged) / 1e6
    return max(0.0, span["duration"] - children_duration_ms)


def resolve_client_span_peer(service_name, span_name, span_attrs_dict):
    peer_fields = " ".join([
        span_name,
        span_attrs_dict.get("rpc.service", ""),
        span_attrs_dict.get("rpc.method", ""),
        span_attrs_dict.get("net.peer.name", ""),
        span_attrs_dict.get("server.address", ""),
        span_attrs_dict.get("http.url", ""),
        span_attrs_dict.get("url.full", "")
    ]).lower()
    if IGNORED_EXTERNAL_PEERS.search(peer_fields):
        return "IGNORED_EXTERNAL"
    for target, pat in STRICT_PEER_PATTERNS.items():
        if target not in service_name and pat.search(peer_fields):
            return target
    return None


def isolate_root_cause_from_trace(trace_id, t0_epoch_sec):
    ensure_port_forward()
    url = f"{tempo_endpoint}/api/traces/{trace_id}"
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            trace_json = json.loads(resp.read().decode())
    except Exception:
        return None

    batches = trace_json.get("batches", [])
    if not batches:
        return None

    spans = {}
    strict_t0_ns = int(t0_epoch_sec * 1e9)

    for batch in batches:
        service_name = "unknown"
        for attr in batch.get("resource", {}).get("attributes", []):
            if attr.get("key") == "service.name":
                service_name = attr.get("value", {}).get("stringValue", "unknown").lower()

        for scope_span in batch.get("scopeSpans", []):
            for span in scope_span.get("spans", []):
                span_id = span.get("spanId")
                start = int(span.get("startTimeUnixNano", 0))
                end = int(span.get("endTimeUnixNano", 0))
                dur_ms = (end - start) / 1e6
                status_code = span.get("status", {}).get("code")
                is_err = (status_code == 2 or status_code == "STATUS_CODE_ERROR")

                attr_dict = {}
                for a in span.get("attributes", []):
                    k = a.get("key", "")
                    val_obj = a.get("value", {})
                    v = str(val_obj.get("stringValue") or val_obj.get("intValue") or val_obj.get("boolValue") or "")
                    if k and v:
                        attr_dict[k] = v

                err_type = attr_dict.get("error.type", "")
                rpc_status = attr_dict.get("rpc.response.status_code", "OK")
                if err_type in ("500", "502", "503", "504") or rpc_status not in ("OK", "0", ""):
                    is_err = True

                spans[span_id] = {
                    "span_id": span_id, "service": service_name, "name": span.get("name", ""),
                    "kind": str(span.get("kind", "")), "attrs": attr_dict, "parent": span.get("parentSpanId"),
                    "start": start, "end": end, "duration": dur_ms, "is_error": is_err, "children": []
                }

    for span_id, s in spans.items():
        pid = s["parent"]
        if pid and pid in spans:
            spans[pid]["children"].append(span_id)

    error_candidates = []
    for s in spans.values():
        s["self_time"] = round(calculate_exclusive_self_time(s, spans), 2)
        if s["start"] < strict_t0_ns:
            continue
        if s["is_error"]:
            peer_target = resolve_client_span_peer(s["service"], s["name"], s["attrs"])
            if peer_target == "IGNORED_EXTERNAL":
                continue
            elif peer_target in TARGET_POOL:
                error_candidates.append((peer_target, s, "client_rpc_error_to_peer"))
            elif "CLIENT" not in s["kind"].upper() and s["kind"] != "3":
                for t in TARGET_POOL:
                    if t in s["service"] and "valkey" not in s["service"]:
                        error_candidates.append((t, s, "service_error_span"))

    if error_candidates:
        error_candidates.sort(key=lambda x: x[1]["self_time"], reverse=True)
        chosen_target, chosen_span, reason = error_candidates[0]
        return {
            "culprit": chosen_target,
            "modality": "TEMPO_TRACE_ERROR",
            "evidence_id": f"trace:{trace_id}/span:{chosen_span['span_id']}",
            "summary": f"{reason} on {chosen_span['service']} ({chosen_span['name']}) self={chosen_span['self_time']:.1f}ms",
            "self_time_ms": chosen_span["self_time"]
        }

    max_self_time = 0.0
    culprit_target = None
    culprit_span = None
    attribution_mode = ""

    for s in spans.values():
        if s["start"] < strict_t0_ns or s["self_time"] < 1500.0:
            continue
        matched_target = None
        mode = ""
        peer_target = resolve_client_span_peer(s["service"], s["name"], s["attrs"])
        if peer_target == "IGNORED_EXTERNAL":
            continue
        elif peer_target in TARGET_POOL:
            matched_target, mode = peer_target, "l4_client_wait_self_time"
        elif "CLIENT" not in s["kind"].upper() and s["kind"] != "3":
            for t in TARGET_POOL:
                if t in s["service"] and "valkey" not in s["service"]:
                    matched_target, mode = t, "direct_self_time"
                    break
        if matched_target and s["self_time"] > max_self_time:
            max_self_time, culprit_target, culprit_span, attribution_mode = s["self_time"], matched_target, s, mode

    if culprit_target and culprit_span:
        return {
            "culprit": culprit_target,
            "modality": "TEMPO_SELF_TIME",
            "evidence_id": f"trace:{trace_id}/span:{culprit_span['span_id']}",
            "summary": f"{attribution_mode} isolated {culprit_target} self_time={max_self_time:.1f}ms",
            "self_time_ms": max_self_time
        }
    return None


def search_tempo_anomalies(t0_epoch_sec, seen_traces):
    ensure_port_forward()
    candidates = []
    start_sec = int(t0_epoch_sec)
    end_sec = int(time.time()) + 2
    for svc in SEARCH_POOL:
        for q in [
            {"tags": f"service.name={svc}", "minDuration": "1500ms", "start": start_sec, "end": end_sec, "limit": 10},
            {"tags": f"service.name={svc} status=error", "start": start_sec, "end": end_sec, "limit": 10},
            {"tags": f"service.name={svc} error=true", "start": start_sec, "end": end_sec, "limit": 10}
        ]:
            url = f"{tempo_endpoint}/api/search?{urllib.parse.urlencode(q)}"
            try:
                req = urllib.request.Request(url, headers={"Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=3) as resp:
                    for t in json.loads(resp.read().decode()).get("traces", []):
                        tid = t.get("traceID", "").lower()
                        if tid and tid not in seen_traces:
                            seen_traces.add(tid)
                            candidates.append(tid)
            except Exception:
                pass
    return candidates


def run_selftime_only_rca_agent(t0, seen_traces):
    """
    Scenario 4a' (Tempo-only + Exclusive Self-Time + L4/L7 Peer Attribution):
    Isolates the contribution of self-time decomposition without Loki or Prometheus.
    """
    attempt = 0
    tempo_self_time_votes = {t: 0 for t in TARGET_POOL}

    while (time.time() - t0) < TIMEOUT_SECONDS:
        attempt += 1
        elapsed = int(time.time() - t0)
        print(f"      [POLL #{attempt}] Elapsed: {elapsed}s. Scanning Tempo (Self-Time only)...", flush=True)

        for tid in search_tempo_anomalies(t0, seen_traces):
            verdict = isolate_root_cause_from_trace(tid, t0)
            if not verdict:
                continue
            c_target = verdict["culprit"]
            if verdict["modality"] == "TEMPO_TRACE_ERROR":
                return verdict, time.time() - t0
            tempo_self_time_votes[c_target] += 1
            if tempo_self_time_votes[c_target] >= 2 or verdict.get("self_time_ms", 0.0) >= 1800.0:
                return verdict, time.time() - t0

        time.sleep(POLLING_INTERVAL_SECONDS)

    return None, TIMEOUT_SECONDS


def main():
    parser = argparse.ArgumentParser(description="Scenario 4a': Tempo-only with Exclusive Self-Time")
    parser.add_argument("--seed", type=int, default=RANDOM_SEED, help="Factorial block schedule seed (default: 42)")
    args = parser.parse_args()
    seed = args.seed
    results_file = RESULTS_FILE if seed == RANDOM_SEED else f"scenario4a_selftime_trials_seed{seed}.csv"
    evidence_file = EVIDENCE_LOG_FILE if seed == RANDOM_SEED else f"scenario4a_selftime_evidence_audit_seed{seed}.jsonl"

    print("======================================================================", flush=True)
    print(f"  EXPERIMENT SCENARIO 4a': TEMPO-ONLY + EXCLUSIVE SELF-TIME (SEED={seed})", flush=True)
    print("======================================================================", flush=True)

    ensure_port_forward()
    seen_traces = set()
    trial_schedule = build_balanced_trial_schedule(NUM_TRIALS, seed=seed)

    with open(results_file, mode="w", newline="") as f_csv, \
         open(evidence_file, mode="w") as f_audit:
        writer = csv.writer(f_csv)
        writer.writerow([
            "trial_id", "scenario", "chaos_type", "ground_truth",
            "diagnosed_target", "t0_epoch", "mttdiag_seconds",
            "accuracy", "censored", "detection_modality",
            "evidence_id", "evidence_summary"
        ])

        trial = 1
        while trial <= NUM_TRIALS:
            print(f"\n[Trial {trial:02d}/{NUM_TRIALS}] Starting execution cycle...", flush=True)
            ensure_cluster_stability()
            clean_cluster()
            wait_for_workload_recovery()
            time.sleep(20)
            prime_tempo_baseline(seen_traces)

            selected_target, selected_chaos = trial_schedule[trial - 1]
            with open("/tmp/current_chaos.yaml", "w") as m:
                m.write(generate_chaos_manifest(selected_target, selected_chaos))

            if not inject_chaos_manifest("/tmp/current_chaos.yaml"):
                continue

            t0 = time.time()
            time.sleep(INITIAL_PROPAGATION_SLEEP)
            verdict, elapsed_time = run_selftime_only_rca_agent(t0, seen_traces)

            if verdict is None or elapsed_time >= TIMEOUT_SECONDS:
                final_mttdiag, accuracy, censored = float(TIMEOUT_SECONDS), 0, True
                diagnosed_service, modality, evidence_id, evidence_summary = "inconclusive", "NONE_TIMEOUT", "", ""
            else:
                final_mttdiag = round(elapsed_time, 2)
                diagnosed_service = verdict["culprit"]
                accuracy = 1 if diagnosed_service == selected_target else 0
                censored = False
                modality = verdict["modality"]
                evidence_id = verdict["evidence_id"]
                evidence_summary = verdict["summary"]

            writer.writerow([
                trial, "Scenario_4a_Prime_SelfTime", selected_chaos, selected_target,
                diagnosed_service, round(t0, 3), final_mttdiag, accuracy, censored,
                modality, evidence_id, evidence_summary
            ])
            f_csv.flush()
            f_audit.write(json.dumps({
                "trial_id": trial, "chaos_type": selected_chaos, "ground_truth": selected_target,
                "diagnosed_target": diagnosed_service, "accuracy": accuracy, "censored": censored,
                "mttdiag_seconds": final_mttdiag, "modality": modality,
                "evidence_id": evidence_id, "evidence_summary": evidence_summary
            }) + "\n")
            f_audit.flush()
            trial += 1

    clean_cluster()
    print(f"\n[OK] Scenario 4a' completed. Results saved to {results_file}", flush=True)


if __name__ == "__main__":
    main()
