#!/usr/bin/env python3
import argparse
import csv
import glob
import os
import statistics


WORKER_CAPACITY_MCPU = 4000.0
WORKER_CAPACITY_MIB = 8192.0


def load_csv_means(path, cols, optional_cols=()):
    values = {c: [] for c in list(cols) + list(optional_cols)}
    present_optional = set()
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = set(reader.fieldnames or [])
        for oc in optional_cols:
            if oc in fieldnames:
                present_optional.add(oc)
        for row in reader:
            for c in cols:
                values[c].append(float(row[c]))
            for oc in present_optional:
                if row.get(oc) not in (None, ""):
                    values[oc].append(float(row[oc]))
    out = {c: statistics.mean(values[c]) for c in cols}
    for oc in present_optional:
        if values[oc]:
            out[oc] = statistics.mean(values[oc])
    return out


def main():
    parser = argparse.ArgumentParser(description="Analyze k-deployment overhead replications")
    parser.add_argument("--input-dir", default=".", help="Directory containing scenario1_rep*.csv and scenario2_rep*.csv")
    args = parser.parse_args()

    s1_files = sorted(glob.glob(os.path.join(args.input_dir, "scenario1_rep*.csv")))
    s2_files = sorted(glob.glob(os.path.join(args.input_dir, "scenario2_rep*.csv")))
    k = min(len(s1_files), len(s2_files))
    if k == 0:
        raise SystemExit("No replication CSV files found.")

    opt_cols = [
        "app_only_cpu_millicores",
        "app_only_memory_mib",
        "loadgen_cpu_millicores",
        "loadgen_memory_mib",
        "locust_rps",
        "locust_users",
    ]
    s1_means = [load_csv_means(p, ["total_cpu_millicores", "total_memory_mib"], opt_cols) for p in s1_files[:k]]
    s2_means = [
        load_csv_means(
            p,
            [
                "workload_cpu_millicores",
                "workload_memory_mib",
                "panoptes_cpu_millicores",
                "panoptes_memory_mib",
                "total_cluster_cpu_millicores",
                "total_cluster_memory_mib",
            ],
            opt_cols,
        )
        for p in s2_files[:k]
    ]

    print(f"=== Overhead Replication Summary (k = {k} independent deployments) ===")
    stack_div_s1_cpu, stack_div_s1_ram = [], []
    total_delta_cpu, total_delta_ram = [], []
    total_pct_cpu, total_pct_ram = [], []
    stack_div_w2_cpu, stack_div_w2_ram = [], []
    stack_worker_ram_pct = []

    s1_rps_list, s2_rps_list = [], []
    s1_mcpu_per_rps, s2_tot_mcpu_per_rps, s2_w_mcpu_per_rps = [], [], []
    s1_app_mcpu_per_rps, s2_app_mcpu_per_rps = [], []
    norm_delta_pct = []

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

        rps_suffix = ""
        r1 = s1_means[i].get("locust_rps", 0.0)
        r2 = s2_means[i].get("locust_rps", 0.0)
        if r1 > 0 and r2 > 0:
            s1_rps_list.append(r1)
            s2_rps_list.append(r2)
            c1_norm = b_cpu / r1
            c2_tot_norm = t_cpu / r2
            c2_w_norm = w2_cpu / r2
            s1_mcpu_per_rps.append(c1_norm)
            s2_tot_mcpu_per_rps.append(c2_tot_norm)
            s2_w_mcpu_per_rps.append(c2_w_norm)
            norm_delta_pct.append(100.0 * (c2_tot_norm - c1_norm) / c1_norm)
            if "app_only_cpu_millicores" in s1_means[i] and "app_only_cpu_millicores" in s2_means[i]:
                s1_app_mcpu_per_rps.append(s1_means[i]["app_only_cpu_millicores"] / r1)
                s2_app_mcpu_per_rps.append(s2_means[i]["app_only_cpu_millicores"] / r2)
            rps_suffix = (
                f" | RPS=(S1:{r1:.2f}, S2:{r2:.2f}) | "
                f"mCPU/RPS=(S1:{c1_norm:.1f}, S2_tot:{c2_tot_norm:.1f}, +{100*(c2_tot_norm-c1_norm)/c1_norm:.1f}%)"
            )

        print(
            f"Rep {i+1}: S1=({b_cpu:.1f}m, {b_ram:.1f}MiB) | "
            f"S2_W=({w2_cpu:.1f}m, {w2_ram:.1f}MiB) | "
            f"S2_Stack=({p_cpu:.1f}m, {p_ram:.1f}MiB) | "
            f"Delta=(+{t_cpu-b_cpu:.1f}m / +{100*(t_cpu-b_cpu)/b_cpu:.1f}%, "
            f"+{t_ram-b_ram:.1f}MiB / +{100*(t_ram-b_ram)/b_ram:.1f}%){rps_suffix}"
        )

    def fmt(vals, unit="%"):
        m = statistics.mean(vals)
        sd = statistics.stdev(vals) if len(vals) > 1 else 0.0
        lo, hi = min(vals), max(vals)
        return f"{m:.2f}{unit} (SD={sd:.2f}, range=[{lo:.2f}, {hi:.2f}])"

    print("\n--- Three Overhead Perspectives Across k Deployments ---")
    print(f"1. Stack / Baseline S1:   CPU = {fmt(stack_div_s1_cpu)} | RAM = {fmt(stack_div_s1_ram)}")
    print(f"2. Total S2 - Total S1:   CPU = +{fmt(total_delta_cpu, ' mCPU')} (+{fmt(total_pct_cpu)}) | RAM = +{fmt(total_delta_ram, ' MiB')} (+{fmt(total_pct_ram)})")
    print(f"3. Stack / Workload S2:   CPU = {fmt(stack_div_w2_cpu)} | RAM = {fmt(stack_div_w2_ram)}")
    print(f"4. Stack / Worker RAM (8 GiB): {fmt(stack_worker_ram_pct)}")

    if s1_rps_list and s2_rps_list:
        print("\n--- Throughput-Normalized Overhead (Locust RPS) ---")
        print(f"S1 Locust RPS:            {fmt(s1_rps_list, ' req/s')}")
        print(f"S2 Locust RPS:            {fmt(s2_rps_list, ' req/s')}")
        print(f"S1 Total CPU / RPS:       {fmt(s1_mcpu_per_rps, ' mCPU/(req/s)')}")
        print(f"S2 Workload CPU / RPS:    {fmt(s2_w_mcpu_per_rps, ' mCPU/(req/s)')}")
        print(f"S2 Total CPU / RPS:       {fmt(s2_tot_mcpu_per_rps, ' mCPU/(req/s)')} (Normalized Delta: +{fmt(norm_delta_pct)})")
        if s1_app_mcpu_per_rps and s2_app_mcpu_per_rps:
            app_deltas = [
                100.0 * (b - a) / a for a, b in zip(s1_app_mcpu_per_rps, s2_app_mcpu_per_rps)
            ]
            print(f"S1 App-Only CPU / RPS:    {fmt(s1_app_mcpu_per_rps, ' mCPU/(req/s)')}")
            print(f"S2 App-Only CPU / RPS:    {fmt(s2_app_mcpu_per_rps, ' mCPU/(req/s)')} (In-Band App Delta: +{fmt(app_deltas)})")


if __name__ == "__main__":
    main()
