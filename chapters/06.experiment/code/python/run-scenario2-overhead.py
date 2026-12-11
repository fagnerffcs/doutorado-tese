#!/usr/bin/env python3
import csv
from datetime import datetime, timezone
import json
import subprocess
import time

NUM_SAMPLES = 30
SAMPLE_INTERVAL_SECONDS = 16
OUTPUT_FILE = "scenario2_overhead_panoptes.csv"
WORKLOAD_NAMESPACE = "otel-demo"
MONITORING_NAMESPACE = "monitoring"


def parse_cpu(cpu_str):
    if cpu_str.endswith("m"):
        return float(cpu_str[:-1])
    elif cpu_str.endswith("n"):
        return float(cpu_str[:-1]) / 1_000_000.0
    return float(cpu_str) * 1000.0


def parse_memory(mem_str):
    if mem_str.endswith("Mi"):
        return float(mem_str[:-2])
    elif mem_str.endswith("Gi"):
        return float(mem_str[:-2]) * 1024.0
    elif mem_str.endswith("Ki"):
        return float(mem_str[:-2]) / 1024.0
    return float(mem_str) / (1024.0 * 1024.0)


def is_loadgen_pod(pod_name):
    p = pod_name.lower()
    return "load-generator" in p or "loadgenerator" in p


def sample_namespace_resources(namespace, split_loadgen=False):
    cmd = ["kubectl", "top", "pods", "-n", namespace, "--no-headers"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=15)
    lines = [line.strip() for line in res.stdout.strip().split("\n") if line.strip()]
    if not lines:
        raise RuntimeError(f"Empty metrics output for namespace '{namespace}'")

    cpu_total = 0.0
    mem_total = 0.0
    app_cpu = 0.0
    app_mem = 0.0
    lg_cpu = 0.0
    lg_mem = 0.0

    for line in lines:
        parts = line.split()
        if len(parts) >= 3:
            pod_name = parts[0]
            c = parse_cpu(parts[1])
            m = parse_memory(parts[2])
            cpu_total += c
            mem_total += m
            if split_loadgen:
                if is_loadgen_pod(pod_name):
                    lg_cpu += c
                    lg_mem += m
                else:
                    app_cpu += c
                    app_mem += m

    if split_loadgen:
        return (
            round(cpu_total, 2),
            round(mem_total, 2),
            round(app_cpu, 2),
            round(app_mem, 2),
            round(lg_cpu, 2),
            round(lg_mem, 2),
        )
    return round(cpu_total, 2), round(mem_total, 2)


_CACHED_RAW_PROXY_PATH = None


def find_loadgen_pod(namespace):
    cmd = ["kubectl", "get", "pods", "-n", namespace, "--no-headers"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=15)
    for line in res.stdout.strip().split("\n"):
        parts = line.split()
        if len(parts) >= 3 and is_loadgen_pod(parts[0]) and parts[2] == "Running":
            return parts[0]
    return None


