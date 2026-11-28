# ADR-0007: Evolução do Motor de RCA do Cenário 4b e Calibração de Limiares

* **Status:** Aceito
* **Data:** 2026-11-27
* **Decisores:** Equipe de Pesquisa PANOPTES
* **Escopo:** Motores algorítmicos de diagnóstico (`run-scenario4-optimized-trials.py`) e especificação formal dos tratamentos experimentais (S3, S4a e S4b)

## Contexto e Declaração do Problema

Durante o desenvolvimento do motor de Análise de Causa Raiz (RCA) do Cenário 4b (`run-scenario4-optimized-trials.py`), a versão inicial apresentou limitações diagnósticas diante de três fenômenos observados nos *trials* preliminares de desenvolvimento (com `RANDOM_SEED = 42` e carga do *Astronomy Shop*):

1. **Dependência monomodal e *data leakage* potencial:** A primeira implementação consultava apenas o Grafana Tempo (com resquícios de fallback via `kubectl`), falhando em cenários de saturação de CPU sem geração de erro em trace ou log (`cpu-stress`) e em reinicializações abruptas de pods (`pod-kill`).
2. **Viés de spans em cascata e falsos atratores de latência:** Na versão inicial, o piso de `self_time` era `1200 ms` sem resolução de *peer* L4/L7 em spans de cliente e sem confirmação por múltiplos votos, tornando o motor suscetível a picos transitórios de *garbage collection* (GC) em serviços não-alvo (como `ad` e `recommendation`) ou à atribuição ao chamador em chamadas gRPC/HTTP bloqueadas.
3. **Picos transitórios de CPU no Prometheus:** Um limiar único e alto de saturação (`delta_mcpu >= 250.0` ou `current_cpu >= 450.0` em uma única leitura) gerava falsos negativos em serviços com menor consumo nominal ou falsos positivos em oscilações pontuais de *startup* de carga.

Além disso, como os limiares finais foram refinados durante a depuração sobre a bateria de *trials* com `RANDOM_SEED = 42`, torna-se metodologicamente necessário: (i) registrar todas as versões e alterações de limiares para evitar opacidade na construção do artefato de tratamento, e (ii) validar o motor congelado em uma semente inédita (ex.: `RANDOM_SEED = 43`) sem alterações de código.

## Evolução Histórica das Versões (`run-scenario4-optimized-trials.py`)

O histórico de controle de versão (Git) registra três iterações estruturais do motor do Cenário 4b:

| Versão | Commit / Data | Arquitetura e Sinais | Principais Limiares e Regras |
| :--- | :--- | :--- | :--- |
| **V1** | `d69dbc2` / `586b139` / `f7d08d2` (21/09/2026) | Protótipo monomodal focado em Grafana Tempo (`self-time`). | `minDuration = 1500 ms` na busca; `self_time >= 1200 ms`; disparo no 1º trace sem filtro estrito por *peer* L4/L7 nem votação múltipla. |
| **V2** | `fe2b167` (22/10/2026) | Redesenho multimodal puro via HTTP APIs (Tempo + Loki + Prometheus), removendo `kubectl` do loop diagnóstico (**ADR-0002**). | Introduz `resolve_client_span_peer` (L4/L7), `prime_baselines` (`800 ms`), filtro `strict_t0_ns`; `self_time >= 1200 ms` (1º trace); Prometheus CPU com limiar único (`delta >= 250 mCPU` ou `current >= 450 mCPU`). |
| **V3 (Final)** | `b197f56` (versão avaliada) | Pareamento fatorial (`RANDOM_SEED = 42`, **ADR-0001**), detecção de *pod reset* via PromQL e confirmação por votação/sustentação. | `prime_baselines` (`600 ms`); piso de `self_time` elevado para **`1500 ms`**; regra multi-voto (`tempo_self_time_votes >= 2` OU `self_time >= 1800 ms` OU `loki_hit_counts >= 1`); CPU reduzido para `delta >= 120 mCPU` ou `current >= 250 mCPU` com **`>= 2` hits sustentados** (`elapsed >= 6 s`); Loki autônomo com `>= 2` hits; *pod reset* PromQL (`restarts >= 0.5` ou `start_time >= t0 - 1 s`) com Loki `>= 1` ou `elapsed >= 8 s`. |

## Opções Consideradas

