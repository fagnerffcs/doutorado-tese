# ADR-0009: Pré-Registro da Campanha Confirmatória (S3-Top vs. 4b), Análise de Poder e Regras de Inferência

* **Status:** Aceito (congelado em 2026-12-14 antes da primeira coleta confirmatória; execução particionada em 5 lotes de 3 seeds: `44–46`, `47–49`, `50–52`, `53–55`, `56–58`, com salvamento persistente por seed)
* **Data:** 2026-12-14
* **Decisores:** Equipe de Pesquisa PANOPTES
* **Escopo:** Contraste primário de $H_{1,1}$ e $H_{1,2}$ entre `S3-Top` (comparador primário, **ADR-0008**) e `4b` (PANOPTES, **ADR-0007**), com seeds novas, tamanho amostral derivado de análise de poder, famílias de testes e critérios de decisão fixados *a priori*. Não altera os dados já coletados (SEED=42 e 43), que passam a ser classificados como **piloto/desenvolvimento**.

## Contexto e Declaração do Problema

Os Capítulos 6–8 reportam, para o contraste `4b` vs. `S3-Top`, diferenças direcionais sem significância global ($N=30$ por seed; McNemar $p=0{,}727$; Log-Rank $p=0{,}249$ e $0{,}682$). Três fragilidades metodológicas impedem tratar essas campanhas como confirmatórias:

1. **Sem análise de poder a priori.** Não há como distinguir "ausência de efeito" de "ausência de poder".
2. **Contaminação por desenvolvimento.** Os limiares do `4b` (V3) foram calibrados na SEED=42 (**ADR-0007**), e a regra de precedência do `S3-Top` foi alterada após observar resultados (**ADR-0008**). Ambas as seeds foram visíveis ao pesquisador antes do congelamento; logo, as estimativas de efeito do piloto são otimistas para `4b`.
3. **Hipóteses globais para um efeito localizado.** O ganho observado concentra-se em `network-delay` (gRPC silencioso), enquanto `cpu-stress` e `pod-kill` são resolvidos por ambos os braços. O teste global dilui o efeito.

## Dados-Piloto e Análise de Poder

Script: `chapters/06.experiment/code/python/power-analysis-adr0009.py` (saídas versionadas em `chapters/06.experiment/data/wsl/power_analysis/`). Pareamento por `trial_id` (mesma tupla alvo/falha em ambos os braços, verificada pelo script) sobre 60 pares (seeds 42 e 43). Teste: McNemar exato bicaudal; poder calculado de forma exata (binomial sobre os pares discordantes).

| Estrato | $n$ pares | Acc 4b | Acc S3-Top | $b$ (4b acerta, Top erra) | $c$ (Top acerta, 4b erra) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Global | 60 | 81,7% | 75,0% | 10 | 6 |
| `cpu-stress` | 21 | 95,2% | 100% | 0 | 1 |
| `pod-kill` | 19 | 100% | 100% | 0 | 0 |
| `network-delay` | 20 | 50,0% | 25,0% | 10 | 5 |

Resultados centrais do piloto (poder alvo 80%):

* **Global:** com o efeito observado ($p_b=0{,}167$; $p_c=0{,}100$) seriam necessários **~493 pares**; sob o cenário conservador (limites de Wilson 80%), o efeito global é indistinguível de zero ou negativo (`N` não determinável). **Conclusão:** o teste global de acurácia não é viável como confirmatório com orçamento realista.
* **`network-delay`:** efeito observado ($p_b=0{,}50$; $p_c=0{,}25$ por par) exige **~99 pares** a $\alpha=0{,}05$ e **118 pares** a $\alpha=0{,}025$ (correção de Holm, ver abaixo); com efeito encolhido ($p_b=0{,}40$; $p_c=0{,}20$) exige **148 pares** a $\alpha=0{,}025$. Como `network-delay` ocupa ~1/3 do desenho fatorial, isso equivale a ~350–450 trials totais.
* **`cpu-stress` e `pod-kill`:** efeito nulo ou teto (ambos os braços ~100%); não são testáveis nem informativos como hipóteses de superioridade.
* **MTTDiag (Wilcoxon pareado, reamostragem dos pares-piloto):** poder ~0,73 com 60 pares, ~0,84 com 90 e >0,96 com 120.
* *Assurance* (poder esperado sob a incerteza do piloto) é baixa (0,42 para `network-delay` com 120 trials; ~0,68 com 360), reforçando que o piloto é insuficiente para fixar o efeito.

> **Aviso de cautela:** o piloto sobrestima o efeito (viés de calibração na seed 42, item 2 acima). O dimensionamento abaixo usa o cenário *encolhido* e não o observado.

## Decisão

### D1. Classificação dos dados existentes
SEED=42 e SEED=43 (todos os cenários) são **dados de desenvolvimento/piloto**. Nenhum valor-$p$ calculado sobre eles é confirmatório; permanecem reportados como exploratórios.

