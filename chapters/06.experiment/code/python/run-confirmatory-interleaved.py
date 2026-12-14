#!/usr/bin/env python3
"""Orquestrador confirmatório intercalado (ADR-0009): S3-Top x PANOPTES 4b no MESMO cluster.

Para cada trial i da agenda fatorial semeada (target_i, chaos_i), os braços executam
em sequência sobre o mesmo par (alvo, falha), em ORDEM RANDOMIZADA e balanceada por bloco
(permutações de braços embaralhadas; cada bloco de K! trials usa todas as ordens uma vez).
Isso substitui a execução em campanhas separadas (meses/versões diferentes) e neutraliza
deriva temporal e efeito de ordem.

Reutiliza, SEM alterar, as funções dos motores congelados:
  - run-scenario3-kubectl-top-trials.py   (braço `s3top`, ADR-0008)
  - run-scenario4-optimized-trials.py     (braço `4b`,    ADR-0007)

Saídas (em --output-dir), colunas dos CSVs originais + `arm_position` e `arm_order`:
  confirmatory_seed<S>_schedule.json   agenda e ordem dos braços (gravada ANTES da coleta)
  confirmatory_seed<S>_s3top.csv
  confirmatory_seed<S>_4b.csv
  confirmatory_seed<S>_4b_evidence_audit.jsonl

Atenção metodológica: ambos os braços rodam com a stack PANOPTES instalada (necessário para
intercalar). O S3-Top usa apenas kubectl get/top/logs, mas compartilha CPU/RAM do cluster com
a stack; isso deve ser declarado no ADR-0009 (ameaça à validade) e é simétrico entre braços.

Uso:
  python3 run-confirmatory-interleaved.py --seed 44 --output-dir ./out
  python3 run-confirmatory-interleaved.py --seed 44 --dry-run          # só imprime a agenda
  python3 run-confirmatory-interleaved.py --seed 44 --output-dir ./out # retoma de onde parou
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import itertools
import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("s3top", "4b")
MAX_INJECT_RETRIES = 5


# ----------------------------------------------------------------- carga dos motores congelados
def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # `main()` está protegido por __name__ == "__main__"
    return mod


def load_engines():
    return (_load("s3top_engine", "run-scenario3-kubectl-top-trials.py"),
            _load("p4b_engine", "run-scenario4-optimized-trials.py"))


# ----------------------------------------------------------------- agenda
def build_arm_orders(num_trials: int, arms, seed: int):
    """Ordem dos braços por trial: blocos balanceados de K! permutações embaralhadas.

    RNG independente do RNG da agenda fatorial (string distinta), reprodutível pela seed.
    """
    rng = random.Random(f"arm-order-{seed}")
    perms = list(itertools.permutations(arms))
    orders = []
    while len(orders) < num_trials:
        block = list(perms)
        rng.shuffle(block)
        orders.extend(block)
    return orders[:num_trials]


def build_schedule(s3, p4b, num_trials: int, seed: int, negative_controls: int = 0):
    sched_a = s3.build_balanced_trial_schedule(num_trials, seed=seed)
    sched_b = p4b.build_balanced_trial_schedule(num_trials, seed=seed)
    if sched_a != sched_b:
        raise SystemExit("Agendas fatoriais dos dois motores divergem — pareamento inválido.")
    entries = [(t, c) for (t, c) in sched_a]
    if negative_controls > 0:
        # Intercala controles negativos (no-fault) em posições determinísticas sem alterar
        # a permutação relativa dos trials fatoriais com falha.
        neg_rng = random.Random(f"neg-ctrl-{seed}")
        positions = sorted(neg_rng.sample(range(len(entries) + negative_controls), negative_controls))
        for pos in positions:
            entries.insert(pos, ("none", "no-fault"))
    orders = build_arm_orders(len(entries), ARMS, seed)
    return [dict(trial=i + 1, target=t, chaos=c, arm_order=list(o))
            for i, ((t, c), o) in enumerate(zip(entries, orders))]


# ----------------------------------------------------------------- utilidades de E/S
S3_HEADER = ["trial_id", "scenario", "chaos_type", "ground_truth", "diagnosed_target", "t0_epoch",
             "mttdiag_seconds", "accuracy", "censored", "detection_modality", "arm_position", "arm_order"]
P4B_HEADER = ["trial_id", "scenario", "chaos_type", "ground_truth", "diagnosed_target", "t0_epoch",
              "mttdiag_seconds", "accuracy", "censored", "detection_modality", "evidence_id",
              "evidence_summary", "arm_position", "arm_order"]


def done_trials(path: Path) -> set:
    if not path.exists():
        return set()
    with open(path, newline="") as f:
        return {int(r["trial_id"]) for r in csv.DictReader(f)}


def open_csv(path: Path, header):
    new = not path.exists() or path.stat().st_size == 0
    f = open(path, "a", newline="")
    w = csv.writer(f)
    if new:
        w.writerow(header)
        f.flush()
    return f, w


# ----------------------------------------------------------------- execução de um braço
def prepare_fault(engine, target, chaos):
    """Gera o manifesto e injeta a falha; retorna True se injetada (antes de T0)."""
    manifest = engine.generate_chaos_manifest(target, chaos)
    with open("/tmp/current_chaos.yaml", "w") as m:
        m.write(manifest)
    return engine.inject_chaos_manifest("/tmp/current_chaos.yaml")


def run_arm_s3top(s3, spec, position, order_str, writer, fh):
    target, chaos, trial = spec["target"], spec["chaos"], spec["trial"]
    is_negative = (chaos == "no-fault")
    for attempt in range(1, MAX_INJECT_RETRIES + 1):
        s3.clean_cluster()
        s3.wait_for_workload_recovery()
        print("  -> [s3top] estabilização (20s)...", flush=True)
        time.sleep(20)
        baseline_cpu = s3.query_kubectl_top_cpu()
        baseline_pods = s3.snapshot_kubectl_pods()
        if is_negative or prepare_fault(s3, target, chaos):
            break
        print(f"  [RETRY] s3top: injeção falhou antes de T0 (tentativa {attempt}).", flush=True)
    else:
        raise SystemExit(f"s3top: injeção impossível no trial {trial}")

    t0 = time.time()
    t0_iso = datetime.fromtimestamp(t0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    time.sleep(s3.INITIAL_PROPAGATION_SLEEP)
    diagnosed, elapsed, modality = s3.run_vanilla_kubectl_top_rca_agent(t0, t0_iso, baseline_cpu, baseline_pods)

    if is_negative:
        if elapsed >= s3.TIMEOUT_SECONDS or diagnosed == "inconclusive":
            mttd, acc, cens, diagnosed, modality = float(s3.TIMEOUT_SECONDS), 1, False, "none", "NONE_TRUE_NEGATIVE"
        else:
            mttd, acc, cens = round(elapsed, 2), 0, False
    elif elapsed >= s3.TIMEOUT_SECONDS or diagnosed == "inconclusive":
        mttd, acc, cens, diagnosed = float(s3.TIMEOUT_SECONDS), 0, True, "inconclusive"
    else:
        mttd, cens = round(elapsed, 2), False
        acc = 1 if diagnosed == target else 0
    print(f"  [RESULT s3top] diag={diagnosed} gt={target} acc={acc} t={mttd}s mod={modality}", flush=True)
    writer.writerow([trial, "Scenario_3_Kubectl_Top", chaos, target, diagnosed, round(t0, 3),
                     mttd, acc, cens, modality, position, order_str])
    fh.flush()
    s3.clean_cluster()


def run_arm_4b(p4b, spec, position, order_str, writer, fh, audit, state):
    target, chaos, trial = spec["target"], spec["chaos"], spec["trial"]
    is_negative = (chaos == "no-fault")
    for attempt in range(1, MAX_INJECT_RETRIES + 1):
        p4b.ensure_cluster_stability()
        p4b.clean_cluster()
        p4b.wait_for_workload_recovery()
        print("  -> [4b] estabilização (20s) e priming de caches...", flush=True)
        time.sleep(20)
        baseline_cpu, baseline_pods = p4b.prime_baselines(state["traces"], state["logs"])
        if is_negative or prepare_fault(p4b, target, chaos):
            break
        print(f"  [RETRY] 4b: injeção falhou antes de T0 (tentativa {attempt}).", flush=True)
        p4b.clean_cluster()
    else:
        raise SystemExit(f"4b: injeção impossível no trial {trial}")

    t0 = time.time()
    t0_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    time.sleep(p4b.INITIAL_PROPAGATION_SLEEP)
    verdict, elapsed = p4b.run_panoptes_rca_agent(t0, state["traces"], state["logs"], baseline_cpu, baseline_pods)

    if is_negative:
        if verdict is None or elapsed >= p4b.TIMEOUT_SECONDS:
            mttd, diagnosed, acc, cens = float(p4b.TIMEOUT_SECONDS), "none", 1, False
            modality, ev_id, ev_sum = "NONE_TRUE_NEGATIVE", "none", "True negative: no false alarm during 300s fault-free control window"
        else:
            mttd, diagnosed, acc, cens = round(elapsed, 2), verdict["culprit"], 0, False
            modality, ev_id, ev_sum = verdict["modality"], verdict["evidence_id"], verdict["summary"]
    elif verdict is None or elapsed >= p4b.TIMEOUT_SECONDS:
        mttd, diagnosed, acc, cens = float(p4b.TIMEOUT_SECONDS), "inconclusive", 0, True
        modality, ev_id, ev_sum = "NONE_TIMEOUT", "none", "Right-censored at 300s operational ceiling"
    else:
        mttd, diagnosed, cens = round(elapsed, 2), verdict["culprit"], False
        acc = 1 if diagnosed == target else 0
        modality, ev_id, ev_sum = verdict["modality"], verdict["evidence_id"], verdict["summary"]
    print(f"  [RESULT 4b] diag={diagnosed} gt={target} acc={acc} t={mttd}s mod={modality}", flush=True)
    writer.writerow([trial, "panoptes-4b", chaos, target, diagnosed, t0_iso, mttd, acc, cens,
                     modality, ev_id, ev_sum, position, order_str])
    fh.flush()
    audit.write(json.dumps({
        "trial_id": trial, "scenario": "panoptes-4b", "t0_epoch": t0_iso, "chaos_type": chaos,
        "ground_truth": target, "diagnosed_target": diagnosed, "mttdiag_seconds": mttd,
        "accuracy": acc, "censored": cens, "detection_modality": modality, "evidence_id": ev_id,
        "evidence_summary": ev_sum, "baseline_cpu_mcpu": baseline_cpu,
        "raw_verdict_payload": verdict if verdict else {}, "arm_position": position,
        "arm_order": order_str}) + "\n")
    audit.flush()
    p4b.clean_cluster()


# ----------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, required=True, help="Seed da agenda fatorial (confirmatória: 44..58)")
    ap.add_argument("--output-dir", type=Path, default=Path("."))
    ap.add_argument("--num-trials", type=int, default=30)
    ap.add_argument("--negative-controls", type=int, default=2,
                    help="Número de trials controle negativo (no-fault, 300s) intercalados por seed (padrão: 2)")
    ap.add_argument("--inter-arm-cooldown", type=int, default=30,
                    help="Segundos entre braços do mesmo par (além da recuperação/estabilização)")
    ap.add_argument("--dry-run", action="store_true", help="Imprime a agenda e sai (sem tocar no cluster)")
    args = ap.parse_args()

    s3, p4b = load_engines()
    schedule = build_schedule(s3, p4b, args.num_trials, args.seed, negative_controls=args.negative_controls)

    if args.dry_run:
        print(f"{'trial':>5}  {'chaos':<14} {'target':<9} arm_order")
        for s in schedule:
            print(f"{s['trial']:>5}  {s['chaos']:<14} {s['target']:<9} {' -> '.join(s['arm_order'])}")
        first = sum(1 for s in schedule if s["arm_order"][0] == "s3top")
        negs = sum(1 for s in schedule if s["chaos"] == "no-fault")
        print(f"\ns3top primeiro em {first}/{len(schedule)} trials; 4b primeiro em {len(schedule) - first}; no-fault={negs}.")
        return

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    prefix = out / f"confirmatory_seed{args.seed}"
    sched_path = Path(f"{prefix}_schedule.json")
    if sched_path.exists():  # retomada: a agenda gravada é a fonte da verdade (não regenerar)
        saved = json.loads(sched_path.read_text())["schedule"]
        if saved != schedule:
            raise SystemExit("Agenda gravada difere da regenerada (código/seed mudou?) — abortando.")
    else:
        sched_path.write_text(json.dumps({
            "seed": args.seed, "num_trials": args.num_trials,
            "negative_controls": args.negative_controls, "total_trials": len(schedule),
            "arms": ARMS, "created_utc": datetime.now(timezone.utc).isoformat(),
            "schedule": schedule}, indent=2))

    p_s3, p_4b, p_audit = Path(f"{prefix}_s3top.csv"), Path(f"{prefix}_4b.csv"), Path(f"{prefix}_4b_evidence_audit.jsonl")
    done = {"s3top": done_trials(p_s3), "4b": done_trials(p_4b)}

    print("=" * 70, flush=True)
    print(f"  CAMPANHA CONFIRMATÓRIA INTERCALADA (SEED={args.seed}) — S3-Top x 4b", flush=True)
    print("=" * 70, flush=True)

    p4b.ensure_port_forwards()
    state = {"traces": set(), "logs": set()}
    f_s3, w_s3 = open_csv(p_s3, S3_HEADER)
    f_4b, w_4b = open_csv(p_4b, P4B_HEADER)
    audit = open(p_audit, "a")
    try:
        for spec in schedule:
            order = spec["arm_order"]
            order_str = ">".join(order)
            print(f"\n[Trial {spec['trial']:02d}/{len(schedule)}] {spec['chaos']} -> {spec['target']} | ordem: {order_str}",
                  flush=True)
            for pos, arm in enumerate(order, start=1):
                if spec["trial"] in done[arm]:
                    print(f"  (retomada) {arm} já concluído no trial {spec['trial']}", flush=True)
                    continue
                print(f"  --- braço {pos}/{len(order)}: {arm}", flush=True)
                if arm == "s3top":
                    run_arm_s3top(s3, spec, pos, order_str, w_s3, f_s3)
                else:
                    run_arm_4b(p4b, spec, pos, order_str, w_4b, f_4b, audit, state)
                if pos < len(order):
                    time.sleep(args.inter_arm_cooldown)
    finally:
        f_s3.close()
        f_4b.close()
        audit.close()
    print(f"\n[OK] Seed {args.seed} concluída. Arquivos em {out}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
