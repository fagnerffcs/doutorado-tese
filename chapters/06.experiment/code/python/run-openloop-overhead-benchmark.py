#!/usr/bin/env python3
"""Benchmark de Overhead Open-Loop com Medição de Latência p50/p95/p99 (Ponto 8).

Elimina o viés de 'coordinated omission' do Locust closed-loop (5 usuários fixos)
gerando requisições HTTP em taxa fixa de chegada (open-loop: ex. 2, 5, 10 req/s)
a partir do host contra o frontend-proxy do Astronomy Shop (com o pod interno
load-generator escalado para 0 réplicas).

Concorrentemente à carga open-loop em cada patamar de taxa, coleta amostras de
CPU (mCPU) e memória (MiB) via `kubectl top pods` espaçadas de 16 s (ADR-0003)
em `otel-demo` (e `monitoring` no cenário S2), gravando:
  - <prefix>_rate<R>rps_requests.csv : latência de serviço e corrigida por requisição
  - <prefix>_rate<R>rps_resources.csv: séries temporais de CPU/RAM por amostra
  - <prefix>_summary.csv             : resumo consolidado por nível de taxa (p50/p95/p99 + CPU/RAM)

Uso:
  python3 run-openloop-overhead-benchmark.py --scenario s1 --rep 1 --rates 2,5,10 \\
      --target-url http://127.0.0.1:18080 --output-dir ./out
  python3 run-openloop-overhead-benchmark.py --scenario s2 --rep 1 --dry-run
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import math
from pathlib import Path
import random
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

WORKLOAD_NAMESPACE = "otel-demo"
MONITORING_NAMESPACE = "monitoring"

# Mix ponderado de endpoints públicos do Astronomy Shop (exercita frontend,
# product-catalog, currency, recommendation e ad via frontend-proxy).
DEFAULT_ENDPOINTS = (
    ("/", 0.40),
    ("/api/products", 0.30),
    ("/api/products/OLJCESPC7Z", 0.20),
    ("/api/recommendations?productIds=OLJCESPC7Z", 0.10),
)


def parse_cpu(cpu_str: str) -> float:
    if cpu_str.endswith("m"):
        return float(cpu_str[:-1])
    if cpu_str.endswith("n"):
        return float(cpu_str[:-1]) / 1_000_000.0
    return float(cpu_str) * 1000.0


def parse_memory(mem_str: str) -> float:
    if mem_str.endswith("Mi"):
        return float(mem_str[:-2])
    if mem_str.endswith("Gi"):
        return float(mem_str[:-2]) * 1024.0
    if mem_str.endswith("Ki"):
        return float(mem_str[:-2]) / 1024.0
    return float(mem_str) / (1024.0 * 1024.0)


def percentile(values: list[float], pct: float) -> float:
    """Percentil linear interpolado (compatível com numpy.percentile linear)."""
    if not values:
        return 0.0
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return s[int(k)]
    return s[f] + (k - f) * (s[c] - s[f])


def fetch_namespace_totals(namespace: str) -> tuple[float, float]:
    cmd = ["kubectl", "top", "pods", "-n", namespace, "--no-headers"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=15)
    lines = [ln.strip() for ln in res.stdout.strip().splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError(f"Sem métricas em '{namespace}'")
    cpu = 0.0
    mem = 0.0
    for ln in lines:
        parts = ln.split()
        if len(parts) >= 3:
            cpu += parse_cpu(parts[1])
            mem += parse_memory(parts[2])
    return round(cpu, 2), round(mem, 2)


def pick_endpoint(rng: random.Random) -> str:
    r = rng.random()
    acc = 0.0
    for path, weight in DEFAULT_ENDPOINTS:
        acc += weight
        if r <= acc:
            return path
    return DEFAULT_ENDPOINTS[0][0]


def build_arrival_offsets(rate_rps: float, duration_s: float, seed: int, process: str = "poisson") -> list[float]:
    """Gera offsets (segundos) de chegada open-loop para uma janela fixa."""
    rng = random.Random(seed)
    offsets: list[float] = []
    if process == "constant":
        step = 1.0 / rate_rps
        t = 0.0
        while t < duration_s:
            offsets.append(t)
            t += step
    else:
        t = 0.0
        while True:
            t += rng.expovariate(rate_rps)
            if t >= duration_s:
                break
            offsets.append(t)
    return offsets


def execute_http_request(base_url: str, path: str, timeout_s: float, scheduled_mono: float) -> dict:
    start_mono = time.monotonic()
    url = base_url.rstrip("/") + path
    status = 0
    ok = False
    err_msg = ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "panoptes-openloop/1.0"})
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            resp.read()
            status = int(resp.status)
            ok = 200 <= status < 400
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        err_msg = f"HTTP_{exc.code}"
    except Exception as exc:
        err_msg = type(exc).__name__
    end_mono = time.monotonic()
    service_ms = round((end_mono - start_mono) * 1000.0, 3)
    corrected_ms = round(max(service_ms, (end_mono - scheduled_mono) * 1000.0), 3)
    return {
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endpoint": path,
        "status_code": status,
        "ok": ok,
        "error": err_msg,
        "service_latency_ms": service_ms,
        "corrected_latency_ms": corrected_ms,
    }


def run_openloop_stage(
    *,
    scenario: str,
    rep: int,
    rate_rps: float,
    samples: int,
    sample_interval_s: float,
    warmup_s: float,
    target_url: str,
    timeout_s: float,
    max_workers: int,
    arrival_process: str,
    seed: int,
    out_dir: Path,
    skip_kubectl: bool = False,
) -> dict:
    """Executa um patamar de taxa open-loop com coleta concorrente de CPU/RAM."""
    measure_duration_s = samples * sample_interval_s
    total_duration_s = warmup_s + measure_duration_s
    rate_tag = f"{rate_rps:g}rps"
    prefix = out_dir / f"{scenario}_rep{rep}_rate{rate_tag}"

    ep_rng = random.Random(seed + 1000)
    offsets = build_arrival_offsets(rate_rps, total_duration_s, seed=seed, process=arrival_process)
    plan = [(off, pick_endpoint(ep_rng), off >= warmup_s) for off in offsets]

    req_records: list[dict] = []
    res_records: list[dict] = []
    rec_lock = threading.Lock()
    stop_event = threading.Event()
    t0_mono = time.monotonic()

    def resource_sampler():
        # Aguarda fim do warm-up do patamar antes de iniciar as amostras ADR-0003
        while not stop_event.is_set() and (time.monotonic() - t0_mono) < warmup_s:
            time.sleep(0.2)
        for idx in range(1, samples + 1):
            if stop_event.is_set():
                break
            ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if skip_kubectl:
                app_cpu, app_mem, pan_cpu, pan_mem = 0.0, 0.0, 0.0, 0.0
            else:
                try:
                    app_cpu, app_mem = fetch_namespace_totals(WORKLOAD_NAMESPACE)
                    if scenario.startswith("s2"):
                        pan_cpu, pan_mem = fetch_namespace_totals(MONITORING_NAMESPACE)
                    else:
                        pan_cpu, pan_mem = 0.0, 0.0
                except Exception as exc:
                    print(f"    [WARN] amostra {idx}/{samples} falhou: {exc}", flush=True)
                    app_cpu = app_mem = pan_cpu = pan_mem = float("nan")
            res_records.append({
                "sample_id": idx,
                "timestamp_utc": ts,
                "scenario": scenario,
                "rep": rep,
                "target_rps": rate_rps,
                "app_cpu_mcpu": app_cpu,
                "app_mem_mib": app_mem,
                "panoptes_cpu_mcpu": pan_cpu,
                "panoptes_mem_mib": pan_mem,
                "total_cpu_mcpu": round(app_cpu + pan_cpu, 2) if not math.isnan(app_cpu) else float("nan"),
                "total_mem_mib": round(app_mem + pan_mem, 2) if not math.isnan(app_mem) else float("nan"),
            })
            if idx < samples:
                target_next = t0_mono + warmup_s + idx * sample_interval_s
                sleep_for = target_next - time.monotonic()
                if sleep_for > 0:
                    time.sleep(sleep_for)

    sampler_thread = threading.Thread(target=resource_sampler, daemon=True)
    sampler_thread.start()

    futures = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for idx, (offset_s, endpoint, in_measure) in enumerate(plan, start=1):
            scheduled = t0_mono + offset_s
            wait_s = scheduled - time.monotonic()
            if wait_s > 0:
                time.sleep(wait_s)

            def _task(req_id=idx, ep=endpoint, sched=scheduled, meas=in_measure):
                rec = execute_http_request(target_url, ep, timeout_s, sched)
                rec["request_id"] = req_id
                rec["in_measurement_window"] = meas
                with rec_lock:
                    req_records.append(rec)

            futures.append(pool.submit(_task))
        for fut in futures:
            fut.result()

    sampler_thread.join(timeout=sample_interval_s + 20)
    stop_event.set()

    # Grava CSV de requisições individuais (somente janela de medição)
    meas_reqs = [r for r in req_records if r["in_measurement_window"]]
    meas_reqs.sort(key=lambda r: r["request_id"])
    req_path = Path(f"{prefix}_requests.csv")
    with open(req_path, "w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "request_id", "timestamp_utc", "endpoint", "status_code", "ok",
                "error", "service_latency_ms", "corrected_latency_ms",
            ],
        )
        w.writeheader()
        for r in meas_reqs:
            w.writerow({k: r[k] for k in w.fieldnames})

    # Grava CSV de recursos
    res_path = Path(f"{prefix}_resources.csv")
    with open(res_path, "w", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "sample_id", "timestamp_utc", "scenario", "rep", "target_rps",
                "app_cpu_mcpu", "app_mem_mib", "panoptes_cpu_mcpu", "panoptes_mem_mib",
                "total_cpu_mcpu", "total_mem_mib",
            ],
        )
        w.writeheader()
        w.writerows(res_records)

    ok_lat = [r["service_latency_ms"] for r in meas_reqs if r["ok"]]
    ok_corr = [r["corrected_latency_ms"] for r in meas_reqs if r["ok"]]
    err_cnt = sum(1 for r in meas_reqs if not r["ok"])
    valid_res = [r for r in res_records if not math.isnan(r["total_cpu_mcpu"])]
    mean = lambda vals: round(sum(vals) / len(vals), 2) if vals else 0.0

    achieved_rps = round(len(meas_reqs) / measure_duration_s, 3) if measure_duration_s > 0 else 0.0
    total_cpu_mean = mean([r["total_cpu_mcpu"] for r in valid_res])
    app_cpu_mean = mean([r["app_cpu_mcpu"] for r in valid_res])
    pan_cpu_mean = mean([r["panoptes_cpu_mcpu"] for r in valid_res])
    total_mem_mean = mean([r["total_mem_mib"] for r in valid_res])
    app_mem_mean = mean([r["app_mem_mib"] for r in valid_res])
    pan_mem_mean = mean([r["panoptes_mem_mib"] for r in valid_res])

    summary = {
        "scenario": scenario,
        "rep": rep,
        "target_rps": rate_rps,
        "achieved_rps": achieved_rps,
        "arrival_process": arrival_process,
        "requests_total": len(meas_reqs),
        "requests_error": err_cnt,
        "error_rate_pct": round(100.0 * err_cnt / len(meas_reqs), 3) if meas_reqs else 0.0,
        "p50_ms": round(percentile(ok_lat, 50), 2),
        "p95_ms": round(percentile(ok_lat, 95), 2),
        "p99_ms": round(percentile(ok_lat, 99), 2),
        "mean_ms": mean(ok_lat),
        "max_ms": round(max(ok_lat), 2) if ok_lat else 0.0,
        "corrected_p95_ms": round(percentile(ok_corr, 95), 2),
        "corrected_p99_ms": round(percentile(ok_corr, 99), 2),
        "app_cpu_mcpu_mean": app_cpu_mean,
        "panoptes_cpu_mcpu_mean": pan_cpu_mean,
        "total_cpu_mcpu_mean": total_cpu_mean,
        "mcpu_per_rps": round(total_cpu_mean / achieved_rps, 2) if achieved_rps > 0 else 0.0,
        "app_mem_mib_mean": app_mem_mean,
        "panoptes_mem_mib_mean": pan_mem_mean,
        "total_mem_mib_mean": total_mem_mean,
        "resource_samples": len(valid_res),
    }
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", choices=("s1", "s2", "s2_head10", "s2_tail"), required=True, help="s1 (Vanilla), s2 (Core PANOPTES 100%), s2_head10 (SDK 10% head) ou s2_tail (Collector tail sampling)")
    ap.add_argument("--rep", type=int, default=1, help="Índice da replicação (cluster independente)")
    ap.add_argument("--rates", type=str, default="2,5,10", help="Taxas open-loop em req/s separadas por vírgula")
    ap.add_argument("--samples", type=int, default=15, help="Amostras de kubectl top por nível de taxa (padrão: 15 = 240s)")
    ap.add_argument("--sample-interval", type=float, default=16.0, help="Intervalo entre amostras em segundos (ADR-0003: 16s)")
    ap.add_argument("--warmup", type=float, default=20.0, help="Warm-up em segundos antes da janela de medição de cada nível")
    ap.add_argument("--cooldown", type=float, default=15.0, help="Cooldown entre níveis de taxa em segundos")
    ap.add_argument("--target-url", type=str, default="http://127.0.0.1:18080", help="URL local do port-forward do frontend-proxy")
    ap.add_argument("--timeout", type=float, default=10.0, help="Timeout HTTP por requisição (s)")
    ap.add_argument("--max-workers", type=int, default=64, help="Threads máximas do emissor open-loop")
    ap.add_argument("--arrival-process", choices=("poisson", "constant"), default="poisson")
    ap.add_argument("--seed", type=int, default=42, help="Seed determinística do processo de chegadas")
    ap.add_argument("--output-dir", type=Path, default=Path("."))
    ap.add_argument("--skip-kubectl", action="store_true", help="Pula kubectl top (apenas para testes locais)")
    ap.add_argument("--dry-run", action="store_true", help="Exibe o plano de taxas e duração estimada sem executar")
    args = ap.parse_args()

    rates = [float(x.strip()) for x in args.rates.split(",") if x.strip()]
    stage_s = args.warmup + args.samples * args.sample_interval
    total_s = len(rates) * stage_s + max(0, len(rates) - 1) * args.cooldown

    if args.dry_run:
        print(f"DRY-RUN open-loop ({args.scenario}, rep={args.rep}):")
        print(f"  taxas={rates} req/s ({args.arrival_process}), samples={args.samples}x{args.sample_interval:g}s, warmup={args.warmup:g}s")
        print(f"  duração estimada por cluster: {total_s:.0f}s ({total_s/60:.1f} min) | saída: {args.output_dir}")
        return

    args.output_dir.mkdir(parents=True, exist_ok=True)
    summaries = []
    for idx, rate in enumerate(rates):
        print(f"\n[{args.scenario.upper()} rep={args.rep}] Patamar {idx+1}/{len(rates)}: {rate:g} req/s ({args.arrival_process})...", flush=True)
        row = run_openloop_stage(
            scenario=args.scenario,
            rep=args.rep,
            rate_rps=rate,
            samples=args.samples,
            sample_interval_s=args.sample_interval,
            warmup_s=args.warmup,
            target_url=args.target_url,
            timeout_s=args.timeout,
            max_workers=args.max_workers,
            arrival_process=args.arrival_process,
            seed=args.seed + args.rep * 100 + idx,
            out_dir=args.output_dir,
            skip_kubectl=args.skip_kubectl,
        )
        summaries.append(row)
        print(
            f"  -> achieved={row['achieved_rps']} req/s | err={row['error_rate_pct']}% | "
            f"p50={row['p50_ms']}ms p95={row['p95_ms']}ms p99={row['p99_ms']}ms | "
            f"CPU={row['total_cpu_mcpu_mean']}m ({row['mcpu_per_rps']} mCPU/RPS) RAM={row['total_mem_mib_mean']}MiB",
            flush=True,
        )
        if idx + 1 < len(rates) and args.cooldown > 0:
            time.sleep(args.cooldown)

    sum_path = args.output_dir / f"{args.scenario}_rep{args.rep}_summary.csv"
    with open(sum_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summaries[0].keys()))
        w.writeheader()
        w.writerows(summaries)
    print(f"\n[OK] Resumo gravado em {sum_path}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