### D2. Campanha confirmatória
* **Seeds:** novas, **44 a 58** (15 seeds), geradas antes da coleta e versionadas em `chapters/06.experiment/data/wsl/confirmatory/preregistered_schedules/` (com manifesto SHA-256 em `manifest_seeds_44_58.json`: **480 pares totais** = `147` `network-delay`, `149` `cpu-stress`, `154` `pod-kill` e `30` `no-fault`; ordem dos braços balanceada `240` `4b→s3top` / `240` `s3top→4b`), sob o código congelado em `COMMIT_HASH = 9d2f8586f562d6ab95265ed72104ed3373d4702e`.
* **Trials:** $N=30$ fatoriais (3×4 balanceado conforme o desenho original) + **2 controles negativos (`no-fault`, 300 s sem injeção Chaos Mesh)** intercalados de forma determinística por seed (`32` execuções/seed) ⇒ **450 pares com falha** (~150 de `network-delay`) + **30 pares de controle negativo (`no-fault`)** para estimar taxa de falso alarme (**FPR**) e especificidade de ambos os motores em estado estacionário. Em `no-fault`, silêncio por 300 s registra `NONE_TRUE_NEGATIVE` (`acc=1`, `censored=False`), enquanto qualquer disparo prematuro registra falso positivo (`acc=0`, `mttdiag_seconds` = tempo até o falso alarme).
* **Braços confirmatórios:** `S3-Top` (**ADR-0008**, congelado para preservar comparabilidade direta com o piloto; registra-se explicitamente que não há injeção de falha de memória/OOM neste desenho e que atrasos `tc-netem` em gRPC não geram eventos de Control Plane em `kubectl get events`) e `4b` (**ADR-0007**). `4c` é exploratório (reportado, sem teste de hipótese). O código e os limiares de ambos os braços são **congelados** (hash do commit) e nenhum ajuste é permitido durante a campanha.
* **Ambiente (100% fixado):** cluster K3d recriado limpo por seed (ADR-0005/0008), K3s fixado em `k3s-version.env` (`rancher/k3s:v1.35.5-k3s1`), verificada em todos os nós de todas as seeds pelo `run-confirmatory-campaign.sh`, **Core PANOPTES com `enable_beyla=false`** conforme **ADR-0010** (eliminando o custo órfão de `+1,18 GiB` do Beyla passivo, de forma idêntica nos dois braços), todos os 9 charts Helm fixados em `deploy-panoptes.yml` (`cert-manager: v1.21.3`, `kube-prometheus-stack: 94.2.0`, `loki: 7.7.0`, `promtail: 6.17.1`, `tempo: 1.24.4`, `opentelemetry-operator: 0.129.2`, `beyla: 1.16.21`, `opentelemetry-demo: 0.42.8`, `chaos-mesh: 2.6.3`), e **ordem dos braços randomizada por trial** (dois braços executados sobre o mesmo par alvo/falha em sequência, com cooldown e checagem de pods `Ready` entre eles).
* **Orquestração:** `chapters/06.experiment/code/python/run-confirmatory-interleaved.py --seed <S> --num-trials 30 --negative-controls 2` executa ambos os braços no **mesmo cluster**, por trial, em ordem randomizada e balanceada por bloco (RNG `arm-order-<seed>` e `neg-ctrl-<seed>` independentes da agenda fatorial; agenda gravada em `confirmatory_seed<S>_schedule.json` antes da coleta; retomável). Reutiliza sem modificação as funções dos motores congelados.
* **Ameaça à validade assumida:** como os braços compartilham o cluster, o `S3-Top` passa a rodar com a stack PANOPTES instalada (diferente do cluster Vanilla limpo do ADR-0008). `kubectl get/top/logs` não dependem da stack, mas disputam CPU/RAM com ela; o efeito é simétrico entre braços (a ordem randomizada neutraliza deriva) e deve ser reportado como limitação. Como verificação de sanidade, comparar a acurácia/MTTDiag do `S3-Top` confirmatório com o `S3-Top` Vanilla das seeds 42/43 (exploratório).
* **Regra de parada:** $N$ fixo, sem análises intermediárias nem parada antecipada. Trials abortados por erro de infraestrutura (CRD não admitida antes de $T_0$) são repetidos conforme ADR-0004; abortos por falha do braço contam como $Acc=0$.

### D3. Hipóteses e testes primários (família confirmatória)
Família $\mathcal{F}$ com **correção de Holm** ($\alpha_{\text{família}}=0{,}05$):

| Id | Hipótese (bicaudal) | Teste | Estrato / amostra |
| :--- | :--- | :--- | :--- |
| **P1** | $H_{1,2}$: acurácia de `4b` ≠ `S3-Top` em `network-delay` | McNemar exato pareado, com IC de Wilson e IC da diferença pareada | `network-delay`, ~150 pares |
| **P2** | $H_{1,1}$: MTTDiag de `4b` ≠ `S3-Top` | Wilcoxon pareado de postos sinalizados sobre MTTDiag (censura em 300 s tratada como valor 300) + RMST(300 s) com IC bootstrap em 10 000 reamostragens, estratificado por seed | Todos os pares (450) |

