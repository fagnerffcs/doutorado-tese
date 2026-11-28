#!/usr/bin/env python3
import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from lifelines import KaplanMeierFitter

BASE_DIR = "/mnt/e/CIN - UFPE/Doutorado/doutorado-tese"
DATA_DIR = os.path.join(BASE_DIR, "chapters/06.experiment/data/wsl")
OUT_DIR = os.path.join(BASE_DIR, "images/results")
os.makedirs(OUT_DIR, exist_ok=True)


def load_eff(filename):
    df = pd.read_csv(os.path.join(DATA_DIR, filename))
    df["event"] = (df["accuracy"] == 1).astype(int)
    df["eff_time"] = df.apply(lambda r: float(r["mttdiag_seconds"]) if r["accuracy"] == 1 else 300.0, axis=1)
    return df


datasets = [
    ("S3 Log-Only (Seed 42, Acc=20.0%)", "scenario3_diagnostic_trials.csv", "#7f8c8d", "--", 2.0),
    ("S3 Log-Only (Seed 43, Acc=26.7%)", "scenario3_diagnostic_trials_seed43.csv", "#34495e", "-", 2.0),
    ("S4a' Tempo Self-Time (Seed 42, Acc=40.0%)", "scenario4a_selftime_trials.csv", "#e67e22", ":", 2.4),
    ("S3-Top kubectl top (Seed 43, Acc=60.0%)", "scenario3_kubectl_top_trials_seed43.csv", "#9b59b6", "--", 2.0),
    ("S3-Top kubectl top (Seed 42, Acc=66.7%)", "scenario3_kubectl_top_trials.csv", "#3498db", "-.", 2.2),
    ("S4b PANOPTES (Seed 43, Acc=80.0%)", "scenario4b_optimized_trials_seed43.csv", "#1e8449", "--", 2.5),
    ("S4b PANOPTES (Seed 42, Acc=83.3%)", "scenario4b_optimized_trials.csv", "#27ae60", "-", 2.8),
    ("S4c Uncorrelated 3-Pillar (Seed 42, Acc=86.7%)", "scenario4c_uncorrelated_trials.csv", "#2980b9", "-", 2.4),
]

sns.set_theme(style="whitegrid")
plt.figure(figsize=(10.5, 6.2))
ax = plt.gca()

for label, fname, color, ls, lw in datasets:
    df = load_eff(fname)
    kmf = KaplanMeierFitter()
    kmf.fit(durations=df["eff_time"], event_observed=df["event"], label=label)
    kmf.plot_survival_function(ax=ax, color=color, linestyle=ls, linewidth=lw, ci_show=False)

plt.ylabel("Probability of Fault Remaining Undiagnosed P(T > t)", fontsize=11.5)
plt.xlabel("Effective Time to Correct Diagnosis (Seconds)", fontsize=11.5)
plt.xlim(0, 310)
plt.ylim(0, 1.05)
plt.axvline(x=300, color="red", linestyle="--", alpha=0.6, label="Operational Timeout Ceiling (300 s)")
plt.legend(loc="upper right", fontsize=9.5, frameon=True)
plt.tight_layout()

out_km = os.path.join(OUT_DIR, "kaplan_meier_survival_curve.png")
plt.savefig(out_km, dpi=300)
plt.close()
print(f"[OK] Saved {out_km}")
