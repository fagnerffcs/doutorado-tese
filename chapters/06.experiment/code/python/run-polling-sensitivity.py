#!/usr/bin/env python3
"""Análise de sensibilidade da cadência de polling {2, 4, 8}s (Item 13 / ADR-0011).

Executa o bloco fatorial completo (12 combinações: 4 alvos × 3 tipos de falha)
contrastando os motores congelados S3-Top e PANOPTES 4b sob três intervalos de
polling (2s, 4s e 8s) no mesmo cluster limpo, com ordem de braços balanceada e
retomada incremental por (poll_interval, trial_id, arm).

Uso:
  python3 run-polling-sensitivity.py --seed 59 --intervals 2,4,8 --output-dir ./out
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import itertools
import json
import random
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("s3top", "4b")
MAX_INJECT_RETRIES = 5

HEADER = [
    "poll_interval_s", "trial_id", "arm", "arm_position", "arm_order",
    "chaos_type", "ground_truth", "diagnosed_target", "t0_epoch",
    "mttdiag_seconds", "accuracy", "censored", "detection_modality",
]


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_arm_orders(n: int, seed_tag: str):
    rng = random.Random(seed_tag)
    perms = list(itertools.permutations(ARMS))
    orders = []
    while len(orders) < n:
        blk = list(perms)
        rng.shuffle(blk)
        orders.extend(blk)
    return orders[:n]


def load_done(path: Path) -> set[tuple[int, int, str]]:
    if not path.exists():
        return set()
    with open(path, newline="") as f:
        return {(int(r["poll_interval_s"]), int(r["trial_id"]), r["arm"]) for r in csv.DictReader(f)}


def prepare_fault(engine, target: str, chaos: str) -> bool:
    manifest = engine.generate_chaos_manifest(target, chaos)
    with open("/tmp/current_chaos.yaml", "w") as m:
        m.write(manifest)
    return engine.inject_chaos_manifest("/tmp/current_chaos.yaml")


def run_s3top(s3, poll_s: int, trial: int, target: str, chaos: str, pos: int, order_str: str):
    s3.POLLING_INTERVAL_SECONDS = poll_s
    for attempt in range(1, MAX_INJECT_RETRIES + 1):
        s3.clean_cluster()
        s3.wait_for_workload_recovery()
        time.sleep(15)
        baseline_cpu = s3.query_kubectl_top_cpu()
        baseline_pods = s3.snapshot_kubectl_pods()
        if prepare_fault(s3, target, chaos):
            break
        print(f"  [RETRY] s3top poll={poll_s}s trial={trial} attempt={attempt}", flush=True)
    else:
        raise SystemExit(f"s3top: falha ao injetar caos no trial {trial}")

    t0 = time.time()
    t0_iso = datetime.fromtimestamp(t0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    time.sleep(s3.INITIAL_PROPAGATION_SLEEP)
    diagnosed, elapsed, modality = s3.run_vanilla_kubectl_top_rca_agent(t0, t0_iso, baseline_cpu, baseline_pods)

    if elapsed >= s3.TIMEOUT_SECONDS or diagnosed == "inconclusive":
        mttd, acc, cens, diagnosed = float(s3.TIMEOUT_SECONDS), 0, True, "inconclusive"
    else:
        mttd, cens = round(elapsed, 2), False
        acc = 1 if diagnosed == target else 0
    s3.clean_cluster()
    return [poll_s, trial, "s3top", pos, order_str, chaos, target, diagnosed, int(t0), mttd, acc, cens, modality]


def run_4b(p4b, poll_s: int, trial: int, target: str, chaos: str, pos: int, order_str: str, state: dict):
    p4b.POLLING_INTERVAL_SECONDS = poll_s
    for attempt in range(1, MAX_INJECT_RETRIES + 1):
        p4b.ensure_cluster_stability()
        p4b.clean_cluster()
        p4b.wait_for_workload_recovery()
        time.sleep(15)
        baseline_cpu, baseline_pods = p4b.prime_baselines(state["traces"], state["logs"])
        if prepare_fault(p4b, target, chaos):
            break
        print(f"  [RETRY] 4b poll={poll_s}s trial={trial} attempt={attempt}", flush=True)
        p4b.clean_cluster()
    else:
        raise SystemExit(f"4b: falha ao injetar caos no trial {trial}")

    t0 = time.time()
    time.sleep(p4b.INITIAL_PROPAGATION_SLEEP)
    verdict, elapsed = p4b.run_panoptes_rca_agent(t0, state["traces"], state["logs"], baseline_cpu, baseline_pods)

    if verdict is None or elapsed >= p4b.TIMEOUT_SECONDS:
        mttd, acc, cens, diagnosed, modality = float(p4b.TIMEOUT_SECONDS), 0, True, "inconclusive", "NONE_TIMEOUT"
    else:
        diagnosed = verdict["culprit"]
        modality = verdict["modality"]
        mttd, cens = round(elapsed, 2), False
        acc = 1 if diagnosed == target else 0
    p4b.clean_cluster()
    return [poll_s, trial, "4b", pos, order_str, chaos, target, diagnosed, int(t0), mttd, acc, cens, modality]


def summarize(csv_path: Path, out_dir: Path) -> None:
    rows = list(csv.DictReader(open(csv_path, newline="")))
    intervals = sorted({int(r["poll_interval_s"]) for r in rows})
    md = [
        "# Análise de Sensibilidade da Cadência de Polling (Item 13 / ADR-0011)",
        "",
        "| Intervalo (s) | Braço | n | Acurácia (%) | MTTDiag Mediana (s) | MTTDiag Média Efetiva (s) | Timeouts |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    summary_rows = []
    for iv in intervals:
        for arm in ("4b", "s3top"):
            sub = [r for r in rows if int(r["poll_interval_s"]) == iv and r["arm"] == arm]
            if not sub:
                continue
            n = len(sub)
            acc = 100.0 * sum(int(r["accuracy"]) for r in sub) / n
            eff_times = [float(r["mttdiag_seconds"]) if int(r["accuracy"]) == 1 else 300.0 for r in sub]
            med = statistics.median(eff_times)
            mean_eff = statistics.mean(eff_times)
            timeouts = sum(1 for r in sub if r["censored"] == "True")
            summary_rows.append({
                "poll_interval_s": iv, "arm": arm, "n": n,
                "accuracy_pct": round(acc, 2), "median_eff_s": round(med, 2),
                "mean_eff_s": round(mean_eff, 2), "timeouts": timeouts,
            })
            md.append(f"| {iv} | {arm} | {n} | {acc:.1f}% | {med:.2f} | {mean_eff:.2f} | {timeouts} |")

    (out_dir / "polling_sensitivity_summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    if summary_rows:
        with open(out_dir / "polling_sensitivity_summary.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
            w.writeheader()
            w.writerows(summary_rows)
    print("\n".join(md), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=59)
    ap.add_argument("--num-trials", type=int, default=12, help="Bloco fatorial completo (padrão: 12 = 4 alvos × 3 falhas)")
    ap.add_argument("--intervals", type=str, default="2,4,8", help="Intervalos de polling em segundos")
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    intervals = [int(x.strip()) for x in args.intervals.split(",") if x.strip()]
    s3 = _load("s3top_engine", "run-scenario3-kubectl-top-trials.py")
    p4b = _load("p4b_engine", "run-scenario4-optimized-trials.py")
    schedule = s3.build_balanced_trial_schedule(args.num_trials, seed=args.seed)

    if args.dry_run:
        print(f"DRY-RUN polling sensitivity: seed={args.seed}, trials={len(schedule)}, intervals={intervals} ({len(schedule)*len(intervals)} pares)")
        for idx, (t, c) in enumerate(schedule, 1):
            print(f"  T{idx:02d}: {t:8s} | {c}")
        return

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / f"polling_sensitivity_seed{args.seed}.csv"
    done = load_done(csv_path)
    is_new = not csv_path.exists() or csv_path.stat().st_size == 0

    p4b.ensure_port_forwards()
    state = {"traces": set(), "logs": set()}

    with open(csv_path, "a", newline="") as fh:
        writer = csv.writer(fh)
        if is_new:
            writer.writerow(HEADER)
            fh.flush()

        for iv in intervals:
            orders = build_arm_orders(len(schedule), f"poll-{args.seed}-{iv}")
            print(f"\n================ POLLING INTERVAL = {iv}s (SEED={args.seed}) ================", flush=True)
            for idx, ((target, chaos), order) in enumerate(zip(schedule, orders), 1):
                order_str = ">".join(order)
                for pos, arm in enumerate(order, 1):
                    if (iv, idx, arm) in done:
                        print(f"  [SKIP] poll={iv}s T{idx:02d} {arm}", flush=True)
                        continue
                    print(f"  [RUN] poll={iv}s T{idx:02d}/{len(schedule)} ({target}/{chaos}) arm={arm} pos={pos} ({order_str})", flush=True)
                    if arm == "s3top":
                        row = run_s3top(s3, iv, idx, target, chaos, pos, order_str)
                    else:
                        row = run_4b(p4b, iv, idx, target, chaos, pos, order_str, state)
                    writer.writerow(row)
                    fh.flush()
                    print(f"    -> diag={row[7]} gt={target} acc={row[10]} t={row[9]}s mod={row[12]}", flush=True)

    summarize(csv_path, args.output_dir)


if __name__ == "__main__":
    main()
