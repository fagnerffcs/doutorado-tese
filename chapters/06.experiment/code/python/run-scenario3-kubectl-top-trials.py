#!/usr/bin/env python3
import argparse
import csv
from datetime import datetime, timezone
import json
import os
import random
import re
import subprocess
import time

NUM_TRIALS = 30
RANDOM_SEED = 42
TIMEOUT_SECONDS = 300
POLLING_INTERVAL_SECONDS = 4
INITIAL_PROPAGATION_SLEEP = 3
APP_NAMESPACE = "otel-demo"
CHAOS_NAMESPACE = "chaos-mesh"
RESULTS_FILE = "scenario3_kubectl_top_trials.csv"

TARGET_POOL = ["payment", "cart", "shipping", "currency"]
CALL_GRAPH_ORDER = ["frontend", "checkout", "cart", "payment", "shipping", "currency"]

ERROR_SIGNATURES = [
    re.compile(r"failed POST to (\w+)", re.IGNORECASE),
    re.compile(r"Post \"http://(\w+)", re.IGNORECASE),
    re.compile(r"Failed to call (\w+) service", re.IGNORECASE),
    re.compile(r"context deadline exceeded", re.IGNORECASE),
    re.compile(r"rpc error: code = (?:Unavailable|DeadlineExceeded|Internal)", re.IGNORECASE),
    re.compile(r"Timeout while waiting for response", re.IGNORECASE),
    re.compile(r"HTTP (?:status )?5\d{2}", re.IGNORECASE),
    re.compile(r"connection refused", re.IGNORECASE),
    re.compile(r"failed to charge card", re.IGNORECASE),
    re.compile(r"deadline_exceeded", re.IGNORECASE)
]


def run_cmd(cmd, timeout=15):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


def parse_cpu_mcpu(cpu_str):
    s = cpu_str.strip()
    if s.endswith("m"):
        return float(s[:-1])
    if s.endswith("n"):
        return float(s[:-1]) / 1_000_000.0
    return float(s) * 1000.0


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


def is_exact_service_pod(pod_name, labels, service_name):
    pod_lower = pod_name.lower()
    if any(excluded in pod_lower for excluded in ("valkey", "redis", "load-generator", "loadgenerator", "frontend-proxy")):
        return False
    for k in ("app.kubernetes.io/component", "app.kubernetes.io/name", "opentelemetry.io/name", "app"):
        if labels.get(k, "").lower() == service_name:
            return True
    return pod_lower == service_name or pod_lower.startswith(f"{service_name}-")


def pod_matches_target(pod_name, target_service):
    pod_lower = pod_name.lower()
    if any(excluded in pod_lower for excluded in ("valkey", "redis", "load-generator", "loadgenerator")):
        return False
    return pod_lower == target_service or pod_lower.startswith(f"{target_service}-")


def resolve_service_pods(service_name):
    res = run_cmd(f"kubectl get pods -n {APP_NAMESPACE} --field-selector=status.phase=Running -o json 2>/dev/null")
    matched_pods = []
    matched_label_key = None
    matched_label_val = None

    if res and res.stdout:
        try:
            data = json.loads(res.stdout)
            for item in data.get("items", []):
                pod_name = item.get("metadata", {}).get("name", "")
                labels = item.get("metadata", {}).get("labels", {})
                if is_exact_service_pod(pod_name, labels, service_name):
                    matched_pods.append(pod_name)
                    for k in ("app.kubernetes.io/name", "app.kubernetes.io/component", "app"):
                        if labels.get(k, "").lower() == service_name:
                            matched_label_key = k
                            matched_label_val = labels[k]
                            break
        except Exception:
            pass

    return matched_pods, matched_label_key, matched_label_val


def generate_chaos_manifest(target_service, chaos_type):
    pods, l_key, l_val = resolve_service_pods(target_service)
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
    print("  -> Cleaning up previous chaos experiments...", flush=True)
    res = run_cmd(
        f"kubectl delete networkchaos,podchaos,stresschaos --all -n {APP_NAMESPACE} --ignore-not-found --timeout=10s 2>/dev/null",
        timeout=15
    )
    if res is None or res.returncode != 0:
        for kind in ("networkchaos", "podchaos", "stresschaos"):
            rem = run_cmd(f"kubectl get {kind} -n {APP_NAMESPACE} -o jsonpath='{{.items[*].metadata.name}}' 2>/dev/null", timeout=5)
            if rem and rem.stdout.strip():
                for name in rem.stdout.strip().split():
                    run_cmd(
                        f"kubectl patch {kind}/{name} -n {APP_NAMESPACE} --type=merge -p '{{\"metadata\":{{\"finalizers\":[]}}}}' 2>/dev/null",
                        timeout=5
                    )
        run_cmd(
            f"kubectl delete networkchaos,podchaos,stresschaos --all -n {APP_NAMESPACE} --ignore-not-found --timeout=5s 2>/dev/null",
            timeout=10
        )


