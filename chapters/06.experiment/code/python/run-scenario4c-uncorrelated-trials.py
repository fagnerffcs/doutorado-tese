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
RESULTS_FILE = "scenario4c_uncorrelated_trials.csv"
EVIDENCE_LOG_FILE = "scenario4c_evidence_audit.jsonl"

TARGET_POOL = ["payment", "cart", "shipping", "currency"]
SEARCH_POOL = ["frontend", "checkout", "payment", "cart", "shipping", "currency"]

pf_tempo = None
pf_loki = None
pf_prom = None
tempo_port = 3200
loki_port = 3100
prom_port = 9090
tempo_endpoint = f"http://localhost:{tempo_port}"
loki_endpoint = f"http://localhost:{loki_port}"
prom_endpoint = f"http://localhost:{prom_port}"

CRITICAL_LOG_PATTERNS = [
    re.compile(r"rpc error:\s*code\s*=\s*(?:Unavailable|DeadlineExceeded|Internal|Canceled|Unknown)", re.IGNORECASE),
    re.compile(r"context deadline exceeded|deadline_exceeded", re.IGNORECASE),
    re.compile(r"connection refused|reset by peer|broken pipe|\beof\b|transport is closing|connection closed", re.IGNORECASE),
    re.compile(r"http\s*(?:status)?\s*5\d{2}|status[_\s]*code[=:\s]*5\d{2}", re.IGNORECASE),
    re.compile(r"failed to (?:call|charge|convert|ship|get|empty|add|place|prepare)", re.IGNORECASE),
    re.compile(r"panic|fatal|sigterm|sigkill|killed|\boom\b|unhealthy|shutting down|terminated", re.IGNORECASE)
]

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


def ensure_port_forwards(force_restart=False):
    global pf_tempo, pf_loki, pf_prom
    if force_restart:
        stop_port_forwards()
        pf_tempo = pf_loki = pf_prom = None

    for attr, svc, port in [
        ("tempo", "svc/tempo", tempo_port),
        ("loki", "svc/loki", loki_port),
        ("prom", "svc/kube-prometheus-stack-prometheus", prom_port)
    ]:
        proc = globals()[f"pf_{attr}"]
        if proc is None or proc.poll() is not None:
            subprocess.run(f"fuser -k {port}/tcp 2>/dev/null", shell=True, timeout=5)
            target_port = 3200 if attr == "tempo" else (3100 if attr == "loki" else 9090)
            globals()[f"pf_{attr}"] = subprocess.Popen(
                ["kubectl", "port-forward", svc, f"{port}:{target_port}", "-n", MONITORING_NAMESPACE],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            time.sleep(1)


def stop_port_forwards():
    for proc in (pf_tempo, pf_loki, pf_prom):
        if proc:
            try:
                proc.terminate()
            except Exception:
                pass


atexit.register(stop_port_forwards)


def ensure_cluster_stability():
    for attempt in range(6):
        try:
            ensure_port_forwards(force_restart=(attempt > 0))
            with urllib.request.urlopen(urllib.request.Request(f"{tempo_endpoint}/ready"), timeout=3) as rt, \
                 urllib.request.urlopen(urllib.request.Request(f"{loki_endpoint}/ready"), timeout=3) as rl, \
                 urllib.request.urlopen(urllib.request.Request(f"{prom_endpoint}/-/ready"), timeout=3) as rp:
                if rt.status == 200 and rl.status == 200 and rp.status == 200:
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


def pod_matches_target(pod_name, target_service):
    pod_lower = pod_name.lower()
    if any(ex in pod_lower for ex in ("valkey", "redis", "load-generator", "loadgenerator")):
        return False
    return pod_lower == target_service or pod_lower.startswith(f"{target_service}-")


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
            for item in json.loads(res.stdout).get("items", []):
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
    for _ in range(4):
        res = run_cmd(f"kubectl create -f {manifest_path}", timeout=15)
        if res and res.returncode == 0:
            return True
        clean_cluster()
        run_cmd(f"kubectl rollout status deployment/chaos-controller-manager -n {CHAOS_NAMESPACE} --timeout=20s 2>/dev/null", timeout=25)
        time.sleep(3)
    return False


def query_prometheus_cpu_rates():
    ensure_port_forwards()
    prom_rates = {t: 0.0 for t in TARGET_POOL}
    for promql in [
        f'max by (pod) (irate(container_cpu_usage_seconds_total{{namespace="{APP_NAMESPACE}",pod!=""}}[1m])) * 1000',
        f'max by (pod) (rate(container_cpu_usage_seconds_total{{namespace="{APP_NAMESPACE}",pod!=""}}[45s])) * 1000'
    ]:
        url = f"{prom_endpoint}/api/v1/query?{urllib.parse.urlencode({'query': promql})}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=3) as resp:
                for item in json.loads(resp.read().decode()).get("data", {}).get("result", []):
                    pod_name = item.get("metric", {}).get("pod", "").lower()
                    val_mcpu = float(item.get("value", [0, "0"])[1])
                    for target in TARGET_POOL:
                        if pod_matches_target(pod_name, target):
                            prom_rates[target] = max(prom_rates[target], val_mcpu)
        except Exception:
            pass
    return {t: round(prom_rates[t], 2) for t in TARGET_POOL}


def query_prometheus_pod_resets(t0_epoch_sec, baseline_pods):
    ensure_port_forwards()
    for metric_name, promql in [
        ("increase(kube_pod_container_status_restarts_total[1m])", f'max by (pod) (increase(kube_pod_container_status_restarts_total{{namespace="{APP_NAMESPACE}"}}[1m]))'),
        ("kube_pod_start_time", f'max by (pod) (kube_pod_start_time{{namespace="{APP_NAMESPACE}"}})'),
        ("container_start_time_seconds", f'max by (pod) (container_start_time_seconds{{namespace="{APP_NAMESPACE}",pod!=""}})')
    ]:
        url = f"{prom_endpoint}/api/v1/query?{urllib.parse.urlencode({'query': promql})}"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=3) as resp:
                for item in json.loads(resp.read().decode()).get("data", {}).get("result", []):
                    pod_name = item.get("metric", {}).get("pod", "").lower()
                    val = float(item.get("value", [0, "0"])[1])
                    for target in TARGET_POOL:
                        if not pod_matches_target(pod_name, target):
                            continue
                        if "restarts_total" in metric_name and val >= 0.5:
                            return target, f"promql:{metric_name}[{pod_name}]={val:.1f}"
                        if "start_time" in metric_name and val >= (t0_epoch_sec - 1.0):
                            return target, f"promql:{metric_name}[{pod_name}]={int(val)}"
                        if baseline_pods.get(target) and pod_name not in baseline_pods[target]:
                            return target, f"promql:new_pod_series[{pod_name}]"
        except Exception:
            pass
    return None


