#!/usr/bin/env python3
"""Análise de poder pré-registrada (ADR-0009) para o contraste primário S3-Top vs. PANOPTES 4b.

Usa os CSVs pareados existentes (SEED=42 e SEED=43) apenas como *dados-piloto* para
estimar parâmetros de efeito. Não gera inferência confirmatória.

Saídas (em --out):
  pilot_pairs_summary.csv      contagens pareadas (b, c, concordantes) global e por estrato
  power_curves_<stratum>.csv   poder exato do McNemar em função de N (cenários piloto/conservador/otimista)
  required_n.csv               N mínimo para poder alvo, por estrato e cenário
  assurance.csv                "assurance" bayesiana (poder esperado sob incerteza do piloto)
  mttdiag_power.csv            poder do Wilcoxon pareado em MTTDiag por reamostragem dos pares-piloto
  power_report.md              resumo legível

Dependências: numpy, pandas, scipy.
Uso:
  python3 power-analysis-adr0009.py [--data DIR] [--out DIR] [--alpha 0.05] [--power 0.80]
"""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
DEFAULT_DATA = HERE.parent.parent / "data" / "wsl"
DEFAULT_OUT = DEFAULT_DATA / "power_analysis"

# (arquivo S3-Top, arquivo 4b) por seed — comparador primário conforme ADR-0008.
PAIRS = {
    42: ("scenario3_kubectl_top_trials.csv", "scenario4b_optimized_trials.csv"),
    43: ("scenario3_kubectl_top_trials_seed43.csv", "scenario4b_optimized_trials_seed43.csv"),
}
STRATA = ["global", "cpu-stress", "pod-kill", "network-delay"]
N_GRID = [30, 60, 90, 120, 150, 180, 240, 300, 400, 500, 600]


# ----------------------------------------------------------------- dados
def load_pairs(data_dir: Path) -> pd.DataFrame:
    frames = []
    for seed, (f_top, f_4b) in PAIRS.items():
        a = pd.read_csv(data_dir / f_top).rename(
            columns={"accuracy": "acc_top", "mttdiag_seconds": "t_top", "censored": "cens_top"})
        b = pd.read_csv(data_dir / f_4b).rename(
            columns={"accuracy": "acc_4b", "mttdiag_seconds": "t_4b", "censored": "cens_4b"})
        m = a[["trial_id", "chaos_type", "ground_truth", "acc_top", "t_top", "cens_top"]].merge(
            b[["trial_id", "chaos_type", "ground_truth", "acc_4b", "t_4b", "cens_4b"]],
            on="trial_id", suffixes=("", "_4b"))
        mism = ((m.chaos_type != m.chaos_type_4b) | (m.ground_truth != m.ground_truth_4b)).sum()
        if mism:
            raise SystemExit(f"seed {seed}: {mism} trials com (alvo, falha) divergentes — pareamento inválido")
        m["seed"] = seed
        frames.append(m.drop(columns=["chaos_type_4b", "ground_truth_4b"]))
    return pd.concat(frames, ignore_index=True)


def discordance(df: pd.DataFrame) -> dict:
    n = len(df)
    b = int(((df.acc_4b == 1) & (df.acc_top == 0)).sum())   # 4b acerta, top erra
    c = int(((df.acc_4b == 0) & (df.acc_top == 1)).sum())   # top acerta, 4b erra
    return dict(n=n, b=b, c=c, concord=n - b - c,
                acc_4b=float(df.acc_4b.mean()), acc_top=float(df.acc_top.mean()))


# ----------------------------------------------------------------- poder exato McNemar
def mcnemar_power(n: int, p_b: float, p_c: float, alpha: float) -> float:
    """Poder exato do teste McNemar exato (binomial bicaudal sobre os discordantes).

    Cada par é (4b acerta/top erra) com prob p_b, (top acerta/4b erra) com p_c,
    concordante com 1-p_b-p_c. D ~ Bin(n, p_b+p_c); b|D ~ Bin(D, p_b/(p_b+p_c)).
    """
    pd_ = p_b + p_c
    if pd_ <= 0:
        return 0.0
    q = min(max(p_b / pd_, 1e-12), 1 - 1e-12)
    d = np.arange(1, n + 1)
    pmf_d = stats.binom.pmf(d, n, min(pd_, 1 - 1e-12))
    kl = _crit_vec(n, alpha)  # rejeita se b <= kl ou b >= d-kl; kl<0 => nunca rejeita
    valid = kl >= 0
    rej = np.zeros(n)
    rej[valid] = (stats.binom.cdf(kl[valid], d[valid], q)
                  + stats.binom.sf(d[valid] - kl[valid] - 1, d[valid], q))
    return float((pmf_d * rej).sum())