def inject_chaos_manifest(manifest_path):
    for attempt in range(1, 5):
        res = run_cmd(f"kubectl create -f {manifest_path}", timeout=15)
        if res and res.returncode == 0:
            return True
        err_msg = (res.stderr or "").strip() if res else "timeout"
        print(f"  [WARN] Chaos injection attempt {attempt}/4 failed: {err_msg}", flush=True)
        clean_cluster()
        run_cmd(f"kubectl rollout status deployment/chaos-controller-manager -n {CHAOS_NAMESPACE} --timeout=20s 2>/dev/null", timeout=25)
        time.sleep(3)
    return False


def query_kubectl_top_cpu():
    cpu_by_target = {t: 0.0 for t in TARGET_POOL}
    res = run_cmd(f"kubectl top pods -n {APP_NAMESPACE} --no-headers 2>/dev/null", timeout=10)
    if res and res.returncode == 0 and res.stdout:
        for line in res.stdout.strip().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                pod_name = parts[0].lower()
                try:
                    val_mcpu = parse_cpu_mcpu(parts[1])
                except ValueError:
                    continue
                for t in TARGET_POOL:
                    if pod_matches_target(pod_name, t):
                        cpu_by_target[t] = max(cpu_by_target[t], val_mcpu)
    return cpu_by_target


def snapshot_kubectl_pods():
    pods_state = {}
    res = run_cmd(f"kubectl get pods -n {APP_NAMESPACE} --no-headers 2>/dev/null", timeout=10)
    if res and res.returncode == 0 and res.stdout:
        for line in res.stdout.strip().splitlines():
            parts = line.split()
            if len(parts) >= 4:
                pod_name = parts[0].lower()
                status = parts[2]
                try:
                    restarts = int(parts[3])
                except ValueError:
                    restarts = 0
                for t in TARGET_POOL:
                    if pod_matches_target(pod_name, t):
                        pods_state[pod_name] = (t, status, restarts)
    return pods_state


def run_vanilla_kubectl_top_rca_agent(t0, t0_iso, baseline_cpu, baseline_pods):
    attempt = 0
    cpu_sustained_hits = {t: 0 for t in TARGET_POOL}

    while (time.time() - t0) < TIMEOUT_SECONDS:
        attempt += 1
        elapsed = int(time.time() - t0)
        print(f"      [POLL #{attempt}] Elapsed: {elapsed}s. Polling pods, kubectl top & logs...", flush=True)

        # 1. Native pod status / restart detection (kubectl get pods)
        current_pods = snapshot_kubectl_pods()
        for pod_name, (target, status, restarts) in current_pods.items():
            if pod_name not in baseline_pods:
                return target, time.time() - t0, "KUBECTL_GET_PODS_NEW_POD"
            _, _, base_restarts = baseline_pods[pod_name]
            if restarts > base_restarts or status in ("Terminating", "CrashLoopBackOff", "Error", "Pending"):
                return target, time.time() - t0, "KUBECTL_GET_PODS_STATUS"
        for pod_name, (target, _, _) in baseline_pods.items():
            if pod_name not in current_pods:
                return target, time.time() - t0, "KUBECTL_GET_PODS_MISSING"

        # 2. Native CPU saturation polling (kubectl top pods via metrics-server)
        if (time.time() - t0) >= 6:
            current_cpu = query_kubectl_top_cpu()
            best_cpu_target = None
            max_delta = 0.0
            for t in TARGET_POOL:
                delta_mcpu = current_cpu.get(t, 0.0) - baseline_cpu.get(t, 0.0)
                if delta_mcpu > max_delta:
                    max_delta = delta_mcpu
                    best_cpu_target = t

            for t in TARGET_POOL:
                delta_mcpu = current_cpu.get(t, 0.0) - baseline_cpu.get(t, 0.0)
                if t == best_cpu_target and (delta_mcpu >= 120.0 or current_cpu.get(t, 0.0) >= 250.0):
                    cpu_sustained_hits[t] += 1
                    if cpu_sustained_hits[t] >= 2:
                        return t, time.time() - t0, "KUBECTL_TOP_PODS"
                else:
                    cpu_sustained_hits[t] = max(0, cpu_sustained_hits[t] - 1)

        # 3. Native breadth-first log scraping (kubectl logs --since-time)
        for service in CALL_GRAPH_ORDER:
            if (time.time() - t0) >= TIMEOUT_SECONDS:
                return "inconclusive", TIMEOUT_SECONDS, "NONE_TIMEOUT"

            pods, _, _ = resolve_service_pods(service)
            if not pods:
                continue

            for pod in pods:
                log_res = run_cmd(f"kubectl logs {pod} -n {APP_NAMESPACE} --since-time={t0_iso} 2>/dev/null")
                if not log_res or not log_res.stdout:
                    continue

                for line in log_res.stdout.split("\n"):
                    for sig in ERROR_SIGNATURES:
                        match = sig.search(line)
                        if match:
                            if match.groups():
                                captured = match.group(1).lower()
                                for target in TARGET_POOL:
                                    if target in captured:
                                        return target, time.time() - t0, "KUBECTL_LOGS"
                            for target in TARGET_POOL:
                                if target in line.lower() and target != service:
                                    return target, time.time() - t0, "KUBECTL_LOGS"
                            return service, time.time() - t0, "KUBECTL_LOGS"

        time.sleep(POLLING_INTERVAL_SECONDS)

    return "inconclusive", TIMEOUT_SECONDS, "NONE_TIMEOUT"