def snapshot_prometheus_active_pods():
    ensure_port_forwards()
    active_pods = {t: set() for t in TARGET_POOL}
    promql = f'count by (pod) (container_cpu_usage_seconds_total{{namespace="{APP_NAMESPACE}",pod!=""}})'
    url = f"{prom_endpoint}/api/v1/query?{urllib.parse.urlencode({'query': promql})}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=3) as resp:
            for item in json.loads(resp.read().decode()).get("data", {}).get("result", []):
                pod_name = item.get("metric", {}).get("pod", "").lower()
                for target in TARGET_POOL:
                    if pod_matches_target(pod_name, target):
                        active_pods[target].add(pod_name)
    except Exception:
        pass
    return active_pods


def fetch_loki_window(start_sec, end_sec, seen_logs, strict_t0_sec=None):
    ensure_port_forwards()
    start_ns, end_ns = int(start_sec * 1e9), int(end_sec * 1e9)
    min_valid_ns = int(strict_t0_sec * 1e9) if strict_t0_sec else start_ns
    logql = f'{{namespace="{APP_NAMESPACE}"}} |~ "(?i)(rpc error|unavailable|deadline|refused|reset|eof|closing|failed to|panic|fatal|oom|killed|sigterm|shutting down|500|502|503|504|error)"'
    url = f"{loki_endpoint}/loki/api/v1/query_range?{urllib.parse.urlencode({'query': logql, 'start': str(start_ns), 'end': str(end_ns), 'limit': 400, 'direction': 'backward'})}"
    log_events = []
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=4) as resp:
            for stream in json.loads(resp.read().decode()).get("data", {}).get("result", []):
                labels = stream.get("stream", {})
                pod_label = labels.get("pod", "").lower()
                source_service = " ".join([labels.get("app_kubernetes_io_name", ""), labels.get("app", ""), pod_label, labels.get("container", ""), labels.get("service_name", "")]).lower()
                if any(ex in pod_label for ex in ("valkey", "redis", "load-generator", "loadgenerator")):
                    continue
                for ts_ns, line in stream.get("values", []):
                    if int(ts_ns) < min_valid_ns:
                        continue
                    sig_key = f"{ts_ns}:{hash(line)}"
                    if sig_key in seen_logs:
                        continue
                    seen_logs.add(sig_key)
                    if IGNORED_EXTERNAL_PEERS.search(line) or not any(p.search(line) for p in CRITICAL_LOG_PATTERNS):
                        continue
                    matched_targets = [t for t, pat in STRICT_PEER_PATTERNS.items() if pat.search(line) and t not in source_service]
                    if not matched_targets:
                        matched_targets = [t for t in TARGET_POOL if pod_matches_target(pod_label, t) or t in source_service]
                    for t in matched_targets:
                        log_events.append({"target": t, "timestamp_ns": ts_ns, "source_pod": labels.get("pod", source_service), "excerpt": line.strip()[:160]})
    except Exception:
        pass
    return log_events