def fetch_locust_stats(namespace):
    global _CACHED_RAW_PROXY_PATH
    pod_name = find_loadgen_pod(namespace)
    if not pod_name:
        return 0.0, None, 0, 0.0

    candidate_raw_paths = []
    if _CACHED_RAW_PROXY_PATH and pod_name in _CACHED_RAW_PROXY_PATH:
        candidate_raw_paths.append(_CACHED_RAW_PROXY_PATH)
    for prefix in (f"http:{pod_name}:8089", f"{pod_name}:8089"):
        for suffix in ("/stats/requests", "/loadgen/stats/requests"):
            raw = f"/api/v1/namespaces/{namespace}/pods/{prefix}/proxy{suffix}"
            if raw not in candidate_raw_paths:
                candidate_raw_paths.append(raw)

    data = None
    for raw_path in candidate_raw_paths:
        res = subprocess.run(
            ["kubectl", "get", "--raw", raw_path],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip().startswith("{"):
            try:
                parsed = json.loads(res.stdout)
                if "stats" in parsed or "total_rps" in parsed:
                    data = parsed
                    _CACHED_RAW_PROXY_PATH = raw_path
                    break
            except Exception:
                pass

    if data is None:
        py_probe = (
            "import os, urllib.request; "
            "port = os.environ.get('LOCUST_WEB_PORT', '8089'); "
            "base = os.environ.get('LOCUST_WEB_BASE_PATH', '').rstrip('/'); "
            "urls = [f'http://127.0.0.1:{port}{base}/stats/requests', f'http://127.0.0.1:{port}/stats/requests', f'http://127.0.0.1:{port}/loadgen/stats/requests']; "
            "\nfor u in urls:\n"
            "  try:\n"
            "    txt = urllib.request.urlopen(u, timeout=3).read().decode()\n"
            "    if txt.lstrip().startswith('{'): print(txt); break\n"
            "  except Exception: pass"
        )
        res = subprocess.run(
            ["kubectl", "exec", "-n", namespace, pod_name, "--", "python3", "-c", py_probe],
            capture_output=True,
            text=True,
            timeout=12,
        )
        if res.returncode == 0 and res.stdout.strip().startswith("{"):
            try:
                data = json.loads(res.stdout.strip().splitlines()[-1])
            except Exception:
                data = None

    if not data:
        return 0.0, None, 0, 0.0

    current_rps = float(data.get("total_rps") or 0.0)
    fail_ratio = float(data.get("fail_ratio") or 0.0)
    user_count = int(data.get("user_count") or 0)
    num_requests = None
    for entry in data.get("stats", []):
        if entry.get("name") in ("Aggregated", "Total", None):
            num_requests = int(entry.get("num_requests", 0))
            if current_rps == 0.0 and entry.get("current_rps") is not None:
                current_rps = float(entry.get("current_rps") or 0.0)
            break

    return round(current_rps, 3), num_requests, user_count, round(fail_ratio, 4)


def main():
    print(
        f"[{datetime.now(timezone.utc).isoformat()}] Starting Scenario 2 sampling: "
        f"{NUM_SAMPLES} independent samples every {SAMPLE_INTERVAL_SECONDS}s...",
        flush=True,
    )

    last_reading = None
    _, prev_num_req, _, _ = fetch_locust_stats(WORKLOAD_NAMESPACE)
    prev_t = time.monotonic()
    if prev_num_req is not None:
        time.sleep(4)

    with open(OUTPUT_FILE, mode="w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "sample_id",
            "timestamp",
            "workload_cpu_millicores",
            "workload_memory_mib",
            "app_only_cpu_millicores",
            "app_only_memory_mib",
            "loadgen_cpu_millicores",
            "loadgen_memory_mib",
            "panoptes_cpu_millicores",
            "panoptes_memory_mib",
            "total_cluster_cpu_millicores",
            "total_cluster_memory_mib",
            "locust_rps",
            "locust_current_rps",
            "locust_users",
            "locust_fail_ratio",
        ])

        sample_id = 1
        while sample_id <= NUM_SAMPLES:
            try:
                w_cpu, w_mem, app_cpu, app_mem, lg_cpu, lg_mem = sample_namespace_resources(
                    WORKLOAD_NAMESPACE, split_loadgen=True
                )
                p_cpu, p_mem = sample_namespace_resources(MONITORING_NAMESPACE, split_loadgen=False)

                retries = 0
                while last_reading == (w_cpu, w_mem, p_cpu, p_mem) and retries < 3:
                    time.sleep(2)
                    w_cpu, w_mem, app_cpu, app_mem, lg_cpu, lg_mem = sample_namespace_resources(
                        WORKLOAD_NAMESPACE, split_loadgen=True
                    )
                    p_cpu, p_mem = sample_namespace_resources(MONITORING_NAMESPACE, split_loadgen=False)
                    retries += 1

                now_t = time.monotonic()
                curr_rps, num_req, users, fail_ratio = fetch_locust_stats(WORKLOAD_NAMESPACE)
                if (
                    num_req is not None
                    and prev_num_req is not None
                    and num_req >= prev_num_req
                    and (now_t - prev_t) >= 1.0
                ):
                    interval_rps = round((num_req - prev_num_req) / (now_t - prev_t), 3)
                    eff_rps = interval_rps if interval_rps > 0 else curr_rps
                else:
                    eff_rps = curr_rps
                prev_num_req = num_req
                prev_t = now_t

                last_reading = (w_cpu, w_mem, p_cpu, p_mem)
                tot_cpu = round(w_cpu + p_cpu, 2)
                tot_mem = round(w_mem + p_mem, 2)
                ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

                writer.writerow([
                    sample_id,
                    ts,
                    w_cpu,
                    w_mem,
                    app_cpu,
                    app_mem,
                    lg_cpu,
                    lg_mem,
                    p_cpu,
                    p_mem,
                    tot_cpu,
                    tot_mem,
                    eff_rps,
                    curr_rps,
                    users,
                    fail_ratio,
                ])
                f.flush()

                print(
                    f"Sample {sample_id:02d}/{NUM_SAMPLES}: "
                    f"Workload CPU={w_cpu:.1f}m (App={app_cpu:.1f}m, Locust={lg_cpu:.1f}m), RAM={w_mem:.1f}MiB | "
                    f"PANOPTES CPU={p_cpu:.1f}m, RAM={p_mem:.1f}MiB | RPS={eff_rps:.2f}",
                    flush=True,
                )

                if sample_id < NUM_SAMPLES:
                    time.sleep(SAMPLE_INTERVAL_SECONDS)
                sample_id += 1

            except Exception as e:
                print(f"[WARN] Transient error in sample {sample_id}: {e}. Retrying in 5s...", flush=True)
                time.sleep(5)

    print(f"\n[OK] Scenario 2 completed. Saved to: {OUTPUT_FILE}", flush=True)


if __name__ == "__main__":
    main()
