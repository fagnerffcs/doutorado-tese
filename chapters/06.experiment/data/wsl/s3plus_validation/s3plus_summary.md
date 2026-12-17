# Validação do Comparador Reforçado S3-Plus vs. PANOPTES 4b (Item 4 / ADR-0011)

- **Seeds:** `59` e `60` (clusters K3d limpos, `v1.35.5-k3s1`, 9 Helm charts fixados, `enable_beyla=false`)
- **Total de pares:** `64` (`60` falhas + `4` controles negativos `no-fault`), ordem intercalada balanceada

| Estrato ($n$) | PANOPTES (4b) | S3-Plus (get+events+top CPU/RAM+logs) | Disc. ($b/c$) | McNemar $p$ | Tempo Efetivo Médio (4b vs. S3-Plus) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Global c/ Falha ($60$)** | **95,00%** (57/60, `[86,3; 98,3]`) | 75,00% (45/60, `[62,8; 84,2]`) | 13 / 1 | `0.0018` | **31,12 s** vs. 89,07 s (Wilcoxon $p=0.00061$) |
| **`network-delay` total ($20$)** | **85,00%** (17/20, `[64,0; 94,8]`) | 25,00% (5/20, `[11,2; 46,9]`) | 13 / 1 | `0.0018` | **64,43 s** vs. 230,08 s |
| **`network-delay` gRPC ($15$)** | **86,67%** (13/15, `[62,1; 96,3]`) | 0,00% (0/15, `[0,0; 20,4]`) | 13 / 0 | `0.00024` | **61,07 s** vs. 300,00 s |
| **`network-delay` HTTP ($5$)** | 80,00% (4/5, `[37,6; 96,4]`) | **100,00%** (5/5, `[56,6; 100,0]`) | 0 / 1 | `1.000` | 74,53 s vs. 20,31 s |
| **`cpu-stress` ($19$)** | **100,00%** (19/19) | **100,00%** (19/19) | 0 / 0 | `1.000` | 24,12 s vs. 35,42 s |
| **`pod-kill` ($21$)** | **100,00%** (21/21) | **100,00%** (21/21) | 0 / 0 | `1.000` | 5,71 s vs. 3,32 s |
| **`no-fault` Espec. ($4$)** | **100,00%** (4/4; FPR 0%) | **100,00%** (4/4; FPR 0%) | 0 / 0 | `1.000` | 300,00 s vs. 300,00 s |

- **Modalidades disparadas no `S3-Plus` (60 falhas):** `KUBECTL_GET_PODS_NEW_POD` (`21`), `KUBECTL_TOP_CPU` (`19`), `NONE_TIMEOUT` (`14`), `KUBECTL_LOGS` (`6`), `KUBECTL_GET_EVENTS` (`0`), `KUBECTL_TOP_MEM` (`0`).
- **Modalidades disparadas no `4b` (60 falhas):** `PROMETHEUS_METRIC_SATURATION` (`25`), `LOKI_LOG_SIGNATURE` (`17`), `TEMPO_SELF_TIME` (`13`), `LOKI_TO_TEMPO_CORRELATION` (`4`), `NONE_TIMEOUT` (`1`).
