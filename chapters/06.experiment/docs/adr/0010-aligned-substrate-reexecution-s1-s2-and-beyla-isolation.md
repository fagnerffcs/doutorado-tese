# ADR-0010: Reexecução de S1 e S2 em Substrato Alinhado, Correção do `node-exporter` e Isolamento do Custo do Beyla

* **Status:** Aceito
* **Data:** 2026-12-14
* **Decisores:** Equipe de Pesquisa PANOPTES
* **Escopo:** Cenários 1 e 2 (overhead), scripts `run_k3d_scenario01.sh`, `deploy-panoptes.yml`, fixação de versões (`k3s-version.env`, todos os 9 charts Helm), benchmark *open-loop* (`run-openloop-overhead-campaign.sh`, `2/5/10 req/s` + `p50/p95/p99`) e interpretação do overhead com e sem Beyla ($H_{1,3}$).

## Contexto e Declaração do Problema

1. O `run_k3d_scenario01.sh` criava o cluster do S1 com `--memory 12gb --gpus all` e sem o *taint* do plano de controle, ao contrário do S2 e das réplicas k=5. Os scripts foram alinhados (mesma imagem K3s fixada em `k3s-version.env`, 2 vCPU e 4 GiB por nó, *taint* `node-role.kubernetes.io/master`), mas os CSVs históricos de S1 e S2 foram gerados antes do alinhamento.
2. O playbook `deploy-panoptes.yml` não fixava a versão do `kube-prometheus-stack`. Com o chart 94.2.0 (instalado em 14/12/2026), a flag `--collector.filesystem.mount-points-exclude`, passada via `extraArgs`, passou a duplicar a flag padrão do chart, e os 3 pods do `node-exporter` entraram em `CrashLoopBackOff`.
3. O S2 histórico foi coletado com `enable_beyla: true` (padrão do playbook), enquanto as réplicas k=5 atuais usam `enable_beyla=false` (isolamento do Beyla passivo). Os dois conjuntos medem configurações diferentes e não deviam ser comparados sem essa distinção.

## Decisão

* Reexecutar S1 e S2 em cluster limpo, com os scripts alinhados, preservando os CSVs históricos e gravando os novos em diretórios próprios.
* Remover o `extraArgs` do `node-exporter` e fixar `--version 94.2.0` do `kube-prometheus-stack` em `deploy-panoptes.yml`.
* Rodar o S2 em duas configurações no mesmo substrato: sem Beyla e com Beyla.
* Manter os demais charts Helm (Loki, Tempo, Promtail, cert-manager, Beyla e outros) sem versão fixada nesta etapa, registrando isso como limitação.

## Evidência (N = 30 amostras por conjunto, um único *deployment* cada)

| Conjunto | Dados | CPU PANOPTES (m) | Mem. PANOPTES (MiB) |
| :--- | :--- | :---: | :---: |
| S2 histórico (com Beyla) | `scenario2_overhead_panoptes.csv` | 189,5 | 3236 |
| S2 réplicas legadas (com Beyla, 5 réplicas) | `replications/legacy_nov28_with_beyla` | 180 a 270 | 2530 a 2851 |
| S2 alinhado, `node-exporter` quebrado | `s2_aligned_rerun` (**descartado**) | 99,6 | 1782 |
| S2 alinhado, sem Beyla | `s2_aligned_rerun2` | 112,5 | 1717 |
| S2 alinhado, com Beyla | `s2_aligned_beyla_on` | 176,4 | 2901 |
| S2 réplicas k=5 atuais (sem Beyla, 5 réplicas) | `replications/scenario2_rep*.csv` | 93 a 113 | 1559 a 1738 |

S1 (CPU e memória totais, médias): histórico 749,9 m e 2193 MiB; alinhado 764,4 m e 2444 MiB (`s1_aligned_rerun`, que também registra RPS ≈ 1,04).

### Evidência Complementar *Open-Loop* ($k = 3$ implantações independentes, sem Locust, `2/5/10 req/s`)

Para eliminar o acoplamento *closed-loop* do Locust (`load-generator` escalado para `0`) e medir o impacto percebido pelo usuário final na latência HTTP do `frontend-proxy` (`p50/p95/p99`), executou-se `run-openloop-overhead-campaign.sh -k 3 -r "2,5,10" -n 15` (`6` clusters K3d limpos, `24.492` requisições Poisson, `0,0%` de erro; dados em `chapters/06.experiment/data/wsl/openloop_overhead/`):

