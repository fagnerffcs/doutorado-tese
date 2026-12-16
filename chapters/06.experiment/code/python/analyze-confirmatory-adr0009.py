#!/usr/bin/env python3
"""Análise Estatística Confirmatória Pré-Registrada — ADR-0009 (Seeds 44..58).

Implementa integralmente D3 (família confirmatória P1/P2 com correção de Holm
a alpha_família = 0.05), D4 (desfechos secundários/exploratórios incluindo FPR
nos 30 controles negativos no-fault e verificação de efeito de ordem) e D5
(critério pré-definido de interpretação).

Gera:
  - confirmatory_report_adr0009.md
  - confirmatory_summary_adr0009.csv
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
import random
from scipy import stats


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return (max(0.0, center - half), min(1.0, center + half))


def mcnemar_exact_p(b: int, c: int) -> float:
    n_disc = b + c
    if n_disc == 0:
        return 1.0
    return float(stats.binomtest(min(b, c), n_disc, 0.5, alternative="two-sided").pvalue)


def paired_diff_bootstrap_ci(
    pairs: list[tuple[int, int]], n_boot: int = 10000, seed: int = 20261214
) -> tuple[float, float, float]:
    """Retorna (diff_obs, ci_low, ci_high) para acc(4b) - acc(s3top)."""
    n = len(pairs)
    if n == 0:
        return (0.0, 0.0, 0.0)
    obs = sum(a4 - a3 for a4, a3 in pairs) / n
    rng = random.Random(seed)
    diffs = []
    for _ in range(n_boot):
        s = 0
        for _ in range(n):
            a4, a3 = pairs[rng.randrange(n)]
            s += (a4 - a3)
        diffs.append(s / n)
    diffs.sort()
    return (obs, diffs[int(0.025 * n_boot)], diffs[int(0.975 * n_boot)])


def kaplan_meier_rmst_and_median(
    times: list[float], events: list[int], tau: float = 300.0
) -> tuple[float, float]:
    """Calcula RMST(tau) e mediana KM (retorna tau se S(t) > 0.5 em tau)."""
    n = len(times)
    if n == 0:
        return (tau, tau)
    pts = sorted(zip(times, events), key=lambda x: x[0])
    s = 1.0
    prev_t = 0.0
    rmst = 0.0
    median = tau
    median_found = False
    at_risk = n
    i = 0
    while i < n:
        t = min(pts[i][0], tau)
        rmst += s * (t - prev_t)
        prev_t = t
        d = 0
        c = 0
        while i < n and pts[i][0] == pts[i - (d + c)][0] if (d + c) > 0 else True:
            t_cur = pts[i][0]
            if (d + c) > 0 and t_cur != pts[i - 1][0]:
                break
            if pts[i][1] == 1 and t_cur < tau:
                d += 1
            else:
                c += 1
            i += 1
        if d > 0 and at_risk > 0:
            s *= (1.0 - d / at_risk)
            if not median_found and s <= 0.5:
                median = t
                median_found = True
        at_risk -= (d + c)
        if prev_t >= tau:
            break
    if prev_t < tau:
        rmst += s * (tau - prev_t)
    return (rmst, median)


def rmst_diff_bootstrap_ci_stratified(
    by_seed: dict[int, list[dict]], n_boot: int = 10000, seed: int = 20261215
) -> tuple[float, float, float, float, float]:
    """Bootstrap estratificado por seed para RMST(4b), RMST(s3top) e delta = RMST(4b) - RMST(s3top)."""
    all_rows = [r for rows in by_seed.values() for r in rows]
    r4_obs, _ = kaplan_meier_rmst_and_median(
        [r["t4b"] for r in all_rows], [r["acc4b"] for r in all_rows]
    )
    r3_obs, _ = kaplan_meier_rmst_and_median(
        [r["ts3"] for r in all_rows], [r["accs3"] for r in all_rows]
    )
    delta_obs = r4_obs - r3_obs

    rng = random.Random(seed)
    seed_keys = sorted(by_seed.keys())
    deltas = []
    for _ in range(n_boot):
        t4, e4, t3, e3 = [], [], [], []
        for sk in seed_keys:
            rows = by_seed[sk]
            m = len(rows)
            for _ in range(m):
                r = rows[rng.randrange(m)]
                t4.append(r["t4b"])
                e4.append(r["acc4b"])
                t3.append(r["ts3"])
                e3.append(r["accs3"])
        r4, _ = kaplan_meier_rmst_and_median(t4, e4)
        r3, _ = kaplan_meier_rmst_and_median(t3, e3)
        deltas.append(r4 - r3)
    deltas.sort()
    return (r4_obs, r3_obs, delta_obs, deltas[int(0.025 * n_boot)], deltas[int(0.975 * n_boot)])


def vargha_delaney_a12(x_lower_better: list[float], y_baseline: list[float]) -> float:
    """P(X < Y) + 0.5*P(X == Y): > 0.5 favorece X (menor MTTDiag efetivo)."""
    nx, ny = len(x_lower_better), len(y_baseline)
    if nx == 0 or ny == 0:
        return 0.5
    wins = 0.0
    for x in x_lower_better:
        for y in y_baseline:
            if x < y:
                wins += 1.0
            elif x == y:
                wins += 0.5
    return wins / (nx * ny)


def load_confirmatory_pairs(conf_dir: Path, start_seed: int = 44, end_seed: int = 58) -> list[dict]:
    pairs = []
    for seed in range(start_seed, end_seed + 1):
        p3 = conf_dir / f"confirmatory_seed{seed}_s3top.csv"
        p4 = conf_dir / f"confirmatory_seed{seed}_4b.csv"
        if not p3.exists() or not p4.exists():
            raise SystemExit(f"Arquivos ausentes para seed {seed}: {p3} / {p4}")
        with open(p3, newline="") as f3, open(p4, newline="") as f4:
            r3 = {int(r["trial_id"]): r for r in csv.DictReader(f3)}
            r4 = {int(r["trial_id"]): r for r in csv.DictReader(f4)}
        if set(r3.keys()) != set(r4.keys()):
            raise SystemExit(f"Trial IDs divergem na seed {seed}")
        for tid in sorted(r3.keys()):
            a, b = r3[tid], r4[tid]
            if a["chaos_type"] != b["chaos_type"] or a["ground_truth"] != b["ground_truth"]:
                raise SystemExit(f"Pareamento inválido na seed {seed}, trial {tid}")
            acc3, acc4 = int(a["accuracy"]), int(b["accuracy"])
            t3, t4 = float(a["mttdiag_seconds"]), float(b["mttdiag_seconds"])
            # Tempo efetivo de diagnóstico (300s para falhas ou timeouts em trials com falha)
            eff3 = t3 if acc3 == 1 else 300.0
            eff4 = t4 if acc4 == 1 else 300.0
            pairs.append({
                "seed": seed,
                "trial_id": tid,
                "chaos": a["chaos_type"],
                "target": a["ground_truth"],
                "accs3": acc3,
                "acc4b": acc4,
                "ts3": t3,
                "t4b": t4,
                "eff_s3": eff3,
                "eff_4b": eff4,
                "cens_s3": a["censored"] == "True",
                "cens_4b": b["censored"] == "True",
                "diag_s3": a["diagnosed_target"],
                "diag_4b": b["diagnosed_target"],
                "mod_s3": a["detection_modality"],
                "mod_4b": b["detection_modality"],
                "pos_s3": int(a["arm_position"]),
                "pos_4b": int(b["arm_position"]),
                "order": a["arm_order"],
            })
    return pairs


def summarize_stratum(name: str, rows: list[dict], n_boot: int = 10000) -> dict:
    n = len(rows)
    k4 = sum(r["acc4b"] for r in rows)
    k3 = sum(r["accs3"] for r in rows)
    b = sum(1 for r in rows if r["acc4b"] == 1 and r["accs3"] == 0)
    c = sum(1 for r in rows if r["acc4b"] == 0 and r["accs3"] == 1)
    p_mc = mcnemar_exact_p(b, c)
    w4 = wilson_ci(k4, n)
    w3 = wilson_ci(k3, n)
    diff, d_lo, d_hi = paired_diff_bootstrap_ci([(r["acc4b"], r["accs3"]) for r in rows], n_boot=n_boot)
    a12 = vargha_delaney_a12([r["eff_4b"] for r in rows], [r["eff_s3"] for r in rows])
    return {
        "stratum": name,
        "n": n,
        "acc4b_k": k4,
        "acc4b_pct": round(100.0 * k4 / n, 2) if n else 0.0,
        "acc4b_ci_lo": round(100.0 * w4[0], 2),
        "acc4b_ci_hi": round(100.0 * w4[1], 2),
        "accs3_k": k3,
        "accs3_pct": round(100.0 * k3 / n, 2) if n else 0.0,
        "accs3_ci_lo": round(100.0 * w3[0], 2),
        "accs3_ci_hi": round(100.0 * w3[1], 2),
        "b_4b_only": b,
        "c_s3_only": c,
        "diff_pp": round(100.0 * diff, 2),
        "diff_ci_lo_pp": round(100.0 * d_lo, 2),
        "diff_ci_hi_pp": round(100.0 * d_hi, 2),
        "mcnemar_p": p_mc,
        "a12_eff_time": round(a12, 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--conf-dir", type=Path, default=Path("chapters/06.experiment/data/wsl/confirmatory"))
    ap.add_argument("--start-seed", type=int, default=44)
    ap.add_argument("--end-seed", type=int, default=58)
    ap.add_argument("--n-boot", type=int, default=10000)
    args = ap.parse_args()

    all_pairs = load_confirmatory_pairs(args.conf_dir, args.start_seed, args.end_seed)
    fault_pairs = [r for r in all_pairs if r["chaos"] != "no-fault"]
    neg_pairs = [r for r in all_pairs if r["chaos"] == "no-fault"]

    # Verificação de integridade de ordem
    first_4b = sum(1 for r in all_pairs if r["pos_4b"] == 1)
    first_s3 = sum(1 for r in all_pairs if r["pos_s3"] == 1)

    # Estratos principais e secundários
    nd_pairs = [r for r in fault_pairs if r["chaos"] == "network-delay"]
    nd_grpc = [r for r in nd_pairs if r["target"] != "shipping"]
    nd_http = [r for r in nd_pairs if r["target"] == "shipping"]
    cpu_pairs = [r for r in fault_pairs if r["chaos"] == "cpu-stress"]
    pk_pairs = [r for r in fault_pairs if r["chaos"] == "pod-kill"]

    strata_rows = [
        summarize_stratum("network-delay (P1 Confirmatório)", nd_pairs, args.n_boot),
        summarize_stratum("network-delay gRPC silencioso (exploratório)", nd_grpc, args.n_boot),
        summarize_stratum("network-delay HTTP shipping (exploratório)", nd_http, args.n_boot),
        summarize_stratum("cpu-stress (exploratório)", cpu_pairs, args.n_boot),
        summarize_stratum("pod-kill (exploratório)", pk_pairs, args.n_boot),
        summarize_stratum("Global com falha — 450 pares (exploratório)", fault_pairs, args.n_boot),
    ]

    # P1: McNemar exato em network-delay
    p1_row = strata_rows[0]
    p1_raw = p1_row["mcnemar_p"]

    # P2: Wilcoxon pareado sobre MTTDiag bruto (censura em 300s) + RMST(300s) bootstrap estratificado
    t4_all = [r["t4b"] for r in fault_pairs]
    t3_all = [r["ts3"] for r in fault_pairs]
    diffs_t = [a - b for a, b in zip(t4_all, t3_all)]
    wilc_raw_res = stats.wilcoxon(t4_all, t3_all, alternative="two-sided", zero_method="wilcox")
    p2_raw = float(wilc_raw_res.pvalue)

    # Também Wilcoxon sobre tempo efetivo (penalizando FP como 300s) como sensibilidade
    eff4_all = [r["eff_4b"] for r in fault_pairs]
    eff3_all = [r["eff_s3"] for r in fault_pairs]
    wilc_eff_res = stats.wilcoxon(eff4_all, eff3_all, alternative="two-sided", zero_method="wilcox")

    by_seed = defaultdict(list)
    for r in fault_pairs:
        by_seed[r["seed"]].append(r)
    r4_rmst, r3_rmst, rmst_delta, rmst_lo, rmst_hi = rmst_diff_bootstrap_ci_stratified(by_seed, n_boot=args.n_boot)
    _, km_med_4b = kaplan_meier_rmst_and_median(t4_all, [r["acc4b"] for r in fault_pairs])
    _, km_med_s3 = kaplan_meier_rmst_and_median(t3_all, [r["accs3"] for r in fault_pairs])

    # Correção de Holm para família F = {P1, P2} (m = 2, alpha = 0.05)
    fam = sorted([("P1", p1_raw), ("P2", p2_raw)], key=lambda x: x[1])
    holm_adj = {}
    holm_adj[fam[0][0]] = min(1.0, fam[0][1] * 2.0)
    holm_adj[fam[1][0]] = min(1.0, max(holm_adj[fam[0][0]], fam[1][1] * 1.0))

    p1_reject = holm_adj["P1"] < 0.05
    p2_reject = holm_adj["P2"] < 0.05

    # Critério D5 para P1
    if p1_reject and p1_row["b_4b_only"] > p1_row["c_s3_only"] and p1_row["diff_ci_lo_pp"] > 0:
        d5_verdict = "SUPERIORIDADE CONFIRMADA de PANOPTES (4b) em network-delay (P1 rejeitada sob Holm, b > c e IC 95% > 0)."
    elif p1_reject and p1_row["c_s3_only"] > p1_row["b_4b_only"]:
        d5_verdict = "SUPERIORIDADE DE S3-Top em network-delay (P1 rejeitada na direção contrária)."
    else:
        d5_verdict = "P1 NÃO REJEITADA sob Holm (avaliar poder efetivo conforme D5)."

    # Controles negativos no-fault (FPR e especificidade)
    n_neg = len(neg_pairs)
    fp4 = sum(1 for r in neg_pairs if r["acc4b"] == 0)
    fp3 = sum(1 for r in neg_pairs if r["accs3"] == 0)
    fpr4_ci = wilson_ci(fp4, n_neg)
    fpr3_ci = wilson_ci(fp3, n_neg)
    b_neg = sum(1 for r in neg_pairs if r["acc4b"] == 0 and r["accs3"] == 1)
    c_neg = sum(1 for r in neg_pairs if r["acc4b"] == 1 and r["accs3"] == 0)
    p_neg = mcnemar_exact_p(b_neg, c_neg)
    fp4_mods = Counter(r["mod_4b"] for r in neg_pairs if r["acc4b"] == 0)
    fp3_mods = Counter(r["mod_s3"] for r in neg_pairs if r["accs3"] == 0)

    # Checagem de efeito de ordem (arm_position 1 vs 2) nos 450 pares com falha
    acc4_pos1 = [r["acc4b"] for r in fault_pairs if r["pos_4b"] == 1]
    acc4_pos2 = [r["acc4b"] for r in fault_pairs if r["pos_4b"] == 2]
    acc3_pos1 = [r["accs3"] for r in fault_pairs if r["pos_s3"] == 1]
    acc3_pos2 = [r["accs3"] for r in fault_pairs if r["pos_s3"] == 2]

    # Modalidades de acerto do 4b e S3-Top nos 450 pares com falha
    mod4_ok = Counter(r["mod_4b"] for r in fault_pairs if r["acc4b"] == 1)
    mod3_ok = Counter(r["mod_s3"] for r in fault_pairs if r["accs3"] == 1)
    fp4_fault = sum(1 for r in fault_pairs if r["acc4b"] == 0 and not r["cens_4b"])
    fp3_fault = sum(1 for r in fault_pairs if r["accs3"] == 0 and not r["cens_s3"])
    to4_fault = sum(1 for r in fault_pairs if r["cens_4b"])
    to3_fault = sum(1 for r in fault_pairs if r["cens_s3"])

    # Grava CSV resumo
    csv_path = args.conf_dir / "confirmatory_summary_adr0009.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(strata_rows[0].keys()))
        w.writeheader()
        w.writerows(strata_rows)

    # Grava relatório Markdown completo
    md = [
        "# Relatório Confirmatório Pré-Registrado — ADR-0009 (Seeds 44–58)",
        "",
        "## 1. Auditoria de Integridade e Balanceamento",
        f"- **Seeds completas:** {args.start_seed}–{args.end_seed} ({args.end_seed - args.start_seed + 1} clusters K3d limpos independentes)",
        f"- **Total de pares verificados:** {len(all_pairs)} ({len(fault_pairs)} com falha + {len(neg_pairs)} controles negativos `no-fault`)",
        f"- **Balanceamento de ordem dos braços:** `4b` primeiro em {first_4b}/{len(all_pairs)} ({100*first_4b/len(all_pairs):.1f}%); `s3top` primeiro em {first_s3}/{len(all_pairs)} ({100*first_s3/len(all_pairs):.1f}%)",
        "",
        "## 2. Família Confirmatória (D3 — Correção de Holm, $\\alpha_{\\text{família}} = 0{,}05$)",
        "",
        "| ID | Hipótese | Estatística / Efeito | p-valor bruto | p-valor Holm | Decisão ($\\alpha=0{,}05$) |",
        "| :---: | :--- | :--- | :---: | :---: | :---: |",
        f"| **P1** | $H_{{1,2}}$: Acc `4b` ≠ `S3-Top` em `network-delay` ($n={p1_row['n']}$) | `4b` {p1_row['acc4b_pct']:.2f}% ({p1_row['acc4b_k']}/{p1_row['n']}) vs. `S3-Top` {p1_row['accs3_pct']:.2f}% ({p1_row['accs3_k']}/{p1_row['n']}); $b={p1_row['b_4b_only']}, c={p1_row['c_s3_only']}$; $\\Delta = {p1_row['diff_pp']:+.2f}$ pp [IC 95%: {p1_row['diff_ci_lo_pp']:+.2f}, {p1_row['diff_ci_hi_pp']:+.2f}] | {p1_raw:.6g} | **{holm_adj['P1']:.6g}** | **{'REJEITA H0' if p1_reject else 'NÃO REJEITA'}** |",
        f"| **P2** | $H_{{1,1}}$: MTTDiag `4b` ≠ `S3-Top` ($n={len(fault_pairs)}$) | Wilcoxon pareado $W={wilc_raw_res.statistic:.1f}$; RMST(300s): `4b` **{r4_rmst:.2f} s** vs. `S3-Top` **{r3_rmst:.2f} s** ($\\Delta = {rmst_delta:+.2f}$ s [IC 95% boot: {rmst_lo:+.2f}, {rmst_hi:+.2f}]); KM mediana: {km_med_4b:.2f} s vs. {km_med_s3:.2f} s | {p2_raw:.6g} | **{holm_adj['P2']:.6g}** | **{'REJEITA H0' if p2_reject else 'NÃO REJEITA'}** |",
        "",
        f"- **Veredito Pré-Definido (D5):** {d5_verdict}",
        f"- **Sensibilidade P2 (Wilcoxon sobre tempo efetivo penalizando FP=300 s):** $W={wilc_eff_res.statistic:.1f}$, $p={wilc_eff_res.pvalue:.6g}$",
        "",
        "## 3. Desfechos Estratificados e Exploratórios (D4)",
        "",
        "| Estrato | $n$ | `4b` Acc [IC Wilson 95%] | `S3-Top` Acc [IC Wilson 95%] | $b$ / $c$ | $\\Delta$ pp [IC 95%] | McNemar $p$ | $\\hat{{A}}_{{12}}$ (tempo efetivo) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in strata_rows:
        md.append(
            f"| {r['stratum']} | {r['n']} | {r['acc4b_pct']:.2f}% ({r['acc4b_k']}/{r['n']}) [{r['acc4b_ci_lo']:.1f}, {r['acc4b_ci_hi']:.1f}] | "
            f"{r['accs3_pct']:.2f}% ({r['accs3_k']}/{r['n']}) [{r['accs3_ci_lo']:.1f}, {r['accs3_ci_hi']:.1f}] | "
            f"{r['b_4b_only']} / {r['c_s3_only']} | {r['diff_pp']:+.2f} [{r['diff_ci_lo_pp']:+.2f}, {r['diff_ci_hi_pp']:+.2f}] | "
            f"{r['mcnemar_p']:.4g} | {r['a12_eff_time']:.3f} |"
        )

    md += [
        "",
        "## 4. Controles Negativos (`no-fault`, 300 s — Taxa de Falso Alarme / FPR)",
        f"- **Amostra:** $n = {n_neg}$ janelas *fault-free* pareadas (2 por seed).",
        f"- **PANOPTES (`4b`):** FPR = **{100*fp4/n_neg:.2f}%** ({fp4}/{n_neg}) [IC Wilson 95%: {100*fpr4_ci[0]:.1f}%, {100*fpr4_ci[1]:.1f}%] | Especificidade = **{100*(n_neg-fp4)/n_neg:.2f}%** | Modalidades de FP: `{dict(fp4_mods)}`",
        f"- **Native CLI (`S3-Top`):** FPR = **{100*fp3/n_neg:.2f}%** ({fp3}/{n_neg}) [IC Wilson 95%: {100*fpr3_ci[0]:.1f}%, {100*fpr3_ci[1]:.1f}%] | Especificidade = **{100*(n_neg-fp3)/n_neg:.2f}%** | Modalidades de FP: `{dict(fp3_mods)}`",
        f"- **Contraste pareado em `no-fault`:** McNemar exato $p = {p_neg:.4g}$ (`4b` FP só={b_neg}, `S3-Top` FP só={c_neg}).",
        "",
        "## 5. Sanidade Experimental (Carry-Over / Ordem dos Braços, Erros e Modalidades)",
        f"- **Efeito de ordem em `4b`:** Posição 1 = {100*sum(acc4_pos1)/len(acc4_pos1):.2f}% ({sum(acc4_pos1)}/{len(acc4_pos1)}) vs. Posição 2 = {100*sum(acc4_pos2)/len(acc4_pos2):.2f}% ({sum(acc4_pos2)}/{len(acc4_pos2)})",
        f"- **Efeito de ordem em `S3-Top`:** Posição 1 = {100*sum(acc3_pos1)/len(acc3_pos1):.2f}% ({sum(acc3_pos1)}/{len(acc3_pos1)}) vs. Posição 2 = {100*sum(acc3_pos2)/len(acc3_pos2):.2f}% ({sum(acc3_pos2)}/{len(acc3_pos2)})",
        f"- **Erros nos 450 trials com falha (`4b`):** {fp4_fault} falsos positivos ({100*fp4_fault/len(fault_pairs):.2f}%) + {to4_fault} timeouts ({100*to4_fault/len(fault_pairs):.2f}%)",
        f"- **Erros nos 450 trials com falha (`S3-Top`):** {fp3_fault} falsos positivos ({100*fp3_fault/len(fault_pairs):.2f}%) + {to3_fault} timeouts ({100*to3_fault/len(fault_pairs):.2f}%)",
        f"- **Modalidades de acerto (`4b`):** `{dict(mod4_ok)}`",
        f"- **Modalidades de acerto (`S3-Top`):** `{dict(mod3_ok)}`",
    ]

    md_path = args.conf_dir / "confirmatory_report_adr0009.md"
    md_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    print(f"\n[OK] Relatório salvo em {md_path} e {csv_path}")


if __name__ == "__main__":
    main()