def prime_baselines(seen_traces, seen_logs):
    ensure_port_forwards()
    now = time.time()
    start_sec, end_sec = int(now - 90), int(now) + 2
    for svc in SEARCH_POOL:
        for q in [
            {"tags": f"service.name={svc}", "minDuration": "600ms", "start": start_sec, "end": end_sec, "limit": 30},
            {"tags": f"service.name={svc} status=error", "start": start_sec, "end": end_sec, "limit": 30},
            {"tags": f"service.name={svc} error=true", "start": start_sec, "end": end_sec, "limit": 30}
        ]:
            url = f"{tempo_endpoint}/api/search?{urllib.parse.urlencode(q)}"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=3) as resp:
                    for t in json.loads(resp.read().decode()).get("traces", []):
                        if t.get("traceID"):
                            seen_traces.add(t["traceID"].lower())
            except Exception:
                pass
    _ = fetch_loki_window(now - 30, now, seen_logs)
    return query_prometheus_cpu_rates(), snapshot_prometheus_active_pods()


def calculate_exclusive_self_time(span, spans_dict):
    children_intervals = [[spans_dict[cid]["start"], spans_dict[cid]["end"]] for cid in span["children"] if cid in spans_dict]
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
    return max(0.0, span["duration"] - sum(m[1] - m[0] for m in merged) / 1e6)


def resolve_client_span_peer(service_name, span_name, span_attrs_dict):
    peer_fields = " ".join([
        span_name, span_attrs_dict.get("rpc.service", ""), span_attrs_dict.get("rpc.method", ""),
        span_attrs_dict.get("net.peer.name", ""), span_attrs_dict.get("server.address", ""),
        span_attrs_dict.get("http.url", ""), span_attrs_dict.get("url.full", "")
    ]).lower()
    if IGNORED_EXTERNAL_PEERS.search(peer_fields):
        return "IGNORED_EXTERNAL"
    for target, pat in STRICT_PEER_PATTERNS.items():
        if target not in service_name and pat.search(peer_fields):
            return target
    return None


