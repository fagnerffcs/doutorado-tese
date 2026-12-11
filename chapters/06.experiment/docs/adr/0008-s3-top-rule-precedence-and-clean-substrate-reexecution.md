# ADR-0008: Precedência de Regras no Baseline Justo (`S3-Top`: `kubectl top` antes de `kubectl logs`) e Isolamento de Cluster Limpo

* **Status:** Aceito
* **Data:** 2026-12-11
* **Decisores:** Equipe de Pesquisa PANOPTES (pós-revisão metodológica do Orientador)
* **Escopo:** Motor nativo revisado do Cenário 3-Top (`run-scenario3-kubectl-top-trials.py`), definição do comparador primário ($H_{1,1}$ e $H_{1,2}$) e preservação histórica dos datasets pré-intervenção (`*_logfirst.csv`)

## Contexto e Declaração do Problema

Na primeira implementação do baseline nativo justo (**Cenário 3-Top**, executada em 27/11/2026 para incorporar `kubectl get pods` e `kubectl top pods` ao Cenário 3), o loop de polling a cada `4 s` avaliava os sinais na ordem:

1. `kubectl get pods` (status/restarts de pods);
2. `kubectl logs --since-time=T0` (varredura sequencial com 10 expressões regulares estáticas disparando no **1º match**);
3. `kubectl top pods` (saturação sustentada de CPU via `metrics-server` por `>= 2` leituras consecutivas após `elapsed >= 6 s`).

Além disso, aquela bateria inicial reutilizou uma instância de cluster de longa duração com ruído residual de mensagens HTTP/gRPC nos logs de fundo (`shipping` e `cart`). Como o `metrics-server` atualiza suas janelas a cada `~15 s` (**ADR-0003**) e a regra de CPU exige duas confirmações consecutivas (`~18–35 s`), a avaliação prévia de `kubectl logs` com disparo em um único match permitiu que mensagens espúrias de log abortassem prematuramente *trials* de `cpu-stress` (`3/11` falhas na `SEED=42` e `4/10` na `SEED=43`) antes que a confirmação de CPU via `kubectl top` pudesse completar.

Na revisão pré-qualificação, o orientador apontou duas consequências metodológicas diretas:
1. A precedência `logs → top` subestimava artificialmente a capacidade real das ferramentas nativas do Kubernetes em `cpu-stress`;
2. Uma vez corrigida a precedência para `top → logs`, o **`S3-Top` deve assumir o papel de comparador primário** das hipóteses $H_{1,1}$ e $H_{1,2}$ nos Capítulos 1, 5, 7 e 8 (mantendo o `S3 Log-Only` apenas como referência histórica de privação de métricas).

## Opções Consideradas

* **Opção 1:** Manter os dados de 27/11/2026 (`logs → top`), registrando a sensibilidade à ordem das regras apenas como limitação textual e postergando a reexecução para a Fase 2 pós-qualificação.
* **Opção 2:** Preservar os datasets originais (`scenario3_kubectl_top_trials_logfirst.csv` e `scenario3_kubectl_top_trials_seed43_logfirst.csv`) para auditoria comparativa, inverter imediatamente a ordem de avaliação em `run-scenario3-kubectl-top-trials.py` (`kubectl get pods → kubectl top pods → kubectl logs`), reexecutar `SEED=42` e `SEED=43` em cluster K3d Vanilla recém-provisionado (com poda **ADR-0005** e sem namespace `monitoring`) e promover o novo `S3-Top` a comparador primário da tese.

## Decisão

Escolhemos a **Opção 2**. Como a reexecução do `S3-Top` em K3d local é rápida (~55 minutos por semente) e altera substantivamente o contraste inferencial de $H_{1,1}$ e $H_{1,2}$, corrigi-la antes da qualificação elimina qualquer viés residual contra o baseline nativo e explicita experimentalmente o papel das **regras de decisão dos motores** como fator acoplado ao substrato de telemetria.

## Impacto Empírico Antes vs. Pós-Intervenção (`SEED=42` e `SEED=43`)

A Tabela abaixo confronta os resultados preservados (`logs → top`, 27/11/2026) com a nova execução (`top → logs` em cluster Vanilla limpo, 11/12/2026):