Decisão: P1 e P2 são rejeitadas conforme Holm. **Superioridade** de `4b` é declarada apenas se a hipótese nula for rejeitada *e* a direção favorecer `4b`.

### D4. Desfechos secundários e exploratórios (sem inferência confirmatória)
Acurácia global (McNemar, reportar $p$ sem alegação de significância), estratos `cpu-stress` e `pod-kill` (apenas descritivos, com IC de Wilson), **taxa de falso alarme em estado nominal (FPR / especificidade nos 30 controles negativos `no-fault`, com IC de Wilson 95% e McNemar pareado descritivo)**, `4c` vs. `4b`, Log-Rank por seed, $\hat{A}_{12}$ de Vargha–Delaney, e análise por modalidade de detecção. Todos recebem rótulo explícito *exploratório* nos Capítulos 7 e 8.

### D5. Critério de interpretação (pré-definido)
* **Superioridade em `network-delay`:** P1 rejeitada com $b>c$ e limite inferior do IC da diferença pareada > 0.
* **Sem evidência de diferença:** P1 não rejeitada com poder ≥ 0,80 para o efeito encolhido ($p_b=0{,}40$; $p_c=0{,}20$) ⇒ o capítulo deve reformular o ganho como *não confirmado*, e não como "capacidade específica".
* **Resultado inconclusivo:** P1 não rejeitada e poder efetivo < 0,80 (recalculado com as discordâncias observadas) ⇒ declarar explicitamente inconclusivo.
* Os resultados serão reportados integralmente, inclusive contra a hipótese.

### D6. Correção de redação a ser feita nos capítulos (condicional ao resultado)
* Cap. 06: nova seção "Pré-registro e desenho confirmatório" referenciando este ADR.
* Cap. 07: tabela separada "Confirmatório (seeds 44–58)" e "Exploratório (seeds 42–43)".
* Cap. 08: ajustar a linguagem de "capacidade comprovada" para o nível suportado por P1/P2.

## Opções Consideradas

* **Opção 1:** manter $N=30$ por seed com 2 seeds e relatar $p$ não significativo como limitação. Descartada: poder estimado de 27% (piloto) a ~3% (conservador) em `network-delay` com $N=30$.
* **Opção 2 (escolhida):** campanha confirmatória única com seeds novas, estrato primário pré-definido e $N$ derivado do cenário encolhido.
* **Opção 3:** teste global de acurácia como primário. Descartada: exigiria ~500 pares apenas no cenário otimista, sem solução no cenário conservador.
* **Opção 4:** enriquecimento (apenas `network-delay`, ~150 trials). Reservada como plano B se o orçamento de tempo não permitir 15 seeds; reduz o tempo total em ~2/3, mas perde o desfecho P2 global e a verificação dos estratos concordantes.

## Consequências

* **Positivas:** inferência confirmatória defensável; separação explícita piloto vs. confirmatório; mitigação de viés de calibração e de *forking paths*; resultado interpretável mesmo se nulo.
* **Negativas / custos:** ~15 seeds × 2 braços × ~55 min ⇒ ~28 h de máquina (mais recriação de cluster); o resultado pode derrubar a narrativa atual de ganho em `network-delay`.
* **Riscos:** deriva ambiental entre seeds (mitigado pelo cluster limpo e versão fixa); dependência de dados do piloto para o cálculo de poder (mitigada pelo cenário encolhido).

## Pendências antes do congelamento (checklist)

- [x] Fixar versões de K3s (`k3s-version.env`: `v1.35.5-k3s1`), todos os 9 charts Helm (`deploy-panoptes.yml`) e `enable_beyla=false` (**ADR-0010**).
- [x] Implementar controles negativos (`no-fault`, 2/seed = 30 pares) no orquestrador intercalado e no script de campanha (`run-confirmatory-interleaved.py` e `run-confirmatory-campaign.sh`).
- [x] Executar `power-analysis-adr0009.py` com os CSVs finais do piloto e versionar `chapters/06.experiment/data/wsl/power_analysis/power_report.md`.
- [x] Commitar o código congelado dos dois braços/IaC e registrar o `COMMIT_HASH` acima (`9d2f8586f562d6ab95265ed72104ed3373d4702e`).
- [x] Gerar e versionar as agendas pré-registradas das seeds 44–58 (incluindo posições de `no-fault` e permutação de ordem dos braços em `preregistered_schedules/manifest_seeds_44_58.json`).
- [ ] Obter revisão e aprovação do orientador sobre P1/P2, $\alpha$, efeito encolhido ($p_b=0{,}40$; $p_c=0{,}20$) e inclusão dos controles negativos `no-fault`.
- [x] Datar este ADR como `Aceito` **antes** da primeira execução confirmatória, preservando o histórico git (`2026-12-14`).
