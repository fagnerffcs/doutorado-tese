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

# 1. Accuracy comparison across all evaluated regimes (computed dynamically from CSVs)
def csv_acc_pct(fname):
    df = pd.read_csv(os.path.join(DATA_DIR, fname))
    return 100.0 * (df["accuracy"] == 1).mean()

acc_records = [
    ("S3 Log-Only\n(Seed 42)", csv_acc_pct("scenario3_diagnostic_trials.csv"), "#7f8c8d"),
    ("S3-Retest\n(Seed 42)", csv_acc_pct("scenario3_diagnostic_trials_stratified.csv"), "#95a5a6"),
    ("S3 Log-Only\n(Seed 43)", csv_acc_pct("scenario3_diagnostic_trials_seed43.csv"), "#34495e"),
    ("S4a Inclusive\n(Seed 42)", csv_acc_pct("scenario4_diagnostic_trials.csv"), "#c0392b"),
    ("S4a' Self-Time\n(Seed 42)", csv_acc_pct("scenario4a_selftime_trials.csv"), "#e67e22"),
    ("S3-Top\n(Seed 43)", csv_acc_pct("scenario3_kubectl_top_trials_seed43.csv"), "#5d6d7e"),
    ("S3-Top\n(Seed 42)", csv_acc_pct("scenario3_kubectl_top_trials.csv"), "#3498db"),
    ("S4b PANOPTES\n(Seed 43)", csv_acc_pct("scenario4b_optimized_trials_seed43.csv"), "#27ae60"),
    ("S4b PANOPTES\n(Seed 42)", csv_acc_pct("scenario4b_optimized_trials.csv"), "#2ecc71"),
    ("S4c Uncorr.\n(Seed 42)", csv_acc_pct("scenario4c_uncorrelated_trials.csv"), "#2980b9"),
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

# 3. Multi-deployment (k=5) CPU and RAM overhead distributions
rep_dir = os.path.join(DATA_DIR, "replications")
if os.path.isdir(rep_dir):
    cpu_rows = []
    ram_rows = []
    for rep in range(1, 6):
        s1 = pd.read_csv(os.path.join(rep_dir, f"scenario1_rep{rep}.csv"))
        s2 = pd.read_csv(os.path.join(rep_dir, f"scenario2_rep{rep}.csv"))
        cpu_rows.append({"Regime": "S1 Baseline\n(Sem OTel)", "Rep": f"Rep {rep}", "CPU (mCPU)": s1["total_cpu_millicores"].mean()})
        cpu_rows.append({"Regime": "S2 Workload\n(OTLP In-Band)", "Rep": f"Rep {rep}", "CPU (mCPU)": s2["workload_cpu_millicores"].mean()})
        cpu_rows.append({"Regime": "S2 Pilha PANOPTES\n(Out-of-Band)", "Rep": f"Rep {rep}", "CPU (mCPU)": s2["panoptes_cpu_millicores"].mean()})
        cpu_rows.append({"Regime": "S2 Total Cluster\n(Workload + Pilha)", "Rep": f"Rep {rep}", "CPU (mCPU)": s2["total_cluster_cpu_millicores"].mean()})

        ram_rows.append({"Regime": "S1 Baseline\n(Sem OTel)", "Rep": f"Rep {rep}", "RAM (MiB)": s1["total_memory_mib"].mean()})
        ram_rows.append({"Regime": "S2 Workload\n(OTLP In-Band)", "Rep": f"Rep {rep}", "RAM (MiB)": s2["workload_memory_mib"].mean()})
        ram_rows.append({"Regime": "S2 Pilha PANOPTES\n(Out-of-Band)", "Rep": f"Rep {rep}", "RAM (MiB)": s2["panoptes_memory_mib"].mean()})
        ram_rows.append({"Regime": "S2 Total Cluster\n(Workload + Pilha)", "Rep": f"Rep {rep}", "RAM (MiB)": s2["total_cluster_memory_mib"].mean()})

    df_cpu_k5 = pd.DataFrame(cpu_rows)
    plt.figure(figsize=(8.5, 5.2))
    sns.boxplot(data=df_cpu_k5, x="Regime", y="CPU (mCPU)", palette=["#95a5a6", "#e67e22", "#27ae60", "#c0392b"], width=0.52)
    sns.stripplot(data=df_cpu_k5, x="Regime", y="CPU (mCPU)", color="black", size=7, jitter=0.08, alpha=0.85)
    plt.ylabel("Consumo Médio por Implantação (mCPU)", fontsize=11)
    plt.xlabel("")
    plt.title("Sobrecarga de CPU em k = 5 Implantações Independentes (100% Tracing)", fontsize=11.5, fontweight="bold")
    plt.tight_layout()
    out_cpu_k5 = os.path.join(OUT_DIR, "k5_cpu_overhead.png")
    plt.savefig(out_cpu_k5, dpi=300)
    plt.close()
    print(f"[OK] Saved {out_cpu_k5}")

    df_ram_k5 = pd.DataFrame(ram_rows)
    plt.figure(figsize=(8.5, 5.2))
    sns.boxplot(data=df_ram_k5, x="Regime", y="RAM (MiB)", palette=["#95a5a6", "#3498db", "#e67e22", "#c0392b"], width=0.52)
    sns.stripplot(data=df_ram_k5, x="Regime", y="RAM (MiB)", color="black", size=7, jitter=0.08, alpha=0.85)
    plt.axhline(2457.6, color="#8e44ad", linestyle="--", linewidth=1.6, label="Teto H1,3 Pilha (30% de 8 GiB = 2.458 MiB)")
    plt.ylabel("Memória Residente Média por Implantação (MiB)", fontsize=11)
    plt.xlabel("")
    plt.title("Pegada de Memória (RSS) em k = 5 Implantações Independentes", fontsize=11.5, fontweight="bold")
    plt.legend(loc="upper left", fontsize=9.5, frameon=True)
    plt.tight_layout()
    out_ram_k5 = os.path.join(OUT_DIR, "k5_memory_overhead.png")
    plt.savefig(out_ram_k5, dpi=300)
    plt.close()
    print(f"[OK] Saved {out_ram_k5}")

    # 3b. English k=5 plots for the thesis document (Chapter 7)
    cpu_rows_en, ram_rows_en = [], []
    for rep in range(1, 6):
        s1 = pd.read_csv(os.path.join(rep_dir, f"scenario1_rep{rep}.csv"))
        s2 = pd.read_csv(os.path.join(rep_dir, f"scenario2_rep{rep}.csv"))
        cpu_rows_en.append({"Regime": "S1 Baseline\n(No OTel)", "Rep": f"Rep {rep}", "CPU (mCPU)": s1["total_cpu_millicores"].mean()})
        cpu_rows_en.append({"Regime": "S2 Workload\n(In-Band OTLP)", "Rep": f"Rep {rep}", "CPU (mCPU)": s2["workload_cpu_millicores"].mean()})
        cpu_rows_en.append({"Regime": "S2 PANOPTES Stack\n(Out-of-Band)", "Rep": f"Rep {rep}", "CPU (mCPU)": s2["panoptes_cpu_millicores"].mean()})
        cpu_rows_en.append({"Regime": "S2 Total Cluster\n(Workload + Stack)", "Rep": f"Rep {rep}", "CPU (mCPU)": s2["total_cluster_cpu_millicores"].mean()})

        ram_rows_en.append({"Regime": "S1 Baseline\n(No OTel)", "Rep": f"Rep {rep}", "RAM (MiB)": s1["total_memory_mib"].mean()})
        ram_rows_en.append({"Regime": "S2 Workload\n(In-Band OTLP)", "Rep": f"Rep {rep}", "RAM (MiB)": s2["workload_memory_mib"].mean()})
        ram_rows_en.append({"Regime": "S2 PANOPTES Stack\n(Out-of-Band)", "Rep": f"Rep {rep}", "RAM (MiB)": s2["panoptes_memory_mib"].mean()})
        ram_rows_en.append({"Regime": "S2 Total Cluster\n(Workload + Stack)", "Rep": f"Rep {rep}", "RAM (MiB)": s2["total_cluster_memory_mib"].mean()})

    df_cpu_en = pd.DataFrame(cpu_rows_en)
    plt.figure(figsize=(8.5, 5.2))
    sns.boxplot(data=df_cpu_en, x="Regime", y="CPU (mCPU)", palette=["#95a5a6", "#e67e22", "#27ae60", "#c0392b"], width=0.52)
    sns.stripplot(data=df_cpu_en, x="Regime", y="CPU (mCPU)", color="black", size=7, jitter=0.08, alpha=0.85)
    plt.ylabel("Deployment-Level Mean CPU (mCPU)", fontsize=11)
    plt.xlabel("")
    plt.title("Steady-State CPU Overhead Across k = 5 Independent Deployments (100% Tracing)", fontsize=11.5, fontweight="bold")
    plt.tight_layout()
    out_cpu_en = os.path.join(OUT_DIR, "k5_cpu_overhead_en.png")
    plt.savefig(out_cpu_en, dpi=300)
    plt.close()
    print(f"[OK] Saved {out_cpu_en}")

    df_ram_en = pd.DataFrame(ram_rows_en)
    plt.figure(figsize=(8.5, 5.2))
    sns.boxplot(data=df_ram_en, x="Regime", y="RAM (MiB)", palette=["#95a5a6", "#3498db", "#e67e22", "#c0392b"], width=0.52)
    sns.stripplot(data=df_ram_en, x="Regime", y="RAM (MiB)", color="black", size=7, jitter=0.08, alpha=0.85)
    plt.axhline(2457.6, color="#8e44ad", linestyle="--", linewidth=1.6, label="H1,3 Stack Ceiling (30% of 8 GiB = 2,458 MiB)")
    plt.ylabel("Deployment-Level Mean Resident Memory (MiB)", fontsize=11)
    plt.xlabel("")
    plt.title("Resident Memory Footprint (RSS) Across k = 5 Independent Deployments", fontsize=11.5, fontweight="bold")
    plt.legend(loc="upper left", fontsize=9.5, frameon=True)
    plt.tight_layout()
    out_ram_en = os.path.join(OUT_DIR, "k5_memory_overhead_en.png")
    plt.savefig(out_ram_en, dpi=300)
    plt.close()
    print(f"[OK] Saved {out_ram_en}")
