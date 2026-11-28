#!/usr/bin/env python3
import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

BASE_DIR = "/mnt/e/CIN - UFPE/Doutorado/doutorado-tese"
DATA_DIR = os.path.join(BASE_DIR, "chapters/06.experiment/data/wsl")
OUT_DIR = os.path.join(BASE_DIR, "images/results")
os.makedirs(OUT_DIR, exist_ok=True)

sns.set_theme(style="whitegrid")

# 1. Accuracy comparison across all evaluated regimes
acc_records = [
    ("S3 Log-Only\n(Seed 42)", 20.00, "#7f8c8d"),
    ("S3-Retest\n(Seed 42)", 23.33, "#95a5a6"),
    ("S3 Log-Only\n(Seed 43)", 26.67, "#34495e"),
    ("S4a Inclusive\n(Seed 42)", 0.00, "#c0392b"),
    ("S4a' Self-Time\n(Seed 42)", 40.00, "#e67e22"),
    ("S3-Top\n(Seed 43)", 60.00, "#5d6d7e"),
    ("S3-Top\n(Seed 42)", 66.67, "#3498db"),
    ("S4b PANOPTES\n(Seed 43)", 80.00, "#27ae60"),
    ("S4b PANOPTES\n(Seed 42)", 83.33, "#2ecc71"),
    ("S4c Uncorr.\n(Seed 42)", 86.67, "#2980b9"),
]

plt.figure(figsize=(11.5, 5.5))
labels = [r[0] for r in acc_records]
vals = [r[1] for r in acc_records]
colors = [r[2] for r in acc_records]
bars = plt.bar(labels, vals, color=colors, edgecolor="black", linewidth=0.6)
for bar, v in zip(bars, vals):
    plt.text(bar.get_x() + bar.get_width() / 2.0, v + 1.8, f"{v:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold")
plt.ylim(0, 102)
plt.ylabel("Root-Cause Diagnostic Accuracy (%)", fontsize=11.5)
plt.xticks(fontsize=9)
plt.tight_layout()
out_acc = os.path.join(OUT_DIR, "final_accuracy_comparison.png")
plt.savefig(out_acc, dpi=300)
plt.close()
print(f"[OK] Saved {out_acc}")

# 2. Effective MTTDiag boxplot comparison across measured CSVs
mtt_files = [
    ("S3 Log\n(S42)", "scenario3_diagnostic_trials.csv"),
    ("S3 Log\n(S43)", "scenario3_diagnostic_trials_seed43.csv"),
    ("S4a' SelfTime\n(S42)", "scenario4a_selftime_trials.csv"),
    ("S3-Top\n(S43)", "scenario3_kubectl_top_trials_seed43.csv"),
    ("S3-Top\n(S42)", "scenario3_kubectl_top_trials.csv"),
    ("S4b\n(S43)", "scenario4b_optimized_trials_seed43.csv"),
    ("S4b\n(S42)", "scenario4b_optimized_trials.csv"),
    ("S4c\n(S42)", "scenario4c_uncorrelated_trials.csv"),
]

rows = []
for lbl, fname in mtt_files:
    df = pd.read_csv(os.path.join(DATA_DIR, fname))
    for _, r in df.iterrows():
        eff = float(r["mttdiag_seconds"]) if int(r["accuracy"]) == 1 else 300.0
        rows.append({"Scenario": lbl, "Effective MTTDiag (s)": eff})

df_plot = pd.DataFrame(rows)
plt.figure(figsize=(10.5, 5.5))
sns.boxplot(data=df_plot, x="Scenario", y="Effective MTTDiag (s)", palette="Set2")
plt.ylim(-5, 315)
plt.axhline(300, color="red", linestyle="--", alpha=0.6, label="Timeout Ceiling (300 s)")
plt.legend(loc="upper right")
plt.tight_layout()
out_mtt = os.path.join(OUT_DIR, "final_mttdiag_comparison.png")
plt.savefig(out_mtt, dpi=300)
plt.close()
print(f"[OK] Saved {out_mtt}")
