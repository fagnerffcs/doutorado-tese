#!/usr/bin/env python3
import csv
import glob
import math
import os
import random
import statistics
from scipy import stats
from lifelines import KaplanMeierFitter
from lifelines.statistics import logrank_test


DATA_DIR = "/mnt/e/CIN - UFPE/Doutorado/doutorado-tese/chapters/06.experiment/data/wsl"
REP_DIR = os.path.join(DATA_DIR, "replications")


def wilson_ci(k, n, z=1.959963984540054):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return max(0.0, 100.0 * (center - half)), min(100.0, 100.0 * (center + half))


def effective_time(row):
    # For survival / time-to-correct-diagnosis: incorrect non-censored attributions did not
    # correctly diagnose the fault, so treat accuracy==1 as event=1 and failure as censored at 300s
    # OR use raw mttdiag_seconds for raw convergence comparison. We compute both!
    acc = int(row["accuracy"])
    t = float(row["mttdiag_seconds"])
    return (t if acc == 1 else 300.0), acc


def rmst_300(times, events):
    kmf = KaplanMeierFitter()
    kmf.fit(durations=times, event_observed=events)
    sf = kmf.survival_function_["KM_estimate"]
    t_idx = list(sf.index)
    s_vals = list(sf.values)
    area = 0.0
    prev_t, prev_s = 0.0, 1.0
    for ti, si in zip(t_idx, s_vals):
        if ti > 300.0:
            area += (300.0 - prev_t) * prev_s
            prev_t = 300.0
            break
        area += (ti - prev_t) * prev_s
        prev_t, prev_s = ti, si
    if prev_t < 300.0:
        area += (300.0 - prev_t) * prev_s
    med = kmf.median_survival_time_
    return med, area


def vargha_delaney_a12(x, y):
    # Probability that x < y (lower MTTDiag is better) + 0.5 * P(x == y)
    # Using effective time (300s for failed/censored)
    nx, ny = len(x), len(y)
    wins = 0.0
    for xi in x:
        for yi in y:
            if xi < yi:
                wins += 1.0
            elif xi == yi:
                wins += 0.5
    return wins / (nx * ny)


def bootstrap_a12_ci(x, y, n_boot=10000, seed=42):
    rng = random.Random(seed)
    n = len(x)
    vals = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        xb = [x[i] for i in idx]
        yb = [y[i] for i in idx]
        vals.append(vargha_delaney_a12(xb, yb))
    vals.sort()
    return vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot)]


def mcnemar_exact(a_rows, b_rows):
    b_only = 0  # A=1, B=0
    c_only = 0  # A=0, B=1
    for ra, rb in zip(a_rows, b_rows):
        aa, ab = int(ra["accuracy"]), int(rb["accuracy"])
        if aa == 1 and ab == 0:
            b_only += 1
        elif aa == 0 and ab == 1:
            c_only += 1
    n_disc = b_only + c_only
    if n_disc == 0:
        return 1.0, b_only, c_only
    p = stats.binomtest(min(b_only, c_only), n_disc, 0.5, alternative="two-sided").pvalue
    return p, b_only, c_only


def load_rows(filename):
    with open(os.path.join(DATA_DIR, filename), newline="") as f:
        return list(csv.DictReader(f))


def summarize_scenario(name, rows):
    n = len(rows)
    acc = sum(int(r["accuracy"]) for r in rows)
    cens = sum(r["censored"] == "True" for r in rows)
    lo, hi = wilson_ci(acc, n)
    eff_t = [effective_time(r)[0] for r in rows]
    ev = [effective_time(r)[1] for r in rows]
    med_km, rmst = rmst_300(eff_t, ev)
    raw_t = [float(r["mttdiag_seconds"]) for r in rows]
    print(f"{name:32s} | Acc={acc:2d}/{n} ({100*acc/n:5.2f}%, 95%CI [{lo:5.1f}%, {hi:5.1f}%]) | Cens={cens:2d} | KM-Med={med_km:6.2f}s | RMST={rmst:6.2f}s | RawMed={statistics.median(raw_t):6.2f}s")
    for ct in ["cpu-stress", "pod-kill", "network-delay"]:
        sub = [r for r in rows if r["chaos_type"] == ct]
        sa = sum(int(r["accuracy"]) for r in sub)
        slo, shi = wilson_ci(sa, len(sub))
        print(f"    {ct:15s}: {sa:2d}/{len(sub)} ({100*sa/len(sub):5.1f}%, 95%CI [{slo:5.1f}%, {shi:5.1f}%])")


