#!/usr/bin/env python3
"""Análise consolidada do benchmark de overhead open-loop (S1 vs. S2 por taxa).

Lê `s1_rep*_summary.csv` e `s2_rep*_summary.csv`, agrega média ± DP entre réplicas
independentes para cada patamar de taxa (req/s) e gera:
  - openloop_summary.csv : tabela numérica pronta para gráficos/LaTeX
  - openloop_summary.md  : relatório resumido com deltas de CPU, RAM, mCPU/RPS e p50/p95/p99
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
import statistics


def mean_sd(vals: list[float]) -> tuple[float, float]:
    if not vals:
        return 0.0, 0.0
    m = statistics.mean(vals)
    sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
    return round(m, 2), round(sd, 2)


def pct_delta(base: float, treat: float) -> float:
    return round(100.0 * (treat - base) / base, 2) if base > 0 else 0.0


def load_summaries(input_dir: Path) -> dict[tuple[str, float], list[dict]]:
    grouped: dict[tuple[str, float], list[dict]] = defaultdict(list)
    for path in sorted(input_dir.glob("*_rep*_summary.csv")):
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                key = (row["scenario"], float(row["target_rps"]))
                grouped[key].append(row)
    return grouped


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input-dir", type=Path, required=True)
    args = ap.parse_args()

    grouped = load_summaries(args.input_dir)
    rates = sorted({rate for (_, rate) in grouped.keys()})
    if not rates:
        raise SystemExit(f"Nenhum arquivo s[12]_rep*_summary.csv encontrado em {args.input_dir}")

    out_rows = []
    md_lines = [
        "# Benchmark de Overhead Open-Loop (S1 Vanilla vs. S2 Core PANOPTES sem Beyla)",
        "",
        "| Taxa alvo (req/s) | k (S1/S2) | CPU S1 -> S2 (mCPU) | Δ CPU (%) | RAM S1 -> S2 (MiB) | p50 S1 -> S2 (ms) | p95 S1 -> S2 (ms) | Δ p95 (%) | p99 S1 -> S2 (ms) | Δ p99 (%) |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]

    for r in rates:
        s1 = grouped.get(("s1", r), [])
        s2 = grouped.get(("s2", r), [])
        f = lambda rows, col: [float(x[col]) for x in rows]

        cpu1_m, cpu1_sd = mean_sd(f(s1, "total_cpu_mcpu_mean"))
        cpu2_m, cpu2_sd = mean_sd(f(s2, "total_cpu_mcpu_mean"))
        pan_cpu_m, _ = mean_sd(f(s2, "panoptes_cpu_mcpu_mean"))
        mem1_m, mem1_sd = mean_sd(f(s1, "total_mem_mib_mean"))
        mem2_m, mem2_sd = mean_sd(f(s2, "total_mem_mib_mean"))
        pan_mem_m, _ = mean_sd(f(s2, "panoptes_mem_mib_mean"))
        p50_1, _ = mean_sd(f(s1, "p50_ms"))
        p50_2, _ = mean_sd(f(s2, "p50_ms"))
        p95_1, _ = mean_sd(f(s1, "p95_ms"))
        p95_2, _ = mean_sd(f(s2, "p95_ms"))
        p99_1, _ = mean_sd(f(s1, "p99_ms"))
        p99_2, _ = mean_sd(f(s2, "p99_ms"))
        mrps1, _ = mean_sd(f(s1, "mcpu_per_rps"))
        mrps2, _ = mean_sd(f(s2, "mcpu_per_rps"))

        d_cpu = pct_delta(cpu1_m, cpu2_m)
        d_p95 = pct_delta(p95_1, p95_2)
        d_p99 = pct_delta(p99_1, p99_2)

        out_rows.append({
            "target_rps": r,
            "k_s1": len(s1),
            "k_s2": len(s2),
            "s1_cpu_mean": cpu1_m, "s1_cpu_sd": cpu1_sd,
            "s2_cpu_mean": cpu2_m, "s2_cpu_sd": cpu2_sd,
            "s2_panoptes_cpu_mean": pan_cpu_m,
            "delta_cpu_pct": d_cpu,
            "s1_mcpu_per_rps": mrps1, "s2_mcpu_per_rps": mrps2,
            "s1_mem_mean": mem1_m, "s1_mem_sd": mem1_sd,
            "s2_mem_mean": mem2_m, "s2_mem_sd": mem2_sd,
            "s2_panoptes_mem_mean": pan_mem_m,
            "s1_p50_ms": p50_1, "s2_p50_ms": p50_2,
            "s1_p95_ms": p95_1, "s2_p95_ms": p95_2, "delta_p95_pct": d_p95,
            "s1_p99_ms": p99_1, "s2_p99_ms": p99_2, "delta_p99_pct": d_p99,
        })
        md_lines.append(
            f"| {r:g} | {len(s1)}/{len(s2)} | {cpu1_m} -> {cpu2_m} | {d_cpu:+.1f}% | "
            f"{mem1_m} -> {mem2_m} | {p50_1} -> {p50_2} | {p95_1} -> {p95_2} | {d_p95:+.1f}% | "
            f"{p99_1} -> {p99_2} | {d_p99:+.1f}% |"
        )

    csv_out = args.input_dir / "openloop_summary.csv"
    with open(csv_out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)

    # Tabela consolidada multi-política de trace sampling (se s2_head10 ou s2_tail presentes)
    scenarios_present = [sc for sc in ("s1", "s2", "s2_head10", "s2_tail")
                         if any((sc, r) in grouped for r in rates)]
    if len(scenarios_present) > 2:
        md_lines.extend([
            "",
            "## Curva Multi-Política de Trace Sampling (S1 vs. S2 100% vs. S2 Head-10% vs. S2 Tail-500ms/Error)",
            "",
            "| Cenário / Política | Taxa (req/s) | k | CPU Total (mCPU) | Stack CPU / RAM (% 8 GiB) | p50 (ms) | p95 (ms) | p99 (ms) | Δ CPU vs. S1 | Δ p95 vs. S1 |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
        ])
        policy_rows = []
        f = lambda rows, col: [float(x[col]) for x in rows]
        for r in rates:
            s1_rows = grouped.get(("s1", r), [])
            cpu1_m, _ = mean_sd(f(s1_rows, "total_cpu_mcpu_mean"))
            p95_1, _ = mean_sd(f(s1_rows, "p95_ms"))
            for sc in scenarios_present:
                rows = grouped.get((sc, r), [])
                if not rows:
                    continue
                cpu_m, cpu_sd = mean_sd(f(rows, "total_cpu_mcpu_mean"))
                pan_cpu, _ = mean_sd(f(rows, "panoptes_cpu_mcpu_mean"))
                pan_mem, _ = mean_sd(f(rows, "panoptes_mem_mib_mean"))
                mem_pct = round(100.0 * pan_mem / 8192.0, 1) if pan_mem > 0 else 0.0
                p50_m, _ = mean_sd(f(rows, "p50_ms"))
                p95_m, p95_sd = mean_sd(f(rows, "p95_ms"))
                p99_m, p99_sd = mean_sd(f(rows, "p99_ms"))
                d_cpu = pct_delta(cpu1_m, cpu_m) if sc != "s1" else 0.0
                d_p95 = pct_delta(p95_1, p95_m) if sc != "s1" else 0.0
                policy_rows.append({
                    "scenario": sc, "target_rps": r, "k": len(rows),
                    "total_cpu_mean": cpu_m, "total_cpu_sd": cpu_sd,
                    "panoptes_cpu_mean": pan_cpu, "panoptes_mem_mean": pan_mem, "panoptes_mem_pct_8gib": mem_pct,
                    "p50_ms": p50_m, "p95_ms": p95_m, "p95_sd": p95_sd, "p99_ms": p99_m, "p99_sd": p99_sd,
                    "delta_cpu_vs_s1_pct": d_cpu, "delta_p95_vs_s1_pct": d_p95,
                })
                md_lines.append(
                    f"| {sc} | {r:g} | {len(rows)} | {cpu_m} ± {cpu_sd} | {pan_cpu}m / {pan_mem} MiB ({mem_pct}%) | "
                    f"{p50_m} | {p95_m} | {p99_m} | {d_cpu:+.1f}% | {d_p95:+.1f}% |"
                )
        pol_csv = args.input_dir / "openloop_sampling_summary.csv"
        with open(pol_csv, "w", newline="") as f_out:
            w = csv.DictWriter(f_out, fieldnames=list(policy_rows[0].keys()))
            w.writeheader()
            w.writerows(policy_rows)

    md_out = args.input_dir / "openloop_summary.md"
    md_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print("\n".join(md_lines))
    print(f"\n[OK] Salvo em {csv_out} e {md_out}")


if __name__ == "__main__":
    main()