def isolate_root_cause_from_trace(trace_id, t0_epoch_sec):
    ensure_port_forwards()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{tempo_endpoint}/api/traces/{trace_id}", headers={"Accept": "application/json"}), timeout=4) as resp:
            trace_json = json.loads(resp.read().decode())
    except Exception:
        return None
    batches = trace_json.get("batches", [])
    if not batches:
        return None
    spans, strict_t0_ns = {}, int(t0_epoch_sec * 1e9)
    for batch in batches:
        service_name = "unknown"
        for attr in batch.get("resource", {}).get("attributes", []):
            if attr.get("key") == "service.name":
                service_name = attr.get("value", {}).get("stringValue", "unknown").lower()
        for scope_span in batch.get("scopeSpans", []):
            for span in scope_span.get("spans", []):
                span_id = span.get("spanId")
                start, end = int(span.get("startTimeUnixNano", 0)), int(span.get("endTimeUnixNano", 0))
                status_code = span.get("status", {}).get("code")
                is_err = (status_code == 2 or status_code == "STATUS_CODE_ERROR")
                attr_dict = {
                    a.get("key", ""): str(a.get("value", {}).get("stringValue") or a.get("value", {}).get("intValue") or a.get("value", {}).get("boolValue") or "")
                    for a in span.get("attributes", []) if a.get("key")
                }
                if attr_dict.get("error.type", "") in ("500", "502", "503", "504") or attr_dict.get("rpc.response.status_code", "OK") not in ("OK", "0", ""):
                    is_err = True
                spans[span_id] = {
                    "span_id": span_id, "service": service_name, "name": span.get("name", ""),
                    "kind": str(span.get("kind", "")), "attrs": attr_dict, "parent": span.get("parentSpanId"),
                    "start": start, "end": end, "duration": (end - start) / 1e6, "is_error": is_err, "children": []
                }
    for span_id, s in spans.items():
        if s["parent"] and s["parent"] in spans:
            spans[s["parent"]]["children"].append(span_id)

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
            "culprit": chosen_target, "modality": "TEMPO_TRACE_ERROR",
            "evidence_id": f"trace:{trace_id}/span:{chosen_span['span_id']}",
            "summary": f"{reason} on {chosen_span['service']} self={chosen_span['self_time']:.1f}ms",
            "self_time_ms": chosen_span["self_time"]
        }

    max_self_time, culprit_target, culprit_span, attribution_mode = 0.0, None, None, ""
    for s in spans.values():
        if s["start"] < strict_t0_ns or s["self_time"] < 1500.0:
            continue
        matched_target, mode = None, ""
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
            "culprit": culprit_target, "modality": "TEMPO_SELF_TIME",
            "evidence_id": f"trace:{trace_id}/span:{culprit_span['span_id']}",
            "summary": f"{attribution_mode} isolated {culprit_target} self_time={max_self_time:.1f}ms",
            "self_time_ms": max_self_time
        }
    return None


def search_tempo_anomalies(t0_epoch_sec, seen_traces):
    ensure_port_forwards()
    candidates, start_sec, end_sec = [], int(t0_epoch_sec), int(time.time()) + 2
    for svc in SEARCH_POOL:
        for q in [
            {"tags": f"service.name={svc}", "minDuration": "1500ms", "start": start_sec, "end": end_sec, "limit": 10},
            {"tags": f"service.name={svc} status=error", "start": start_sec, "end": end_sec, "limit": 10},
            {"tags": f"service.name={svc} error=true", "start": start_sec, "end": end_sec, "limit": 10}
        ]:
            url = f"{tempo_endpoint}/api/search?{urllib.parse.urlencode(q)}"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=3) as resp:
                    for t in json.loads(resp.read().decode()).get("traces", []):
                        tid = t.get("traceID", "").lower()
                        if tid and tid not in seen_traces:
                            seen_traces.add(tid)
                            candidates.append(tid)
            except Exception:
                pass
    return candidates


