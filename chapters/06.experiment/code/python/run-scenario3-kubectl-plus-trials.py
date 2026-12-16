#!/usr/bin/env python3
"""Comparador nativo reforcado S3-Plus (Item 4 / ADR-0011):
  1. kubectl get pods    (pod novo / restart / CrashLoopBackOff / Terminating / Error)
  2. kubectl get events  (eventos Warning >= T0: Killing, BackOff, Unhealthy, OOMKilling, Evicted, Failed)
  3. kubectl top pods    (CPU >= +120m ou >= 250m E Memoria >= +150MiB ou >= 2x baseline c/ >= 80MiB, 2 hits)
  4. kubectl logs        (regex de erros desde T0)

Mantem a mesma cadencia (3s espera inicial, 4s polling, teto 300s) e funcoes de
injecao/limpeza de Chaos Mesh do S3-Top para comparacao pareada justa contra 4b.
"""
from __future__ import annotations

import importlib.util
import json
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_s3top():
    spec = importlib.util.spec_from_file_location("s3top_base", HERE / "run-scenario3-kubectl-top-trials.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BASE = _load_s3top()

TIMEOUT_SECONDS = BASE.TIMEOUT_SECONDS
POLLING_INTERVAL_SECONDS = BASE.POLLING_INTERVAL_SECONDS
INITIAL_PROPAGATION_SLEEP = BASE.INITIAL_PROPAGATION_SLEEP
APP_NAMESPACE = BASE.APP_NAMESPACE
TARGET_POOL = BASE.TARGET_POOL
CALL_GRAPH_ORDER = BASE.CALL_GRAPH_ORDER
ERROR_SIGNATURES = BASE.ERROR_SIGNATURES

WARNING_REASONS = {
    "Killing", "BackOff", "Unhealthy", "OOMKilling", "Evicted",
    "Failed", "FailedScheduling", "FailedMount", "ProbeWarning",
}

run_cmd = BASE.run_cmd
wait_for_workload_recovery = BASE.wait_for_workload_recovery
build_balanced_trial_schedule = BASE.build_balanced_trial_schedule
generate_chaos_manifest = BASE.generate_chaos_manifest
clean_cluster = BASE.clean_cluster
inject_chaos_manifest = BASE.inject_chaos_manifest
snapshot_kubectl_pods = BASE.snapshot_kubectl_pods
resolve_service_pods = BASE.resolve_service_pods
pod_matches_target = BASE.pod_matches_target


def parse_mem_mib(mem_str: str) -> float:
    s = mem_str.strip()
    if s.endswith("Gi"):
        return float(s[:-2]) * 1024.0
    if s.endswith("Mi"):
        return float(s[:-2])
    if s.endswith("Ki"):
        return float(s[:-2]) / 1024.0
    if s.endswith("G"):
        return float(s[:-1]) * 1000.0
    if s.endswith("M"):
        return float(s[:-1])
    return float(s) / (1024.0 * 1024.0)


def query_kubectl_top_cpu_mem() -> tuple[dict[str, float], dict[str, float]]:
    cpu_by_target = {t: 0.0 for t in TARGET_POOL}
    mem_by_target = {t: 0.0 for t in TARGET_POOL}
    res = run_cmd(f"kubectl top pods -n {APP_NAMESPACE} --no-headers 2>/dev/null", timeout=10)
    if res and res.returncode == 0 and res.stdout:
        for line in res.stdout.strip().splitlines():
            parts = line.split()
            if len(parts) >= 3:
                pod_name = parts[0].lower()
                try:
                    val_mcpu = BASE.parse_cpu_mcpu(parts[1])
                    val_mib = parse_mem_mib(parts[2])
                except ValueError:
                    continue
                for t in TARGET_POOL:
                    if pod_matches_target(pod_name, t):
                        cpu_by_target[t] = max(cpu_by_target[t], val_mcpu)
                        mem_by_target[t] = max(mem_by_target[t], val_mib)
    return cpu_by_target, mem_by_target


def _parse_k8s_ts(ts_str: str | None) -> float | None:
    if not ts_str:
        return None
    try:
        s = ts_str.replace("Z", "+00:00")
        return datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


def query_kubectl_warning_events(t0: float) -> str | None:
    """Retorna o primeiro servico-alvo com evento Warning >= T0 (kubectl get events)."""
    res = run_cmd(
        f"kubectl get events -n {APP_NAMESPACE} --field-selector type=Warning -o json 2>/dev/null",
        timeout=10,
    )
    if not res or res.returncode != 0 or not res.stdout:
        return None
    try:
        data = json.loads(res.stdout)
    except Exception:
        return None
    for item in data.get("items", []):
        reason = item.get("reason", "")
        if reason not in WARNING_REASONS:
            continue
        ts = (
            _parse_k8s_ts(item.get("lastTimestamp"))
            or _parse_k8s_ts(item.get("eventTime"))
            or _parse_k8s_ts(item.get("metadata", {}).get("creationTimestamp"))
        )
        if ts is None or ts < (t0 - 1.0):
            continue
        obj_name = (item.get("involvedObject", {}).get("name") or "").lower()
        for t in TARGET_POOL:
            if pod_matches_target(obj_name, t):
                return t
    return None


def run_vanilla_kubectl_plus_rca_agent(t0, t0_iso, baseline_cpu, baseline_mem, baseline_pods):
    attempt = 0
    cpu_sustained_hits = {t: 0 for t in TARGET_POOL}
    mem_sustained_hits = {t: 0 for t in TARGET_POOL}

    while (time.time() - t0) < TIMEOUT_SECONDS:
        attempt += 1
        elapsed = int(time.time() - t0)
        print(f"      [S3-PLUS POLL #{attempt}] Elapsed: {elapsed}s. Polling pods, events, top(CPU+RAM) & logs...", flush=True)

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

        # 2. Native Warning events (kubectl get events --field-selector type=Warning)
        ev_target = query_kubectl_warning_events(t0)
        if ev_target is not None:
            return ev_target, time.time() - t0, "KUBECTL_GET_EVENTS"

        # 3. Native CPU & Memory saturation polling (kubectl top pods)
        if (time.time() - t0) >= 6:
            current_cpu, current_mem = query_kubectl_top_cpu_mem()
            best_cpu_target = max(TARGET_POOL, key=lambda t: current_cpu.get(t, 0.0) - baseline_cpu.get(t, 0.0))
            best_mem_target = max(TARGET_POOL, key=lambda t: current_mem.get(t, 0.0) - baseline_mem.get(t, 0.0))

            for t in TARGET_POOL:
                delta_mcpu = current_cpu.get(t, 0.0) - baseline_cpu.get(t, 0.0)
                if t == best_cpu_target and (delta_mcpu >= 120.0 or current_cpu.get(t, 0.0) >= 250.0):
                    cpu_sustained_hits[t] += 1
                    if cpu_sustained_hits[t] >= 2:
                        return t, time.time() - t0, "KUBECTL_TOP_CPU"
                else:
                    cpu_sustained_hits[t] = max(0, cpu_sustained_hits[t] - 1)

                base_m = baseline_mem.get(t, 0.0)
                cur_m = current_mem.get(t, 0.0)
                delta_mib = cur_m - base_m
                if t == best_mem_target and (delta_mib >= 150.0 or (base_m > 0 and cur_m >= 2.0 * base_m and delta_mib >= 80.0)):
                    mem_sustained_hits[t] += 1
                    if mem_sustained_hits[t] >= 2:
                        return t, time.time() - t0, "KUBECTL_TOP_MEM"
                else:
                    mem_sustained_hits[t] = max(0, mem_sustained_hits[t] - 1)

        # 4. Native breadth-first log scraping (kubectl logs --since-time)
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
