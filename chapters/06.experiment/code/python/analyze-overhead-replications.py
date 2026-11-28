#!/usr/bin/env python3
import argparse
import csv
import glob
import os
import statistics


WORKER_CAPACITY_MCPU = 4000.0
WORKER_CAPACITY_MIB = 8192.0


def load_csv_means(path, cols):
    values = {c: [] for c in cols}
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            for c in cols:
                values[c].append(float(row[c]))
    return {c: statistics.mean(values[c]) for c in cols}


def main():
    parser = argparse.ArgumentParser(description="Analyze k-deployment overhead replications")
    parser.add_argument("--input-dir", default=".", help="Directory containing scenario1_rep*.csv and scenario2_rep*.csv")
    args = parser.parse_args()

    s1_files = sorted(glob.glob(os.path.join(args.input_dir, "scenario1_rep*.csv")))
    s2_files = sorted(glob.glob(os.path.join(args.input_dir, "scenario2_rep*.csv")))
    k = min(len(s1_files), len(s2_files))
    if k == 0:
        raise SystemExit("No replication CSV files found.")

    s1_means = [load_csv_means(p, ["total_cpu_millicores", "total_memory_mib"]) for p in s1_files[:k]]
    s2_means = [
        load_csv_means(p, [
            "workload_cpu_millicores", "workload_memory_mib",
            "panoptes_cpu_millicores", "panoptes_memory_mib",
            "total_cluster_cpu_millicores", "total_cluster_memory_mib"
        ])
        for p in s2_files[:k]
    ]

    print(f"=== Overhead Replication Summary (k = {k} independent deployments) ===")
    stack_div_s1_cpu, stack_div_s1_ram = [], []
    total_delta_cpu, total_delta_ram = [], []
    total_pct_cpu, total_pct_ram = [], []
    stack_div_w2_cpu, stack_div_w2_ram = [], []
    stack_worker_ram_pct = []

    for i in range(k):
        b_cpu = s1_means[i]["total_cpu_millicores"]
        b_ram = s1_means[i]["total_memory_mib"]
        w2_cpu = s2_means[i]["workload_cpu_millicores"]
        w2_ram = s2_means[i]["workload_memory_mib"]
        p_cpu = s2_means[i]["panoptes_cpu_millicores"]
        p_ram = s2_means[i]["panoptes_memory_mib"]
        t_cpu = s2_means[i]["total_cluster_cpu_millicores"]
        t_ram = s2_means[i]["total_cluster_memory_mib"]

        stack_div_s1_cpu.append(100.0 * p_cpu / b_cpu)
        stack_div_s1_ram.append(100.0 * p_ram / b_ram)
        total_delta_cpu.append(t_cpu - b_cpu)
        total_delta_ram.append(t_ram - b_ram)
        total_pct_cpu.append(100.0 * (t_cpu - b_cpu) / b_cpu)
        total_pct_ram.append(100.0 * (t_ram - b_ram) / b_ram)
        stack_div_w2_cpu.append(100.0 * p_cpu / w2_cpu)
        stack_div_w2_ram.append(100.0 * p_ram / w2_ram)
        stack_worker_ram_pct.append(100.0 * p_ram / WORKER_CAPACITY_MIB)

        print(
            f"Rep {i+1}: S1=({b_cpu:.1f}m, {b_ram:.1f}MiB) | "
            f"S2_W=({w2_cpu:.1f}m, {w2_ram:.1f}MiB) | "
            f"S2_Stack=({p_cpu:.1f}m, {p_ram:.1f}MiB) | "
            f"Delta=(+{t_cpu-b_cpu:.1f}m / +{100*(t_cpu-b_cpu)/b_cpu:.1f}%, "
            f"+{t_ram-b_ram:.1f}MiB / +{100*(t_ram-b_ram)/b_ram:.1f}%)"
        )

    def fmt(vals, unit="%"):
        m = statistics.mean(vals)
        sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
        return f"{m:.2f}{unit} (SD={sd:.2f})"

    print("\n--- Three Overhead Perspectives Across k Deployments ---")
    print(f"1. Stack / Baseline S1:   CPU = {fmt(stack_div_s1_cpu)} | RAM = {fmt(stack_div_s1_ram)}")
    print(f"2. Total S2 - Total S1:   CPU = +{fmt(total_delta_cpu, ' mCPU')} (+{fmt(total_pct_cpu)}) | RAM = +{fmt(total_delta_ram, ' MiB')} (+{fmt(total_pct_ram)})")
    print(f"3. Stack / Workload S2:   CPU = {fmt(stack_div_w2_cpu)} | RAM = {fmt(stack_div_w2_ram)}")
    print(f"4. Stack / Worker RAM (8 GiB): {fmt(stack_worker_ram_pct)}")


if __name__ == "__main__":
    main()