def run_uncorrelated_rca_agent(t0, seen_traces, seen_logs, baseline_cpu, baseline_pods):
    """
    Scenario 4c (Uncorrelated Single-Pillar Detectors):
    Runs Loki-only, Prometheus-only, and Tempo-only detectors independently
    without cross-pillar correlation (no Loki->Tempo pivot, no PromQL+Loki check,
    no Loki boost in Tempo voting).
    """
    attempt = 0
    last_loki_ts = t0
    loki_hit_counts = {t: 0 for t in TARGET_POOL}
    loki_first_evidence = {}
    tempo_self_time_votes = {t: 0 for t in TARGET_POOL}
    prom_sustained_hits = {t: 0 for t in TARGET_POOL}

    while (time.time() - t0) < TIMEOUT_SECONDS:
        attempt += 1
        now = time.time()
        elapsed = int(now - t0)
        print(f"      [POLL #{attempt}] Elapsed: {elapsed}s. Scanning 3 independent pillars (4c)...", flush=True)

        # 1. Independent Loki-only detector
        log_events = fetch_loki_window(last_loki_ts - 2, now + 1, seen_logs, strict_t0_sec=t0)
        last_loki_ts = now
        for ev in log_events:
            t = ev["target"]
            loki_hit_counts[t] += 1
            if t not in loki_first_evidence:
                loki_first_evidence[t] = ev

        top_log_target = max(loki_hit_counts, key=loki_hit_counts.get)
        if loki_hit_counts[top_log_target] >= 2:
            ev = loki_first_evidence[top_log_target]
            return {
                "culprit": top_log_target, "modality": "LOKI_ONLY",
                "evidence_id": f"loki_ns:{ev['timestamp_ns']}/pod:{ev['source_pod']}",
                "summary": f"Independent Loki pattern ({loki_hit_counts[top_log_target]} hits): {ev['excerpt']}"
            }, time.time() - t0

        # 2. Independent Prometheus-only detector (pod resets + CPU saturation)
        prom_reset = query_prometheus_pod_resets(t0, baseline_pods)
        if prom_reset and elapsed >= 8:
            t_culprit, prom_ev_id = prom_reset
            return {
                "culprit": t_culprit, "modality": "PROMETHEUS_ONLY_RESET",
                "evidence_id": prom_ev_id,
                "summary": f"Independent Prometheus pod reset on {t_culprit} ({prom_ev_id})"
            }, time.time() - t0

        if elapsed >= 6:
            current_cpu = query_prometheus_cpu_rates()
            best_cpu_target = max(TARGET_POOL, key=lambda t: current_cpu.get(t, 0.0) - baseline_cpu.get(t, 0.0))
            for t in TARGET_POOL:
                delta_mcpu = current_cpu.get(t, 0.0) - baseline_cpu.get(t, 0.0)
                if t == best_cpu_target and (delta_mcpu >= 120.0 or current_cpu.get(t, 0.0) >= 250.0):
                    prom_sustained_hits[t] += 1
                    if prom_sustained_hits[t] >= 2:
                        return {
                            "culprit": t, "modality": "PROMETHEUS_ONLY_CPU",
                            "evidence_id": f"promql:container_cpu_usage_seconds_total[{t}]",
                            "summary": f"Independent Prometheus CPU saturation on {t} (delta=+{delta_mcpu:.1f}mCPU)"
                        }, time.time() - t0
                else:
                    prom_sustained_hits[t] = max(0, prom_sustained_hits[t] - 1)

        # 3. Independent Tempo-only detector (no Loki hit boost)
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
    parser = argparse.ArgumentParser(description="Scenario 4c: Uncorrelated Single-Pillar Detectors")
    parser.add_argument("--seed", type=int, default=RANDOM_SEED, help="Factorial block schedule seed (default: 42)")
    args = parser.parse_args()
    seed = args.seed
    results_file = RESULTS_FILE if seed == RANDOM_SEED else f"scenario4c_uncorrelated_trials_seed{seed}.csv"
    evidence_file = EVIDENCE_LOG_FILE if seed == RANDOM_SEED else f"scenario4c_evidence_audit_seed{seed}.jsonl"

    print("======================================================================", flush=True)
    print(f"  EXPERIMENT SCENARIO 4c: UNCORRELATED SINGLE-PILLAR DETECTORS (SEED={seed})", flush=True)
    print("======================================================================", flush=True)

    ensure_port_forwards()
    seen_traces, seen_logs = set(), set()
    trial_schedule = build_balanced_trial_schedule(NUM_TRIALS, seed=seed)

    with open(results_file, mode="w", newline="") as f_csv, open(evidence_file, mode="w") as f_audit:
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
            baseline_cpu, baseline_pods = prime_baselines(seen_traces, seen_logs)

            selected_target, selected_chaos = trial_schedule[trial - 1]
            with open("/tmp/current_chaos.yaml", "w") as m:
                m.write(generate_chaos_manifest(selected_target, selected_chaos))

            if not inject_chaos_manifest("/tmp/current_chaos.yaml"):
                continue

            t0 = time.time()
            time.sleep(INITIAL_PROPAGATION_SLEEP)
            verdict, elapsed_time = run_uncorrelated_rca_agent(t0, seen_traces, seen_logs, baseline_cpu, baseline_pods)

            if verdict is None or elapsed_time >= TIMEOUT_SECONDS:
                final_mttdiag, accuracy, censored = float(TIMEOUT_SECONDS), 0, True
                diagnosed_service, modality, evidence_id, evidence_summary = "inconclusive", "NONE_TIMEOUT", "", ""
            else:
                final_mttdiag = round(elapsed_time, 2)
                diagnosed_service = verdict["culprit"]
                accuracy = 1 if diagnosed_service == selected_target else 0
                censored = False
                modality, evidence_id, evidence_summary = verdict["modality"], verdict["evidence_id"], verdict["summary"]

            writer.writerow([
                trial, "Scenario_4c_Uncorrelated", selected_chaos, selected_target,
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
    print(f"\n[OK] Scenario 4c completed. Results saved to {results_file}", flush=True)


if __name__ == "__main__":
    main()
