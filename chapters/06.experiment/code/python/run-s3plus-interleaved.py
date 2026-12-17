#!/usr/bin/env python3
"""Orquestrador intercalado S3-Plus x PANOPTES 4b (Item 4 / ADR-0011).

Executa pares intercalados em ordem balanceada comparando S3-Plus
(kubectl get pods + get events + top CPU/RAM + logs) contra PANOPTES 4b
em seeds ineditas (ex.: 59, 60), incluindo controles negativos no-fault.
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
ARMS = ("s3plus", "4b")
MAX_INJECT_RETRIES = 5

S3P_HEADER = [
    "trial_id", "scenario", "chaos_type", "ground_truth", "diagnosed_target", "t0_epoch",
    "mttdiag_seconds", "accuracy", "censored", "detection_modality", "arm_position", "arm_order",
]
P4B_HEADER = [
    "trial_id", "scenario", "chaos_type", "ground_truth", "diagnosed_target", "t0_epoch",
    "mttdiag_seconds", "accuracy", "censored", "detection_modality", "evidence_id",
    "evidence_summary", "arm_position", "arm_order",
]


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_arm_orders(n: int, seed: int):
    rng = random.Random(f"s3plus-order-{seed}")
    perms = list(itertools.permutations(ARMS))
    orders = []
    while len(orders) < n:
        blk = list(perms)
        rng.shuffle(blk)
        orders.extend(blk)
    return orders[:n]


def build_schedule(s3p, p4b, num_trials: int, seed: int, negative_controls: int = 2):
    sched_a = s3p.build_balanced_trial_schedule(num_trials, seed=seed)
    sched_b = p4b.build_balanced_trial_schedule(num_trials, seed=seed)
    if sched_a != sched_b:
        raise SystemExit("Agendas fatoriais divergem.")
    entries = list(sched_a)
    if negative_controls > 0:
        neg_rng = random.Random(f"s3plus-neg-{seed}")
        for pos in sorted(neg_rng.sample(range(len(entries) + negative_controls), negative_controls)):
            entries.insert(pos, ("none", "no-fault"))
    orders = build_arm_orders(len(entries), seed)
    return [dict(trial=i + 1, target=t, chaos=c, arm_order=list(o))
            for i, ((t, c), o) in enumerate(zip(entries, orders))]


def done_trials(path: Path) -> set[int]:
    if not path.exists():
        return set()
    with open(path, newline="") as f:
        return {int(r["trial_id"]) for r in csv.DictReader(f)}


def open_csv(path: Path, header):
    is_new = not path.exists() or path.stat().st_size == 0
    fh = open(path, "a", newline="")
    w = csv.writer(fh)
    if is_new:
        w.writerow(header)
        fh.flush()
    return fh, w


def prepare_fault(engine, target: str, chaos: str) -> bool:
    manifest = engine.generate_chaos_manifest(target, chaos)
    with open("/tmp/current_chaos.yaml", "w") as m:
        m.write(manifest)
    return engine.inject_chaos_manifest("/tmp/current_chaos.yaml")


def run_arm_s3plus(s3p, spec, pos, order_str, writer, fh):
    target, chaos, trial = spec["target"], spec["chaos"], spec["trial"]
    is_neg = (chaos == "no-fault")
    for attempt in range(1, MAX_INJECT_RETRIES + 1):
        s3p.clean_cluster()
        s3p.wait_for_workload_recovery()
        time.sleep(20)
        base_cpu, base_mem = s3p.query_kubectl_top_cpu_mem()
        base_pods = s3p.snapshot_kubectl_pods()
        if is_neg or prepare_fault(s3p, target, chaos):
            break
        print(f"  [RETRY] s3plus trial={trial} attempt={attempt}", flush=True)
    else:
        raise SystemExit(f"s3plus: injeção impossível no trial {trial}")

    t0 = time.time()
    t0_iso = datetime.fromtimestamp(t0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    time.sleep(s3p.INITIAL_PROPAGATION_SLEEP)
    diagnosed, elapsed, modality = s3p.run_vanilla_kubectl_plus_rca_agent(t0, t0_iso, base_cpu, base_mem, base_pods)

    if is_neg:
        if elapsed >= s3p.TIMEOUT_SECONDS or diagnosed == "inconclusive":
            mttd, acc, cens, diagnosed, modality = float(s3p.TIMEOUT_SECONDS), 1, False, "none", "NONE_TRUE_NEGATIVE"
        else:
            mttd, acc, cens = round(elapsed, 2), 0, False
    elif elapsed >= s3p.TIMEOUT_SECONDS or diagnosed == "inconclusive":
        mttd, acc, cens, diagnosed = float(s3p.TIMEOUT_SECONDS), 0, True, "inconclusive"
    else:
        mttd, cens = round(elapsed, 2), False
        acc = 1 if diagnosed == target else 0
    print(f"  [RESULT s3plus] diag={diagnosed} gt={target} acc={acc} t={mttd}s mod={modality}", flush=True)
    writer.writerow([trial, "S3-Plus", chaos, target, diagnosed, int(t0), mttd, acc, cens, modality, pos, order_str])
    fh.flush()
    s3p.clean_cluster()


def run_arm_4b(p4b, spec, pos, order_str, writer, fh, state):
    target, chaos, trial = spec["target"], spec["chaos"], spec["trial"]
    is_neg = (chaos == "no-fault")
    for attempt in range(1, MAX_INJECT_RETRIES + 1):
        p4b.ensure_cluster_stability()
        p4b.clean_cluster()
        p4b.wait_for_workload_recovery()
        time.sleep(20)
        baseline_cpu, baseline_pods = p4b.prime_baselines(state["traces"], state["logs"])
        if is_neg or prepare_fault(p4b, target, chaos):
            break
        print(f"  [RETRY] 4b trial={trial} attempt={attempt}", flush=True)
        p4b.clean_cluster()
    else:
        raise SystemExit(f"4b: injeção impossível no trial {trial}")

    t0 = time.time()
    time.sleep(p4b.INITIAL_PROPAGATION_SLEEP)
    verdict, elapsed = p4b.run_panoptes_rca_agent(t0, state["traces"], state["logs"], baseline_cpu, baseline_pods)

    if is_neg:
        if verdict is None or elapsed >= p4b.TIMEOUT_SECONDS:
            mttd, acc, cens, diagnosed, modality, ev_id, ev_sum = float(p4b.TIMEOUT_SECONDS), 1, False, "none", "NONE_TRUE_NEGATIVE", "", ""
        else:
            mttd, acc, cens = round(elapsed, 2), 0, False
            diagnosed, modality = verdict["culprit"], verdict["modality"]
            ev_id, ev_sum = verdict.get("evidence_id", ""), verdict.get("summary", "")
    elif verdict is None or elapsed >= p4b.TIMEOUT_SECONDS:
        mttd, acc, cens, diagnosed, modality, ev_id, ev_sum = float(p4b.TIMEOUT_SECONDS), 0, True, "inconclusive", "NONE_TIMEOUT", "", ""
    else:
        diagnosed, modality = verdict["culprit"], verdict["modality"]
        ev_id, ev_sum = verdict.get("evidence_id", ""), verdict.get("summary", "")
        mttd, cens = round(elapsed, 2), False
        acc = 1 if diagnosed == target else 0
    print(f"  [RESULT 4b] diag={diagnosed} gt={target} acc={acc} t={mttd}s mod={modality}", flush=True)
    writer.writerow([trial, "4b", chaos, target, diagnosed, int(t0), mttd, acc, cens, modality, ev_id, ev_sum, pos, order_str])
    fh.flush()
    p4b.clean_cluster()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--num-trials", type=int, default=30)
    ap.add_argument("--negative-controls", type=int, default=2)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    s3p = _load("s3plus_engine", "run-scenario3-kubectl-plus-trials.py")
    p4b = _load("p4b_engine", "run-scenario4-optimized-trials.py")
    schedule = build_schedule(s3p, p4b, args.num_trials, args.seed, args.negative_controls)

    if args.dry_run:
        print(f"DRY-RUN S3-Plus x 4b seed={args.seed}: {len(schedule)} pares ({args.num_trials} falhas + {args.negative_controls} no-fault)")
        return

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / f"s3plus_seed{args.seed}_schedule.json").write_text(json.dumps(schedule, indent=2), encoding="utf-8")

    s3p_csv = args.output_dir / f"s3plus_seed{args.seed}_s3plus.csv"
    p4b_csv = args.output_dir / f"s3plus_seed{args.seed}_4b.csv"
    done_s3p = done_trials(s3p_csv)
    done_p4b = done_trials(p4b_csv)

    p4b.ensure_port_forwards()
    state = {"traces": set(), "logs": set()}
    f_s3p, w_s3p = open_csv(s3p_csv, S3P_HEADER)
    f_p4b, w_p4b = open_csv(p4b_csv, P4B_HEADER)
    try:
        for spec in schedule:
            t = spec["trial"]
            order_str = ">".join(spec["arm_order"])
            print(f"\n--- SEED={args.seed} TRIAL {t:02d}/{len(schedule)}: {spec['target']} / {spec['chaos']} ({order_str}) ---", flush=True)
            for pos, arm in enumerate(spec["arm_order"], 1):
                if arm == "s3plus":
                    if t in done_s3p:
                        print("  [SKIP] s3plus", flush=True)
                        continue
                    run_arm_s3plus(s3p, spec, pos, order_str, w_s3p, f_s3p)
                else:
                    if t in done_p4b:
                        print("  [SKIP] 4b", flush=True)
                        continue
                    run_arm_4b(p4b, spec, pos, order_str, w_p4b, f_p4b, state)
    finally:
        f_s3p.close()
        f_p4b.close()


if __name__ == "__main__":
    main()