def compare_pair(label, rows_a, rows_b, exclude_cpu=False):
    if exclude_cpu:
        rows_a = [r for r in rows_a if r["chaos_type"] != "cpu-stress"]
        rows_b = [r for r in rows_b if r["chaos_type"] != "cpu-stress"]
    ta = [effective_time(r)[0] for r in rows_a]
    ea = [effective_time(r)[1] for r in rows_a]
    tb = [effective_time(r)[0] for r in rows_b]
    eb = [effective_time(r)[1] for r in rows_b]
    lr = logrank_test(ta, tb, event_observed_A=ea, event_observed_B=eb)
    try:
        w_stat, w_p = stats.wilcoxon(tb, ta, alternative="two-sided")
    except ValueError:
        w_stat, w_p = 0.0, 1.0
    u_stat, u_p = stats.mannwhitneyu(tb, ta, alternative="two-sided")
    a12 = vargha_delaney_a12(tb, ta)
    a12_lo, a12_hi = bootstrap_a12_ci(tb, ta)
    mc_p, b_only, c_only = mcnemar_exact(rows_a, rows_b)
    print(f"Contrast [{label}] (N={len(rows_a)}):")
    print(f"  Log-Rank p = {lr.p_value:.4g} (chi2={lr.test_statistic:.2f}) | Wilcoxon paired p = {w_p:.4g} | MW-U p = {u_p:.4g}")
    print(f"  A12 (B faster than A) = {a12:.3f} (95%CI [{a12_lo:.3f}, {a12_hi:.3f}]) | McNemar p = {mc_p:.4g} (A-only={b_only}, B-only={c_only})")