def main():
    parser = argparse.ArgumentParser(description="Scenario 3 (Revised): Vanilla Baseline with kubectl top pods")
    parser.add_argument("--seed", type=int, default=RANDOM_SEED, help="Factorial block schedule seed (default: 42)")
    parser.add_argument("--output-dir", type=str, default=".", help="Directory to write CSV output (default: .)")
    args = parser.parse_args()
    seed = args.seed
    fname = RESULTS_FILE if seed == RANDOM_SEED else f"scenario3_kubectl_top_trials_seed{seed}.csv"
    results_file = os.path.join(args.output_dir, fname)

    print("======================================================================", flush=True)
    print(f"  EXPERIMENT SCENARIO 3 (REVISED): VANILLA + KUBECTL TOP (SEED={seed})", flush=True)
    print("======================================================================", flush=True)

    trial_schedule = build_balanced_trial_schedule(NUM_TRIALS, seed=seed)

    with open(results_file, mode="w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "trial_id", "scenario", "chaos_type", "ground_truth",
            "diagnosed_target", "t0_epoch", "mttdiag_seconds",
            "accuracy", "censored", "detection_modality"
        ])

        trial = 1
        while trial <= NUM_TRIALS:
            print(f"\n[Trial {trial:02d}/{NUM_TRIALS}] Starting cycle...", flush=True)

            clean_cluster()
            wait_for_workload_recovery()
            print("  -> Waiting for cluster stabilization (20s)...", flush=True)
            time.sleep(20)

            baseline_cpu = query_kubectl_top_cpu()
            baseline_pods = snapshot_kubectl_pods()

            selected_target, selected_chaos = trial_schedule[trial - 1]
            manifest_content = generate_chaos_manifest(selected_target, selected_chaos)

            with open("/tmp/current_chaos.yaml", "w") as m:
                m.write(manifest_content)

            print(f"  -> Injecting Chaos: [{selected_chaos}] targeting [{selected_target}]", flush=True)
            if not inject_chaos_manifest("/tmp/current_chaos.yaml"):
                print(f"  [ERROR] Could not inject chaos for Trial {trial}. Retrying trial...", flush=True)
                continue

            t0 = time.time()
            t0_iso = datetime.fromtimestamp(t0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            print(f"  -> Fault injected at T0={t0_iso}. Waiting {INITIAL_PROPAGATION_SLEEP}s...", flush=True)
            time.sleep(INITIAL_PROPAGATION_SLEEP)

            diagnosed_service, elapsed_time, modality = run_vanilla_kubectl_top_rca_agent(
                t0, t0_iso, baseline_cpu, baseline_pods
            )

            if elapsed_time >= TIMEOUT_SECONDS or diagnosed_service == "inconclusive":
                final_mttdiag = float(TIMEOUT_SECONDS)
                accuracy = 0
                censored = True
                diagnosed_service = "inconclusive"
                print("  [RESULT] TIMEOUT / INCONCLUSIVE (300.0s). Censored = True.", flush=True)
            else:
                final_mttdiag = round(elapsed_time, 2)
                accuracy = 1 if diagnosed_service == selected_target else 0
                censored = False
                status_str = "CORRECT" if accuracy == 1 else "INCORRECT"
                print(
                    f"  [RESULT] {status_str} | Modality: {modality} | Diagnosed: [{diagnosed_service}] "
                    f"| Ground Truth: [{selected_target}] | MTTDiag: {final_mttdiag}s",
                    flush=True
                )

            writer.writerow([
                trial, "Scenario_3_Kubectl_Top", selected_chaos, selected_target,
                diagnosed_service, round(t0, 3), final_mttdiag, accuracy, censored, modality
            ])
            f.flush()
            trial += 1

    clean_cluster()
    print(f"\n[OK] Scenario 3 (kubectl top) completed. Results saved to {results_file}", flush=True)


if __name__ == "__main__":
    main()
