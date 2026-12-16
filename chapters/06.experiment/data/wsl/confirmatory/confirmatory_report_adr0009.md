# Relatório Confirmatório Pré-Registrado — ADR-0009 (Seeds 44–58)

## 1. Auditoria de Integridade e Balanceamento
- **Seeds completas:** 44–58 (15 clusters K3d limpos independentes)
- **Total de pares verificados:** 480 (450 com falha + 30 controles negativos `no-fault`)
- **Balanceamento de ordem dos braços:** `4b` primeiro em 240/480 (50.0%); `s3top` primeiro em 240/480 (50.0%)

## 2. Família Confirmatória (D3 — Correção de Holm, $\alpha_{\text{família}} = 0{,}05$)

| ID | Hipótese | Estatística / Efeito | p-valor bruto | p-valor Holm | Decisão ($\alpha=0{,}05$) |
| :---: | :--- | :--- | :---: | :---: | :---: |
| **P1** | $H_{1,2}$: Acc `4b` ≠ `S3-Top` em `network-delay` ($n=147$) | `4b` 90.48% (133/147) vs. `S3-Top` 23.81% (35/147); $b=98, c=0$; $\Delta = +66.67$ pp [IC 95%: +59.18, +74.15] | 6.31089e-30 | **1.26218e-29** | **REJEITA H0** |
| **P2** | $H_{1,1}$: MTTDiag `4b` ≠ `S3-Top` ($n=450$) | Wilcoxon pareado $W=22799.0$; RMST(300s): `4b` **24.45 s** vs. `S3-Top` **86.94 s** ($\Delta = -62.48$ s [IC 95% boot: -73.30, -52.03]); KM mediana: 16.79 s vs. 26.17 s | 3.55114e-22 | **3.55114e-22** | **REJEITA H0** |

- **Veredito Pré-Definido (D5):** SUPERIORIDADE CONFIRMADA de PANOPTES (4b) em network-delay (P1 rejeitada sob Holm, b > c e IC 95% > 0).
- **Sensibilidade P2 (Wilcoxon sobre tempo efetivo penalizando FP=300 s):** $W=22386.0$, $p=6.06872e-21$

## 3. Desfechos Estratificados e Exploratórios (D4)

| Estrato | $n$ | `4b` Acc [IC Wilson 95%] | `S3-Top` Acc [IC Wilson 95%] | $b$ / $c$ | $\Delta$ pp [IC 95%] | McNemar $p$ | $\hat{{A}}_{{12}}$ (tempo efetivo) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| network-delay (P1 Confirmatório) | 147 | 90.48% (133/147) [84.7, 94.2] | 23.81% (35/147) [17.6, 31.3] | 98 / 0 | +66.67 [+59.18, +74.15] | 6.311e-30 | 0.799 |
| network-delay gRPC silencioso (exploratório) | 111 | 87.39% (97/111) [79.9, 92.3] | 0.00% (0/111) [0.0, 3.4] | 97 / 0 | +87.39 [+81.08, +92.79] | 1.262e-29 | 0.937 |
| network-delay HTTP shipping (exploratório) | 36 | 100.00% (36/36) [90.4, 100.0] | 97.22% (35/36) [85.8, 99.5] | 1 / 0 | +2.78 [+0.00, +8.33] | 1 | 0.529 |
| cpu-stress (exploratório) | 149 | 95.97% (143/149) [91.5, 98.1] | 97.32% (145/149) [93.3, 99.0] | 0 / 2 | -1.34 [-3.36, +0.00] | 0.5 | 0.759 |
| pod-kill (exploratório) | 154 | 99.35% (153/154) [96.4, 99.9] | 100.00% (154/154) [97.6, 100.0] | 0 / 1 | -0.65 [-1.95, +0.00] | 1 | 0.500 |
| Global com falha — 450 pares (exploratório) | 450 | 95.33% (429/450) [93.0, 96.9] | 74.22% (334/450) [70.0, 78.0] | 98 / 3 | +21.11 [+17.11, +24.89] | 1.355e-25 | 0.605 |

## 4. Controles Negativos (`no-fault`, 300 s — Taxa de Falso Alarme / FPR)
- **Amostra:** $n = 30$ janelas *fault-free* pareadas (2 por seed).
- **PANOPTES (`4b`):** FPR = **23.33%** (7/30) [IC Wilson 95%: 11.8%, 40.9%] | Especificidade = **76.67%** | Modalidades de FP: `{'PROMETHEUS_METRIC_SATURATION': 2, 'TEMPO_TRACE_ERROR': 2, 'TEMPO_SELF_TIME': 2, 'LOKI_TO_TEMPO_CORRELATION': 1}`
- **Native CLI (`S3-Top`):** FPR = **16.67%** (5/30) [IC Wilson 95%: 7.3%, 33.6%] | Especificidade = **83.33%** | Modalidades de FP: `{'KUBECTL_LOGS': 5}`
- **Contraste pareado em `no-fault`:** McNemar exato $p = 0.6875$ (`4b` FP só=4, `S3-Top` FP só=2).

## 5. Sanidade Experimental (Carry-Over / Ordem dos Braços, Erros e Modalidades)
- **Efeito de ordem em `4b`:** Posição 1 = 94.25% (213/226) vs. Posição 2 = 96.43% (216/224)
- **Efeito de ordem em `S3-Top`:** Posição 1 = 74.11% (166/224) vs. Posição 2 = 74.34% (168/226)
- **Erros nos 450 trials com falha (`4b`):** 12 falsos positivos (2.67%) + 9 timeouts (2.00%)
- **Erros nos 450 trials com falha (`S3-Top`):** 12 falsos positivos (2.67%) + 104 timeouts (23.11%)
- **Modalidades de acerto (`4b`):** `{'PROMETHEUS_METRIC_SATURATION': 183, 'LOKI_LOG_SIGNATURE': 102, 'TEMPO_SELF_TIME': 96, 'LOKI_TO_TEMPO_CORRELATION': 44, 'TEMPO_TRACE_ERROR': 4}`
- **Modalidades de acerto (`S3-Top`):** `{'KUBECTL_TOP_PODS': 141, 'KUBECTL_GET_PODS_NEW_POD': 154, 'KUBECTL_LOGS': 39}`