def main():
    print("=== 1. OVERHEAD REPLICATIONS (k=5, DESCRIPTIVE + LOCUST RPS) ===")
    s1_files = sorted(glob.glob(os.path.join(REP_DIR, "scenario1_rep*.csv")))
    s2_files = sorted(glob.glob(os.path.join(REP_DIR, "scenario2_rep*.csv")))
    s1_cpu, s1_ram, s2_w_cpu, s2_w_ram, s2_tot_cpu, s2_tot_ram, s2_stack_cpu, s2_stack_ram = [], [], [], [], [], [], [], []
    s1_rps, s2_rps = [], []
    for p1, p2 in zip(s1_files, s2_files):
        r1 = list(csv.DictReader(open(p1)))
        r2 = list(csv.DictReader(open(p2)))
        s1_cpu.append(statistics.mean(float(x["total_cpu_millicores"]) for x in r1))
        s1_ram.append(statistics.mean(float(x["total_memory_mib"]) for x in r1))
        s2_w_cpu.append(statistics.mean(float(x["workload_cpu_millicores"]) for x in r2))
        s2_w_ram.append(statistics.mean(float(x["workload_memory_mib"]) for x in r2))
        s2_tot_cpu.append(statistics.mean(float(x["total_cluster_cpu_millicores"]) for x in r2))
        s2_tot_ram.append(statistics.mean(float(x["total_cluster_memory_mib"]) for x in r2))
        s2_stack_cpu.append(statistics.mean(float(x["panoptes_cpu_millicores"]) for x in r2))
        s2_stack_ram.append(statistics.mean(float(x["panoptes_memory_mib"]) for x in r2))
        if "locust_rps" in r1[0] and "locust_rps" in r2[0]:
            s1_rps.append(statistics.mean(float(x["locust_rps"]) for x in r1))
            s2_rps.append(statistics.mean(float(x["locust_rps"]) for x in r2))
    print(f"k={len(s1_cpu)} Stack/Workload CPU: {statistics.mean(100*p/w for p,w in zip(s2_stack_cpu,s2_w_cpu)):.2f}% | Stack/8GiB RAM: {statistics.mean(100*p/8192.0 for p in s2_stack_ram):.2f}%")
    if s1_rps and s2_rps:
        c1_rps = [c/r for c,r in zip(s1_cpu,s1_rps)]
        c2_rps = [c/r for c,r in zip(s2_tot_cpu,s2_rps)]
        print(f"Locust RPS: S1={statistics.mean(s1_rps):.2f} req/s ({statistics.mean(c1_rps):.2f} mCPU/RPS) | S2={statistics.mean(s2_rps):.2f} req/s ({statistics.mean(c2_rps):.2f} mCPU/RPS)")

    print("\n=== 2. RCA SCENARIO SUMMARIES ===")
    s3_log_42 = load_rows("scenario3_diagnostic_trials.csv")
    s3_retest_42 = load_rows("scenario3_diagnostic_trials_stratified.csv")
    s3_top_42 = load_rows("scenario3_kubectl_top_trials.csv")
    s4a_42 = load_rows("scenario4_diagnostic_trials.csv")
    s4a_prime = load_rows("scenario4a_selftime_trials.csv")
    s4c_42 = load_rows("scenario4c_uncorrelated_trials.csv")
    s4b_42 = load_rows("scenario4b_optimized_trials.csv")
    s3_log_43 = load_rows("scenario3_diagnostic_trials_seed43.csv")
    s3_top_43 = load_rows("scenario3_kubectl_top_trials_seed43.csv")
    s4b_43 = load_rows("scenario4b_optimized_trials_seed43.csv")

    for label, rows in [
        ("S3 log-only (seed=42)", s3_log_42),
        ("S3-Retest log-only (seed=42)", s3_retest_42),
        ("S3 kubectl-top (seed=42)", s3_top_42),
        ("S4a Inclusive (seed=42)", s4a_42),
        ("S4a' Tempo-self-time (seed=42)", s4a_prime),
        ("S4c Uncorrelated (seed=42)", s4c_42),
        ("S4b PANOPTES (seed=42)", s4b_42),
        ("S3 log-only (seed=43)", s3_log_43),
        ("S3 kubectl-top (seed=43)", s3_top_43),
        ("S4b PANOPTES (seed=43)", s4b_43),
    ]:
        summarize_scenario(label, rows)

    print("\n=== 3. KEY STATISTICAL CONTRASTS ===")
    compare_pair("S3_log_42 vs S4b_42 (all)", s3_log_42, s4b_42, exclude_cpu=False)
    compare_pair("S3_log_42 vs S4b_42 (no cpu-stress)", s3_log_42, s4b_42, exclude_cpu=True)
    compare_pair("S3_top_42 vs S4b_42 (all)", s3_top_42, s4b_42, exclude_cpu=False)
    compare_pair("S3_top_42 vs S4b_42 (no cpu-stress)", s3_top_42, s4b_42, exclude_cpu=True)
    compare_pair("S3_top_42 vs S4c_42 (all)", s3_top_42, s4c_42, exclude_cpu=False)
    compare_pair("S3_top_42 vs S4c_42 (no cpu-stress)", s3_top_42, s4c_42, exclude_cpu=True)
    compare_pair("S4a'_42 vs S4b_42 (all)", s4a_prime, s4b_42, exclude_cpu=False)
    compare_pair("S4a'_42 vs S4c_42 (all)", s4a_prime, s4c_42, exclude_cpu=False)
    compare_pair("S4c_42 vs S4b_42 (all)", s4c_42, s4b_42, exclude_cpu=False)
    compare_pair("S3_log_43 vs S4b_43 (all)", s3_log_43, s4b_43, exclude_cpu=False)
    compare_pair("S3_log_43 vs S4b_43 (no cpu-stress)", s3_log_43, s4b_43, exclude_cpu=True)
    compare_pair("S3_top_43 vs S4b_43 (all)", s3_top_43, s4b_43, exclude_cpu=False)
    compare_pair("S3_top_43 vs S4b_43 (no cpu-stress)", s3_top_43, s4b_43, exclude_cpu=True)

    lf42_path = os.path.join(DATA_DIR, "scenario3_kubectl_top_trials_logfirst.csv")
    lf43_path = os.path.join(DATA_DIR, "scenario3_kubectl_top_trials_seed43_logfirst.csv")
    if os.path.exists(lf42_path) and os.path.exists(lf43_path):
        print("\n=== 4. ADR-0008 BEFORE/AFTER S3-TOP PRECEDENCE (LOGS->TOP vs TOP->LOGS) ===")
        s3_lf_42 = load_rows("scenario3_kubectl_top_trials_logfirst.csv")
        s3_lf_43 = load_rows("scenario3_kubectl_top_trials_seed43_logfirst.csv")
        summarize_scenario("S3-Top BEFORE logs->top (42)", s3_lf_42)
        summarize_scenario("S3-Top AFTER  top->logs (42)", s3_top_42)
        compare_pair("S3-Top_logfirst_42 vs S3-Top_topfirst_42", s3_lf_42, s3_top_42, exclude_cpu=False)
        summarize_scenario("S3-Top BEFORE logs->top (43)", s3_lf_43)
        summarize_scenario("S3-Top AFTER  top->logs (43)", s3_top_43)
        compare_pair("S3-Top_logfirst_43 vs S3-Top_topfirst_43", s3_lf_43, s3_top_43, exclude_cpu=False)


if __name__ == "__main__":
    main()