| Métrica / Estrato | `SEED=42` Antes (`logs → top`) | `SEED=42` Depois (`top → logs`) | `SEED=43` Antes (`logs → top`) | `SEED=43` Depois (`top → logs`) |
| :--- | :---: | :---: | :---: | :---: |
| **Acurácia Global ($Acc$)** | `20/30` (`66,67%`) | **`23/30` (`76,67%`)** | `18/30` (`60,00%`) | **`22/30` (`73,33%`)** |
| **IC de Wilson 95% (Global)** | `[48,8%; 80,8%]` | **`[59,1%; 88,2%]`** | `[42,3%; 75,4%]` | **`[55,6%; 85,8%]`** |
| **`cpu-stress`** | `8/11` (`72,7%`) | **`11/11` (`100,0%`)** | `6/10` (`60,0%`) | **`10/10` (`100,0%`)** |
| **`pod-kill`** | `9/9` (`100,0%`) | **`9/9` (`100,0%`)** | `10/10` (`100,0%`) | **`10/10` (`100,0%`)** |
| **`network-delay` (Total)** | `3/10` (`30,0%`) | **`3/10` (`30,0%`)** | `2/10` (`20,0%`) | **`2/10` (`20,0%`)** |
| **`network-delay` (gRPC silencioso)** | `2/7` (ruído espúrio `cart`) | **`0/7` (`0,0%`, 100% censurado)** | `0/8` (`0,0%`) | **`0/8` (`0,0%`, 100% censurado)** |
| **`network-delay` (`shipping` HTTP)** | `1/3` (`33,3%`) | **`3/3` (`100,0%`)** | `2/2` (`100,0%`) | **`2/2` (`100,0%`)** |
| **Falsos Positivos ($Acc=0$, não cens.)** | `9/30` (`30,0%`) | **`0/30` (`0,0%`)** | `7/30` (`23,3%`) | **`0/30` (`0,0%`)** |
| **Trials Censurados ($300\,\text{s}$)** | `1/30` (`3,3%`) | **`7/30` (`23,3%`)** | `5/30` (`16,7%`) | **`8/30` (`26,7%`)** |
| **Mediana KM / $\text{RMST}(300\,\text{s})$** | `35,54 s` / `116,51 s` | **`26,47 s` / `84,36 s`** | `23,70 s` / `127,40 s` | **`25,55 s` / `93,29 s`** |

## Consequências Científicas para a Tese

1. **Eliminação Total do Gap em `cpu-stress` e `pod-kill`:** Com `top → logs` em cluster limpo, o Kubernetes nativo (`S3-Top`) atinge **`100%` em `pod-kill` (`19/19`) e `100%` em `cpu-stress` (`21/21`)** nas duas sementes, com **zero falsos positivos** (`0/60`).
2. **Re-calibração Honesta de $H_{1,1}$ e $H_{1,2}$ sob o Comparador Primário (`S3-Top`):** Como `20/30` *trials* de cada bateria (`pod-kill` + `cpu-stress`) já são resolvidos em `100%` pelo `S3-Top`, a vantagem global do PANOPTES (`S4b`: `83,33%` e `80,00%`; `S4c`: `86,67%`) sobre o `S3-Top` (`76,67%` e `73,33%`) passa a ser de **`+6,7` a `+10,0` pontos percentuais** (McNemar bilateral exato $p = 0,727$ para `S4b vs. S3-Top` em ambas as sementes; redução de $\text{RMST}(300\,\text{s})$ de `84,36 → 63,20 s` com Log-Rank $p = 0,249$ e Wilcoxon pareado $p = 0,084$ na `SEED=42`, e de `93,29 → 75,67 s` com Log-Rank $p = 0,682$ na `SEED=43`). Assim, frente ao comparador primário `S3-Top` em $N=30$, o ganho global é direcional mas **sem significância estatística global a $\alpha = 0,05$** (ao passo que permanece altamente significativo, $p < 0,001$, frente ao baseline histórico apenas de logs).
3. **Isolamento Cirúrgico da Contribuição Real do PANOPTES (e do Fator "Regras do Motor"):** Nos *trials* de **`network-delay` gRPC silencioso** (`cart`, `currency`, `payment`), o `S3-Top` é **100% cego (`0/7` na `SEED=42` e `0/8` na `SEED=43`, todos censurados em `300 s`)**, enquanto o PANOPTES (`S4b`) isola **`5/7` (`71,4%`) e `5/8` (`62,5%`)** via decomposição exclusiva de `self-time` no Tempo (e opera 100% via APIs HTTP sem acesso privilegiado `kubectl`, **ADR-0002**). Em contrapartida, nos `5` *trials* HTTP de `shipping` (`3` na `SEED=42` + `2` na `SEED=43`), a regex de 1 hit do `S3-Top` captura todos os `5/5` estouros de deadline HTTP nos logs, enquanto a regra mais conservadora de confirmação múltipla do `S4b` deixa escapar esses casos — demonstrando empiricamente que **as regras de decisão dos motores atuam como fator experimental acoplado ao substrato de telemetria**.

## Referências

* Wohlin, C., Runeson, P., Höst, M., Ohlsson, M. C., Regnell, B., & Wesslén, A. (2012). *Experimentation in Software Engineering*. Springer. (`wohlin_2012`)
* Verdecchia, R., Lago, P., Malavolta, I., & Ozkaya, I. (2023). Threats to validity in software engineering research: A critical reflection. *Information and Software Technology*. (`verdecchia_2023`)
* Kopp, O., Armbruster, A., & Zimmermann, O. (2018). Markdown Architectural Decision Records: Format and Tool Support. *ZEUS*. (`kopp_2018`)
