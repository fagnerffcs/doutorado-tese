# ADR-0011: Robustness and Sensitivity Analyses (Open-Loop Trace Sampling, Polling Cadence, and Strengthened Native Comparator S3-Plus)

- **Status:** Accepted & Executed
- **Date:** 2026-12-17
- **Deciders:** Fagner Fernandes Candido da Silva (DPROF CIn/UFPE)
- **Related ADRs:** ADR-0008 (S3-Top primary comparator), ADR-0009 (Preregistered confirmatory campaign), ADR-0010 (Aligned substrate & open-loop overhead)
- **Code Freeze Commit:** `46a1d83` (scripts) / `b90ada5` (Item 8 data) / `8299b92` (Item 13 data)

## Context

Following the preregistered confirmatory campaign (`ADR-0009`, 15 unseen seeds `44–58`) and the open-loop multi-rate overhead validation (`ADR-0010`), three residual methodological questions remained partially open:

1. **Item 8 (Trace-Sampling Policy Sensitivity under Open-Loop Load):** Does enabling SDK-level `10%` head sampling (`head_10pct`, `OTEL_TRACES_SAMPLER=parentbased_traceidratio`, `0.10`) or Collector-level tail sampling (`tail_latency_error`: `ERROR` + latency $\ge 500\,\text{ms}$ + `10%` baseline) eliminate the bimodal in-band application CPU and $p_{95}/p_{99}$ tail-latency spikes observed at $10\,\text{req/s}$ on 2-vCPU / 4-GiB K3d nodes?
2. **Item 13 (Polling Cadence Sensitivity):** Is the diagnostic latency ($MTTDiag$ / RMST) advantage of PANOPTES (`4b`) over `S3-Top` an artifact of the `4 s` polling cadence?
3. **Item 4 (Comparator Engineering Symmetry — `S3-Plus`):** Does strengthening the native Kubernetes CLI comparator with `kubectl get events --field-selector type=Warning` and `kubectl top pods` memory saturation tracking (`S3-Plus`) close the diagnostic gap against `4b`?

## Decision & Experimental Execution

All three robustness studies were executed on newly provisioned K3d clusters (`v1.35.5-k3s1`, all 9 Helm charts pinned, `enable_beyla=false`) with incremental persistence:

### 1. Open-Loop Trace-Sampling Curve (`Item 8`, $k=3$ clusters/policy, $2/5/10\,\text{req/s}$)
- **Result:** Across all $9$ PANOPTES clusters ($3$ policies $\times 3$ replications), the out-of-band `monitoring` stack remained bounded at `84–123 mCPU` and `1,510–2,068 MiB` (`18.4–25.2%` of the `8 GiB` Data Plane, $\le 30\%$), saving `58–125 MiB` mean RAM under sampling (`22.8%` `head_10pct` and `22.0%` `tail_latency_error` vs. `23.6%` at `100%` at `10 req/s`).
- **Falsification of Naive Sampling Assumption:** The bimodal application CPU contention (`~1,405–2,189 mCPU`, $p_{95} = 582\text{--}1{,}369\,\text{ms}$) still occurred in **`5/9` PANOPTES deployments** (`1/3` at `100%`, `2/3` at `head_10pct`, `2/3` at `tail_latency_error`) versus **`0/3` Vanilla S1 deployments** (`256.6–270.3 mCPU`, $p_{95} = 23.8\text{--}25.4\,\text{ms}$). Even cutting exported spans by `90%` at the SDK did not eliminate bimodal contention on 2-vCPU / 4-GiB K3d worker nodes, pointing to **co-location / cgroup CPU-quota contention** when heavy polyglot application runtimes share 2-vCPU nodes with the `monitoring` stack and reinforcing dedicated observability node pools (`dedicated_observability_pool: true`) in production.

### 2. Polling Cadence Sensitivity (`Item 13`, `{2, 4, 8} s`, `SEED=59`, 36 paired trials)
- **Result:** Across all three intervals on a complete balanced factorial block ($12$ faults $\times 3$ intervals $= 36$ pairs), `4b` consistently outperformed `S3-Top`:
  - **`2 s`:** `4b` `83.3%` (median `20.66 s`, eff. mean `63.93 s`, `1` timeout) vs. `S3-Top` `75.0%` (`21.16 s`, `87.11 s`, `3` timeouts).
  - **`4 s`:** `4b` `91.7%` (median `22.96 s`, eff. mean `45.05 s`, `0` timeouts) vs. `S3-Top` `75.0%` (`26.91 s`, `94.51 s`, `3` timeouts).
  - **`8 s`:** `4b` `83.3%` (median `30.23 s`, eff. mean `67.65 s`, `2` timeouts) vs. `S3-Top` `75.0%` (`33.44 s`, `92.05 s`, `3` timeouts).
- **Conclusion:** PANOPTES's accuracy and effective latency advantage (`-23.2 s` to `-49.5 s`) is invariant to polling cadence; `S3-Top` hits the exact same `3/3` silent gRPC timeouts at every polling interval, and `4 s` is empirically the sweet spot.

### 3. Strengthened Native Comparator `S3-Plus` vs. `4b` (`Item 4`, `SEED=59–60`, 64 paired trials)
- **Result ($60$ fault pairs + $4$ `no-fault` controls, interleaved balanced order):**
  - **Global ($n=60$):** `4b` `95.00%` (`57/60`, Wilson `[86.3, 98.3]`) vs. `S3-Plus` `75.00%` (`45/60`, `[62.8, 84.2]`), $b=13/c=1$, exact McNemar $p = 0.0018$; effective mean `31.12 s` vs. `89.07 s` (paired Wilcoxon $W = 413.0, \; p = 0.00061$).
  - **`network-delay` all ($n=20$):** `4b` `85.00%` (`17/20`) vs. `S3-Plus` `25.00%` (`5/20`), $p = 0.0018$.
  - **`network-delay` silent gRPC ($n=15$):** `4b` `86.67%` (`13/15`, `[62.1, 96.3]`) vs. `S3-Plus` `0.00%` (`0/15`, `[0.0, 20.4]`), $b=13/c=0$, McNemar $p = 0.00024$.
  - **`cpu-stress` ($19/19$), `pod-kill` ($21/21$), and `no-fault` ($4/4$ specificity):** `100.0%` parity in both arms.
- **Conclusion:** `KUBECTL_GET_EVENTS` and `KUBECTL_TOP_MEM` fired `0` times on silent gRPC network delays (which emit neither Kubernetes Warning events nor memory spikes), demonstrating that the blind spot of native CLI inspection is structural rather than an artifact of omitting events or memory metrics.

## Consequences

- Closes the three remaining partial experimental items (Items 4, 8, and 13) prior to qualification.
- Refines practical guidance for small clusters: trace sampling alone does not prevent bimodal CPU/tail-latency contention on co-located 2-vCPU nodes; operators should combine sampling with **dedicated observability node pools** (taints/tolerations) to isolate application pods from observability workloads.