| Taxa alvo | CPU Total `S1 → S2` (mCPU, $\Delta$) | Stack `S2` CPU / RAM (% de 8 GiB) | `p50` `S1 → S2` (ms) | `p95` `S1 → S2` (ms, $\Delta$) | `p99` `S1 → S2` (ms, $\Delta$) |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **2 req/s** | `119,9 → 193,2` (`+61,1%`) | `84,2 m` / `1.840,4 MiB` (`22,5%`) | `11,04 → 11,11` | `26,53 → 26,49` (`-0,1%`) | `30,61 → 31,47` (`+2,8%`) |
| **5 req/s** | `182,8 → 253,7` (`+38,8%`) | `90,2 m` / `1.898,0 MiB` (`23,2%`) | `10,85 → 10,97` | `28,75 → 29,38` (`+2,2%`) | `34,14 → 62,11` (`+81,9%`) |
| **10 req/s** | `264,3 → 733,7` (`+177,6%`) | `101,9 m` / `1.929,4 MiB` (`23,6%`) | `10,48 → 24,75` | `24,82 → 240,80` (`+870,2%`) | `30,89 → 298,32` (`+865,8%`) |

* **Corroboração independente da bimodalidade *in-band*:** Enquanto `S1` permanece estável nas `3/3` réplicas (`p95 = 23,8–25,4 ms`, `p99 = 29,7–32,9 ms` a `10 req/s`), `S2` apresenta `2/3` réplicas quiescentes (`rep 1` e `rep 3`: `app_cpu = 232,1–257,7 mCPU`, `p95 = 25,5–25,7 ms`, `p99 = 31,1–34,3 ms`) e `1/3` réplica com contenção *in-band* (`rep 2`: `app_cpu = 1.405,5 mCPU`, `p95 = 671,3 ms`, `p99 = 829,5 ms`), mesmo com a pilha fora de banda `monitoring` estável em `108,3 mCPU` e `1.786,9 MiB` (`21,8%` de `8 GiB`). Isso confirma sem *coordinated omission* que o gargalo decorre da exportação OTLP 100% sem amostragem nos pods da aplicação.

## Consequências

1. **Custo do Beyla.** No mesmo substrato, ligar o Beyla eleva a memória do PANOPTES de 1717 para 2901 MiB (cerca de +1,2 GiB) e a CPU de 113 para 176 m (cerca de +64 m). O S2 alinhado sem Beyla coincide com a faixa das réplicas k=5 (sem Beyla), e o S2 alinhado com Beyla fica próximo do S2 histórico e das réplicas legadas (com Beyla). Isso sustenta que a diferença entre o S2 histórico e as réplicas k=5 decorre do Beyla. Não houve medição por pod, então a atribuição se apoia na configuração e na coincidência dos valores.
2. **S1.** A CPU do S1 alinhado difere cerca de 2% do histórico (dentro do ruído). A memória é cerca de 250 MiB maior, com desvio pequeno nos dois conjuntos. A causa não foi investigada.
3. **Texto da tese.** Qualquer comparação de overhead deve declarar se o PANOPTES inclui o Beyla. O S2 histórico e o S2 alinhado com Beyla representam o PANOPTES completo. O S2 sem Beyla e as réplicas k=5 representam o PANOPTES sem o Beyla passivo.
4. **Limitações.**
   * Cada conjunto vem de um único *deployment*, com amostras temporalmente dependentes. As comparações acima são descritivas. A base inferencial permanece nas réplicas k=5.
   * A CPU da carga de trabalho variou muito entre execuções do S2 (1994, 686 no conjunto descartado, 2131 e 1183 m), sem causa identificada. O RPS do Locust também variou (0,8 a 1,1). Esse indicador não deve sustentar conclusões de overhead.
   * Os demais charts Helm continuam sem versão fixada. O filtro de pontos de montagem do `node-exporter` passou a ser o padrão do chart, que é semelhante ao anterior mas não idêntico (o anterior também excluía `mnt` e `run/containerd`).
5. **Ressalva sobre o S2 descartado.** `s2_aligned_rerun` foi coletado com o `node-exporter` em `CrashLoopBackOff` e não deve ser citado.

## Alternativas Consideradas

* **Manter apenas os CSVs históricos e registrar a divergência como limitação:** descartada, porque deixaria sem teste a hipótese de que a diferença vem do Beyla.
* **Fixar todos os charts agora:** adiada para não alterar mais fatores além dos necessários para corrigir o `node-exporter`.

## Referências

* ADR-0003 (janela de amostragem), ADR-0005 (poda de subsistemas), ADR-0006 (substrato K3d/WSL2), ADR-0008 (substrato limpo).