@lru_cache(maxsize=None)
def _crit_vec(n: int, alpha: float) -> np.ndarray:
    return np.array([_crit(dd, alpha) for dd in range(1, n + 1)])


@lru_cache(maxsize=None)
def _crit(dd: int, alpha: float) -> int:
    """Maior kl tal que P(b<=kl | D=dd, p=.5) bicaudal <= alpha; -1 se nenhum."""
    k = np.arange(0, dd // 2 + 1)
    pv = np.minimum(1.0, 2 * stats.binom.cdf(k, dd, 0.5))
    ok = np.nonzero(pv <= alpha)[0]
    return int(ok.max()) if len(ok) else -1


def required_n(p_b: float, p_c: float, alpha: float, target: float, n_max: int = 3000) -> int | None:
    if p_b <= p_c:
        return None
    lo, hi = 10, n_max
    if mcnemar_power(hi, p_b, p_c, alpha) < target:
        return None
    # poder do teste exato é quase monotônico (dente-de-serra); varre em passos de 1 a partir da bissecção
    while lo < hi:
        mid = (lo + hi) // 2
        if mcnemar_power(mid, p_b, p_c, alpha) >= target:
            hi = mid
        else:
            lo = mid + 1
    # garante estabilidade: exige poder >= alvo em n e nos próximos 10 valores
    n = lo
    while any(mcnemar_power(n + i, p_b, p_c, alpha) < target for i in range(0, 11)):
        n += 1
        if n > n_max:
            return None
    return n


# ----------------------------------------------------------------- cenários de efeito
def scenarios(b: int, c: int, n: int, z: float = 1.2816) -> dict[str, tuple[float, float]]:
    """Três cenários de (p_b, p_c) por par.

    piloto:        proporções observadas;
    conservador:   desloca b para o limite inferior e c para o superior de IC de Wilson (~80% bilateral);
    otimista:      o inverso.
    """
    def wil(k):
        lo, hi = stats.binomtest(k, n).proportion_ci(confidence_level=0.80, method="wilson")
        return lo, hi
    b_lo, b_hi = wil(b)
    c_lo, c_hi = wil(c)
    return {
        "piloto": (b / n, c / n),
        "conservador": (b_lo, c_hi),
        "otimista": (b_hi, c_lo),
    }


def assurance(b: int, c: int, n_pairs_pilot: int, n_target: int, alpha: float,
              draws: int = 400, seed: int = 20261214) -> tuple[float, float, float]:
    """Poder esperado sob incerteza do piloto: (p_b,p_c,p_conc) ~ Dirichlet(contagens + 0.5)."""
    rng = np.random.default_rng(seed)
    conc = n_pairs_pilot - b - c
    samples = rng.dirichlet([b + 0.5, c + 0.5, conc + 0.5], size=draws)
    pw = np.array([mcnemar_power(n_target, s[0], s[1], alpha) for s in samples])
    return float(pw.mean()), float(np.quantile(pw, 0.10)), float(np.quantile(pw, 0.90))


# ----------------------------------------------------------------- poder do Wilcoxon (MTTDiag)
def mttdiag_power(df: pd.DataFrame, n: int, alpha: float, reps: int = 400, seed: int = 20261214) -> float:
    """Poder do Wilcoxon pareado sobre MTTDiag (censura em 300 s), reamostrando pares-piloto."""
    rng = np.random.default_rng(seed + n)
    d_all = (df.t_top - df.t_4b).to_numpy()
    hits = 0
    for _ in range(reps):
        d = d_all[rng.integers(0, len(d_all), size=n)]
        if np.allclose(d, 0):
            continue
        try:
            p = stats.wilcoxon(d, zero_method="wilcox", method="auto").pvalue
        except ValueError:
            continue
        hits += p <= alpha
    return hits / reps


# ----------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--power", type=float, default=0.80)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    df = load_pairs(args.data)

    # 1) resumo pareado
    rows, per_stratum = [], {}
    for s in STRATA:
        sub = df if s == "global" else df[df.chaos_type == s]
        d = discordance(sub)
        d["stratum"] = s
        d["mcnemar_exact_p"] = (stats.binomtest(d["b"], d["b"] + d["c"], 0.5).pvalue
                                if d["b"] + d["c"] > 0 else float("nan"))
        rows.append(d)
        per_stratum[s] = (sub, d)
    summary = pd.DataFrame(rows)[["stratum", "n", "acc_4b", "acc_top", "b", "c", "concord", "mcnemar_exact_p"]]
    summary.to_csv(args.out / "pilot_pairs_summary.csv", index=False)

    # 2) curvas de poder e N requerido
    req_rows, ass_rows = [], []
    frac_nd = len(df[df.chaos_type == "network-delay"]) / len(df)  # fração dos trials que são network-delay
    for s, (sub, d) in per_stratum.items():
        n_pilot, b, c = d["n"], d["b"], d["c"]
        scs = scenarios(b, c, n_pilot)
        curves = []
        for name, (p_b, p_c) in scs.items():
            for n in N_GRID:
                curves.append(dict(scenario=name, n=n, power=mcnemar_power(n, p_b, p_c, args.alpha)))
            n_req = required_n(p_b, p_c, args.alpha, args.power)
            # N total de trials necessário se o estrato ocupa fração f do desenho fatorial
            frac = 1.0 if s == "global" else n_pilot / len(df)
            req_rows.append(dict(
                stratum=s, scenario=name, p_b=round(p_b, 4), p_c=round(p_c, 4),
                n_pairs_required_in_stratum=n_req,
                n_trials_total_required=(None if n_req is None else int(np.ceil(n_req / frac)))))
        pd.DataFrame(curves).to_csv(args.out / f"power_curves_{s}.csv", index=False)

        for n in (60, 120, 240, 360):
            m, lo, hi = assurance(b, c, n_pilot, int(n * (1.0 if s == "global" else n_pilot / len(df))), args.alpha)
            ass_rows.append(dict(stratum=s, n_trials_total=n, assurance_mean=m, p10=lo, p90=hi))
    req = pd.DataFrame(req_rows)
    req.to_csv(args.out / "required_n.csv", index=False)
    ass = pd.DataFrame(ass_rows)
    ass.to_csv(args.out / "assurance.csv", index=False)

    # 3) poder para MTTDiag
    mt = pd.DataFrame([dict(n=n, wilcoxon_power=mttdiag_power(df, n, args.alpha)) for n in (30, 60, 90, 120, 180, 240)])
    mt.to_csv(args.out / "mttdiag_power.csv", index=False)

    # 4) relatório
    def md(t: pd.DataFrame) -> str:
        return t.to_markdown(index=False) if hasattr(t, "to_markdown") and _has_tabulate() else "```\n" + t.to_string(index=False) + "\n```"

    rep = [
        "# Análise de poder pré-registrada (ADR-0009)",
        "",
        f"α = {args.alpha}, poder alvo = {args.power}, McNemar exato bicaudal; dados-piloto = S3-Top vs 4b, SEED 42+43 "
        f"({len(df)} pares). Fração de trials network-delay no piloto: {frac_nd:.2f}.",
        "",
        "## Contagens pareadas do piloto", md(summary.round(4)), "",
        "## N requerido (pares no estrato e trials totais do desenho fatorial)", md(req), "",
        "## Assurance (poder esperado sob incerteza do piloto)", md(ass.round(3)), "",
        "## Poder do Wilcoxon pareado em MTTDiag (bootstrap de pares-piloto)", md(mt.round(3)), "",
        "> Interpretação: o piloto é pequeno; os intervalos refletem essa incerteza. Use o cenário *conservador* "
        "como N de planejamento e registre o N escolhido no ADR-0009 antes de coletar dados.",
    ]
    (args.out / "power_report.md").write_text("\n".join(rep), encoding="utf-8")
    print("\n".join(rep))


def _has_tabulate() -> bool:
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    main()