* **Opção 1:** Manter os limiares do motor 4b apenas implícitos no código-fonte Python do apêndice.
* **Opção 2:** Documentar formalmente a trajetória V1 $\rightarrow$ V2 $\rightarrow$ V3, os sinais, as regras de decisão, os limiares e as condições de parada em um **ADR-0007** e em tabela/especificação no Apêndice C, e congelar o código para validação cruzada com uma semente inédita (`RANDOM_SEED = 43`).

## Decisão

Escolhemos a **Opção 2**. O motor de RCA do Cenário 4b faz parte do tratamento experimental tanto quanto o ambiente de execução e, portanto, seus parâmetros e sua calibração devem ser auditáveis e separados da avaliação final com semente independente.

### Justificativa Metodológica

1. **Separação entre Ajuste e Avaliação (*Optimism Bias* e Avaliação *Out-of-Sample*):** Na teoria de avaliação estatística de modelos e heurísticas (Hastie, Tibshirani & Friedman, 2009, Cap. 7), avaliar um classificador sobre os mesmos dados utilizados para selecionar ou ajustar seus limiares introduz **viés de otimismo** (*optimism bias*), pois o erro aparente (*in-sample*) subestima sistematicamente o erro de generalização. Como os limiares da versão V3 do motor 4b (`self_time >= 1500 ms`, regra multi-voto `>= 2` ou `>= 1800 ms`, CPU `delta >= 120 mCPU` / `>= 250 mCPU`) foram calibrados iterativamente observando os *trials* da sequência `RANDOM_SEED = 42`, mantê-la como única base de avaliação configuraria vazamento de ajuste (*data leakage*, Kaufman et al., 2012) e ameaça à validade interna e de conclusão (Wohlin et al., 2012).
2. **Congelamento do Artefato (*Code Freeze*) em DSR e Validação *Hold-Out* (`SEED=43`):** Em consonância com o ciclo *build-and-evaluate* da Design Science Research (Hevner et al., 2004), após o refinamento formativo do artefato, a avaliação somativa exige o congelamento integral do código antes de submetê-lo a uma sequência estocástica inédita (*out-of-sample schedule validation* com `RANDOM_SEED = 43`). Essa permutação altera a ordem de intercalação das falhas e os estados transitórios de fila, cache e GC do cluster; a manutenção da acurácia (`83,33%` em `SEED=42` $\rightarrow$ `80,00%` em `SEED=43`, com `0` censurados) evidencia ausência de sobreajuste à sequência de calibração.
3. **Paridade e Transparência entre Tratamentos (S3, S4a, S4b):** A especificação explícita de sinais, regras de decisão, limiares e condições de parada dos três motores permite verificar eventuais assimetrias (como a ausência de consulta a métricas de CPU no baseline S3 inicial versus o uso de PromQL no S4b).

## Consequências

* **Positivas:** Rastreabilidade completa da evolução V1 $\rightarrow$ V2 $\rightarrow$ V3 do motor 4b; explicitação dos limiares (`1500 ms`, `1800 ms`, `120 mCPU`, `250 mCPU`, contadores de sustentação/votação); mitigação documentada do *optimism bias* via avaliação *out-of-sample* com `RANDOM_SEED = 43` (`24/30 = 80,00%`); base objetiva para os cenários de ablação (`4a'` e `4c`).
* **Negativas / Trade-offs:** A validação com `RANDOM_SEED = 43` isola o viés da sequência de falhas no mesmo testbed (*out-of-sample schedule validation*), mas não substitui a validade externa: os limiares calibrados continuam específicos ao *workload* *Astronomy Shop* (`otel-demo`) neste envelope de hardware, exigindo recalibração documentada para novas aplicações ou infraestruturas (como GKE).

## Referências

* Hastie, T., Tibshirani, R., & Friedman, J. (2009). *The Elements of Statistical Learning: Data Mining, Inference, and Prediction* (2nd ed.). Springer. (`hastie_2009`)
* Hevner, A. R., March, S. T., Park, J., & Ram, S. (2004). Design Science in Information Systems Research. *MIS Quarterly*, 28(1), 75–105. (`hevner_2004`)
* Kaufman, S., Rosset, S., Perlich, C., & Stitelman, O. (2012). Leakage in Data Mining: Formulation, Detection, and Avoidance. *ACM TKDD*, 6(4). (`kaufman_2012`)
* Wohlin, C., Runeson, P., Höst, M., Ohlsson, M. C., Regnell, B., & Wesslén, A. (2012). *Experimentation in Software Engineering*. Springer. (`wohlin_2012`)
