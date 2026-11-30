# Report das correções dos problemas apontados no arquivo 2026-06-17 - Quali PhD Fagner.pdf

### Capítulo 1: Introduction
• 1.1 [ALTO] Seção 1.5 (Statement) duplicada da 1.4 (Out of Scope)
    • Status: Tratado | Onde: Seção 1.5 | Decisão: Reescrita com a Thesis Statement e as contribuições centrais do PANOPTES.
• 1.2 [ALTO] Seção 1.6 (Outline) desatualizada / citava capítulos inexistentes
    • Status: Tratado | Onde: Seção 1.6 | Decisão: Atualizada para refletir os 8 capítulos reais (Capítulos 1–8).
• 1.3 [MÉDIO] Âncora em Kalman sem mediação explícita para Kubernetes
    • Status: Tratado | Onde: Seção 1.1 | Decisão: Explicitado o mapeamento como metáfora arquitetural (architectural metaphor): cluster Kubernetes = plant, saúde/latência/saturação = internal states, e sinais de telemetria = external outputs.
• 1.4 [MÉDIO] Rapid Review no Abstract mas ausente na Introdução
    • Status: Tratado | Onde: Seção 1.6 e Capítulo 3 | Decisão: A Rapid Review agora é apresentada no Outline e detalhada em capítulo próprio.
• 1.5 [BAIXO] Numeração inconsistente 3.2.0.1 (e 4.2.0.1)
    • Status: Tratado | Onde: Seção 4.2 (subseções de arquitetura Kubernetes e camadas de observabilidade) | Decisão: O subnível de Kubernetes Architecture foi promovido para subseção (tornando-se a Seção 4.2.1 na compilação atualizada), e o subnível de Instrumentation and Signal Generation Layer foi convertido para formatação tipográfica (negrito/itálico), eliminando o salto numérico.

──────
### Capítulo 2: Observability (→ atuais Capítulos 2 e 3)

• 2.1 [ALTO] Related Work e fundamentação teórica misturados
    • Status: Tratado | Onde: Capítulos 2 e 3 | Decisão: Separados em dois capítulos distintos (Fundamentação e Retrospectiva no Capítulo 2; Estado da Arte, Rapid Review e OMM no Capítulo 3).
• 2.2 [ALTO] Related Work insuficiente (só 3 trabalhos, sem Rapid Review)
    • Status: Tratado | Onde: Capítulo 3 (Seções 3.1–3.3) | Decisão: Protocolo PRISMA completo sintetizando N = 10 estudos primários (de 312 registros) e formalização do Observability Maturity Model (OMM, 5 níveis).
• 2.3 [MÉDIO] Tabela 0 com numeração incorreta
    • Status: Tratado | Onde: Capítulo 2 / Lista de Tabelas | Decisão: Corrigido com a reorganização das tabelas (numeração iniciando em Tabela 1).
• 2.4 [MÉDIO] Distinção monitoring vs. observability didática demais
    • Status: Tratado | Onde: Seção 2.2 e Capítulo 3 (Seção 3.3) | Decisão: A distinção passou a sustentar o argumento de lacuna analítica e a formalização dos níveis de maturidade (OMM Nível 4 vs. Níveis 2–3).
• 2.5 [MÉDIO] Níveis de instrumentação no Cap. 2 em vez do capítulo técnico
    • Status: Tratado | Onde: Seção 4.2 (Instrumentation Levels) | Decisão: Movido para o capítulo técnico de Kubernetes (Capítulo 4).
• 2.6 [BAIXO] Figura 1 (Observability Timeline) com texto misto PT/EN
    • Status: Tratado | Onde: Capítulo 2 (Figura 1) | Decisão: A imagem estática anterior foi substituída por uma figura vetorial nativa (TikZ) 100% em inglês e alinhada aos seis períodos históricos da Tabela 1 (1959–2026).
• 2.7 [BAIXO] Ano de Kalman inconsistente (1959 vs. 1960)
    • Status: Tratado | Onde: Capítulos 1, 2 e 8 | Decisão: O texto literal no Capítulo 2 foi padronizado para 1959 via citação bibliográfica ao artigo seminal de Kalman (1959), eliminando a contradição literal com 1960 apontada no parecer (enquanto o Capítulo 3 referencia os anais completos do congresso IFAC de 1960).

──────
### Capítulo 3: Cloud Computing (→ atual Capítulo 4: Technical Foundations)

• 3.1 [ALTO] Tecnologias descritas sem mobilização para as RQs
    • Status: Tratado | Onde: Seção 4.2 (Alignment between Technical Choices and Secondary Research Questions) | Decisão: Criada uma subseção explícita conectando as escolhas técnicas às questões secundárias de pesquisa (SRQs).
• 3.2 [ALTO] Jaeger na motivação/abstract e Tempo na implementação
    • Status: Tratado | Onde: Seção 4.2 (The Pillars of Observability in Kubernetes) | Decisão: Justificada a escolha do Grafana Tempo sobre o Jaeger (armazenamento em blocos no Object Storage sem banco de índices pesado como Cassandra/Elasticsearch, reduzindo RAM e write-amplification).
• 3.3 [MÉDIO] Seção 3.1.2.1 e Figura 4 citando Microsoft (2026) como fonte primária
    • Status: Tratado | Onde: Seção 4.1.3 e Figura 8 (antiga Figura 4) | Decisão: Substituído pela definição padrão da CNCF (2026), Twelve-Factor App e literatura acadêmica.
• 3.4 [MÉDIO] eBPF solto entre capítulos
    • Status: Tratado | Onde: Seção 4.1.4 e Seção 8.3 | Decisão: Explicitado que eBPF/Cilium foi deixado fora do testbed K3d para evitar interferência do CNI na injeção de atrasos de rede via tc-netem (Chaos Mesh), ficando posicionado como Trabalho Futuro (Pilar 1 do roadmap pós-qualificação).
• 3.5 [MÉDIO] Metáfora "Pets vs. Cattle" sem conexão com o argumento
    • Status: Parcial / Mantida com justificativa | Onde: Seção 4.3 | Por quê: A metáfora permaneceu no parágrafo introdutório de IaC, mas foi complementada pela Seção 4.3.1, que argumenta diretamente sobre infraestrutura imutável e reprodutibilidade científica.
• 3.6 [BAIXO] Título genérico "Cloud Computing"
    • Status: Tratado | Onde: Título do Capítulo 4 | Decisão: Renomeado exatamente conforme sugerido: Technical Foundations of the PANOPTES Architecture.

──────
### Capítulo 4: Methodology (→ atual Capítulo 5)

• 4.1 [ALTO] Hipótese de overhead (H2 → atual H3) invertida
    • Status: Mantida com justificativa (Bounded Overhead; refinada na Rodada 2 — ver item 7.1/7.2) | Onde: Seção 5.3.2 (H_{1,3}) e Seção 7.2 | Por quê: Em vez de testar overhead != 0 (considerado trivial no texto), formalizou-se como limite operacional (θ_{CPU} = 15% do workload; θ_{RAM} ≤ 30% do Data Plane de 8 GiB), posteriormente expandido na Rodada 2 para as três perspectivas de overhead em k = 5 implantações independentes (veredito final: parcialmente suportada).
• 4.2 [ALTO] Design 2×2 sem especificação de testes estatísticos
    • Status: Tratado | Onde: Seções 5.3.4 e 5.3.5 | Decisão: Especificados Shapiro-Wilk, Mann-Whitney U, Wilcoxon pareado, Fisher's Exact, McNemar, One-Sample Wilcoxon, Â₁₂ e Cliff's δ (além de Kaplan-Meier / Log-Rank no Capítulo 7).
• 4.3 [ALTO] Threshold de 15% sem justificativa
    • Status: Tratado | Onde: Seção 5.3.2 | Decisão: Ancorado nas diretrizes de capacity planning do Google SRE Book e gestão de recursos do Kubernetes, separando CPU proporcional (≤ 15%) de RAM fixa (≤ 30%).
• 4.4 [MÉDIO] Diagnostic Accuracy binária avaliada por um único pesquisador (viés)
    • Status: Tratado | Onde: Seção 5.3.5 e ADR-0002 | Decisão: Operador humano substituído por agentes RCA determinísticos e automatizados, sem acesso a ground-truth hints nem kubectl no PANOPTES.
• 4.5 [MÉDIO] Ameaças à validade superficiais
    • Status: Tratado | Onde: Seção 5.4 | Decisão: Expandida para 4 subseções dedicadas: Conclusion, Internal, Construct e External Validity.
• 4.6 [MÉDIO] Rapid Review ausente na Metodologia
    • Status: Alocada no Capítulo 3 | Onde: Seção 3.1 | Por quê: O protocolo da Rapid Review (questões, strings de busca e fluxo PRISMA) foi consolidado no Capítulo 3, mantendo o Capítulo 5 focado no DSR/DSRM e no experimento controlado.
• 4.7 [BAIXO] Tabela DSRM mapeando Evaluation para o Cap. 4
    • Status: Tratado | Onde: Capítulo 5 (Tabela de mapeamento DSRM) | Decisão: Atualizada para mapear Evaluation aos Capítulos 5, 6 e 7 (Results and Discussion).
• 4.8 [BAIXO] Falta do número de repetições (N)
    • Status: Tratado | Onde: Seção 5.3.3 | Decisão: Explicitado N = 30 em todos os cenários (além da replicação independente S3-Stratified).

──────
### Capítulo 5: Experiment Implementation (→ atual Capítulo 6)

• 5.1 [ALTO] Arquitetura PANOPTES sem diagrama gráfico
    • Status: Tratado | Onde: Seção 6.1 (Figura 14) | Decisão: Incluído diagrama completo da arquitetura PANOPTES.
• 5.2 [ALTO] Sem resultados preliminares / evidência operacional
    • Status: Tratado (superado pelo experimento completo) | Onde: Capítulo 7 | Decisão: O experimento completo foi executado e os resultados estão consolidados no Capítulo 7.
• 5.3 [MÉDIO] Inconsistência VirtualBox 7.0 vs. 7.2.6
    • Status: Tratado | Onde: Seção 6.2.1 e ADR-0006 | Decisão: Documentada a evolução Vagrant/VirtualBox → Multipass → K3d em WSL2 (Windows 11 + K3s v1.34.5+k3s1).
• 5.4 [MÉDIO] Papel do Grafana pouco detalhado
    • Status: Tratado | Onde: Seção 6.4.3 | Decisão: Detalhados datasources e correlação; na avaliação automatizada (Capítulo 7), o agente RCA consulta diretamente as APIs HTTP de Prometheus, Loki e Tempo (ADR-0002).
• 5.5 [MÉDIO] Ausência do procedimento de execução e medição de MTTD
    • Status: Tratado | Onde: Seções 5.3.4 e 6.7 | Decisão: Definido MTTDiag = T_{diag} - T₀ e detalhado o protocolo passo a passo com ciclos de polling de 4 s e registro automático em CSV.
• 5.6 [BAIXO] Título "Experiment Implementation" sem resultados
    • Status: Tratado | Onde: Título do Capítulo 6 | Decisão: Renomeado para Experiment Environment and Architecture.
• 5.7 [BAIXO] Comentários mistos PT/EN nos apêndices
    • Status: Tratado | Onde: Apêndices A, B e C | Decisão: Comentários em português nos scripts foram removidos/padronizados em inglês.

──────
### Capítulo 6: Conclusion (→ atual Capítulo 8)

• 6.1 [ALTO] Capítulo de Conclusão vazio
    • Status: Tratado | Onde: Capítulo 8 (Seções 8.1 a 8.4) | Decisão: Preenchido com síntese de RQs/hipóteses (8.1), conhecimento DSR/ADRs consolidado (8.2), limitações e trabalho futuro com Cilium/eBPF (8.3) e cronograma até a defesa final (8.4).

---

# Report das correções dos problemas apontados no arquivo 2026-11-27 - Feedback Capítulos 6-7-8.pdf

> **Síntese Executiva (Rodada 2 — Consolidação Pré-Qualificação, 28/11/2026):** Todos os **23 apontamentos** (9 `[ALTO]`, 10 `[MÉDIO]`, 4 `[BAIXO]`) e as **3 perguntas centrais** do parecer de 27/11/2026 foram integralmente tratados por meio de novos experimentos de validação interna e revisão transversal de toda a tese (Capítulos 1 a 8, elementos pré-textuais, referências e apêndices), com os documentos finais devidamente recompilados e auditados.

### Capítulo 6: Experiment Environment and Architecture

• 6.1 [ALTO] O desenvolvimento do motor de RCA do Cenário 4b não está descrito (incl. Pergunta sobre versões, trials, limiares, ADR-0007 e validação em nova semente)
    • Status: Tratado (Documental + Experimental) | Onde: `ADR-0007` (`chapters/06.experiment/docs/adr/0007-rca-engine-evolution-and-threshold-calibration.md`), Seções 6.7 e 6.8, Tabela `tab:madr-summary`, Apêndice C (`tab:rca-engines-spec`), Capítulo 7 (Seção 7.4) e `references2.bib`.
    • Ação tomada: Formalizado o **ADR-0007** documentando a evolução completa em 3 iterações rastreadas no histórico Git (`V1 d69dbc2/f7d08d2` → `V2 fe2b167` → `V3 b197f56`), cada limiar calibrado ($T_{\text{self}} \ge 1500\,\text{ms}$ / 2 votos ou $1800\,\text{ms}$; CPU $\Delta \ge 120\,\text{mCPU}$ ou $\ge 250\,\text{mCPU}$ em $\ge 2$ *polls* consecutivos; resets PromQL e filtros Loki) e a fundamentação teórica sobre *optimism bias* e validação *out-of-sample* (`hastie_2009`, `kaufman_2012`, `hevner_2004`, `wohlin_2012`). O código congelado de S4b foi executado na semente inédita `RANDOM_SEED = 43` (junto a `S3` e `S3-Top`), mantendo **80,00% de acurácia (`24/30`, 0 censurados)** frente a 83,33% (`25/30`) na `SEED=42`, confirmando ausência de sobreajuste à semente de desenvolvimento.

• 6.2 [ALTO] A especificação do baseline Vanilla é inconsistente entre seções (`kubectl top pods` na 6.7 vs. apenas logs na 7.1.2/7.3.1 + especificação formal dos motores)
    • Status: Tratado (Documental + Experimental) | Onde: Seções 5.3.3–5.3.6, 6.7, 6.8, Apêndice C (`tab:rca-engines-spec` e `run-scenario3-kubectl-top-trials.py`) e Capítulo 7 (Seções 7.3 e 7.4).
    • Ação tomada: Alinhada a descrição distinguindo o baseline inicial **S3 Log-Only** (`kubectl logs --since-time`, sem `kubectl top`) do baseline revisado e justo **S3-Top** (`kubectl get pods` + `kubectl logs` + `kubectl top pods`), implementado e executado em ambas as sementes (`SEED=42`: `20/30 = 66,67%`; `SEED=43`: `18/30 = 60,00%`). Adicionada a Tabela `tab:rca-engines-spec` no Apêndice C especificando sinais consultados, regras de decisão, limiares e condições de parada de todos os **6 motores** (`S3`, `S3-Top`, `S4a`, `S4a'`, `S4c`, `S4b`).

• 6.3 [MÉDIO] A Tabela 13 descreve um substrato que não foi usado (`K3d on WSL2 / Multipass` e `Ubuntu 22.04 LTS`)
    • Status: Tratado | Onde: Seção 6.2 e Tabela `tab:vm-specs` (`chapters/06.experiment/tables/vm-specs.tex`).
    • Ação tomada: Removidos resíduos de Multipass e Ubuntu 22.04 LTS; a tabela agora documenta exclusivamente o substrato definitivo (`K3d v5.9.0`, `Docker 27.0.3`, kernel `Linux 6.18.58.1-microsoft-standard-WSL2`, imagens `rancher/k3s:v1.34.5-k3s1` na campanha inicial e `v1.35.5-k3s1` na Fase 2, cotas `2.0 vCPUs / 4096 MiB` por nó com a ressalva de que o kernel WSL2 não expõe *cgroup swap-limit accounting* para `--memory-swap`, e capacidade útil do Data Plane de `4000 mCPU / 8 GiB`).

• 6.4 [MÉDIO] O capítulo não diz em que nós os pods de observabilidade foram alocados
    • Status: Tratado | Onde: Seções 6.2 e 6.4 (`04.panoptes-instantiation.tex`), Tabela `tab:panoptes-components` e Tabela `tab:vm-specs`.
    • Ação tomada: Explicitada a alocação por nó sob a taint `NoSchedule` do control plane (`server-0`): `agent-0` (Loki, Tempo, OTel Operator, `kube-state-metrics`), `agent-1` (Prometheus, Grafana, Alertmanager, `panoptes-collector`), DaemonSets (`promtail` e `node-exporter`) nos 3 nós e `grafana/beyla` nos dois *workers*, fundamentando o denominador correto de **`8 GiB`** (`8.192 MiB`) no Capítulo 7.

• 6.5 [MÉDIO] A poda do workload (ADR-0005) também é uma limitação, e não só uma decisão de engenharia
    • Status: Tratado | Onde: Seção 6.5.1 (`05.target-workload.tex`), Seção 5.4 (`04.threats.tex`) e Seção 8.3 (`conclusion.tex`).
    • Ação tomada: Declarado explicitamente que o desligamento de 8 pods não transacionais comprova que, sob `4 GiB/nó`, o PANOPTES não convive com o *Astronomy Shop* completo sem poda, sendo registrado como restrição de envelope de hardware e limitação de validade externa.

• 6.6 [MÉDIO] As Seções 6.4.1 a 6.4.3 mantêm texto genérico do draft anterior (faltam versões de charts/componentes e regra de amostragem)
    • Status: Tratado | Onde: Seções 6.4.1–6.4.3 (`04.panoptes-instantiation.tex`) e Tabela `tab:panoptes-components`.
    • Ação tomada: Reescritas as subseções com base fiel em `deploy-panoptes.yml`, adicionando a Tabela `tab:panoptes-components` com todas as versões de Helm charts e componentes (`kube-prometheus-stack-92.10.1 / v0.94.1`, `loki-7.3.0 / 3.6.12`, `promtail-6.17.1 / 3.5.1`, `tempo-1.24.4 / 2.9.0`, `opentelemetry-operator-0.126.1 / 0.161.0`, `grafana/beyla`, `chaos-mesh-2.6.3`), declarando explicitamente o encaminhamento de **100% dos traces sem amostragem** (`processors: [batch]`, sem *head/tail-sampling*) e registrando a remoção de `livenessProbe`/`readinessProbe` nos pods de `monitoring` como limitação do testbed.

• 6.7 [BAIXO] Afirmações mais fortes que a evidência (`mathematically identical`, `sub-millisecond`, excesso de `strictly`/`deterministic`)
    • Status: Tratado | Onde: Capítulos 1, 2, 4, 6 e 8 (`motivation.tex`, `03_root_cause_analysis.tex`, `05.aligment-tech-rqs.tex`, `02.experiment-environment.tex`, `03.iac-strategy.tex`, `06.fault-injection.tex`, `conclusion.tex`).
    • Ação tomada: Removidas expressões sem suporte empírico ou excessivamente absolutas (`mathematically identical`, `mathematically a strict subset`, `sub-millisecond deterministic latency`, `120+ hours`, `widely adopted` sem citação, `mathematically isolating`).

──────
### Capítulo 7: Results and Discussion

• 7.1 [ALTO] O overhead reportado deixa de fora o maior custo medido (+191% CPU total, denominador de 12 GiB → 8 GiB, Mann-Whitney invertido para H₁,₃ e regra de amostragem)
    • Status: Tratado | Onde: Seções 5.3.2, 5.3.5, 5.3.6, 6.4.1, 7.2 (`02.overhead-evaluation.tex`, `observer-effect.tex`, Tabela `tab:scenarios_1_2_comparison`), Capítulo 8 e Resumo/Abstract.
    • Ação tomada: Reportadas explicitamente todas as **três perspectivas de overhead** (mais fração da RAM do Data Plane de `8 GiB`) tanto nas $k=5$ implantações quanto na rodada inicial:
        1. `Stack ÷ Baseline S1`: CPU `24,20% ± 2,67%` (`25,27%` inicial) | RAM `127,90% ± 6,42%` (`147,54%` inicial);
        2. `Total S2 − Total S1` (custo real do operador): CPU **`+1.058,86 ± 734,22 mCPU (+115,61%)`** (`+191,23%` inicial) | RAM **`+2.975,39 ± 216,53 MiB (+139,17%)`** (`+162,36%` inicial);
        3. `Stack ÷ Workload S2`: CPU `14,48% ± 5,99%` (`9,51%` inicial) | RAM `114,95% ± 2,86%` (`128,50%` inicial);
        4. `Stack ÷ Worker RAM (8 GiB)`: **`33,39% ± 1,57%`** (`39,50%` inicial).
      Removido o uso invertido do Mann-Whitney para $H_{1,3}$, reclassificado **$H_{1,3}$ como parcialmente suportada (*partially supported*)**, declarada a regra de **100% de encaminhamento de traces sem amostragem** e destacado o custo *in-band* de serialização OTLP nos pods da aplicação como achado operacional central.

• 7.2 [ALTO] As 30 amostras de overhead vêm de uma única implantação (autocorrelação temporal)
    • Status: Tratado (Experimental + Documental) | Onde: `run-overhead-replications.sh`, `analyze-overhead-replications.py`, `data/wsl/replications/scenario{1,2}_rep{1..5}.csv`, Seções 5.3.3–5.4, 6.7, 7.1–7.2, `tab:scenarios_1_2_comparison` e `ADR-0003`.
    • Ação tomada: Executadas **$k = 5$ implantações independentes** (criação do cluster K3d, deploy Ansible/Helm, poda ADR-0005, warm-up, 30 amostras a 16 s e destruição completa entre replicações para S1 e S2), substituindo inferências de uma única execução pela análise das médias por implantação (Wilcoxon pareado em $k=5$: $p = 0{,}062$ para CPU e RAM) e evidenciando a sensibilidade do tráfego Locust entre implantações (`SD = 745,45 mCPU`).

• 7.3 [ALTO] O contraste entre 4a e 4b não isola a correlação entre pilares (CP1)
    • Status: Tratado (Experimental + Documental) | Onde: `run-scenario4a-selftime-trials.py`, `run-scenario4c-uncorrelated-trials.py`, datasets `scenario4a_selftime_trials.csv` e `scenario4c_uncorrelated_trials.csv`, Seções 5.1.2, 7.4, 7.5 (`05.dsr-validation.tex`) e Capítulo 8.
    • Ação tomada: Executadas ambas as ablações sugeridas na `SEED=42`: **`4a'`** (Tempo isolado com `self-time` + atribuição L4/L7) subiu de `0,00%` (4a) para **`40,00%` (`12/30`, com `6/10` em `network-delay`)**, enquanto **`4c`** (três detectores independentes sem correlação entre pilares) atingiu **`86,67%` (`26/30`, McNemar $p = 1{,}000$ vs. 4b)**. Consequentemente, **`CP1` foi reformulado como complementaridade multimodal** (somada à decomposição por `self-time`), explicando que o benchmark atual testa falhas isoladas simples e posicionando a correlação causal (*causal linkage*) sob falhas compostas simultâneas como trabalho futuro.

• 7.4 [ALTO] A diferença global depende muito de `cpu-stress` (baseline injusto) + Pergunta sobre o que sobra da vantagem do PANOPTES frente a `S3-Top` e `4c`
    • Status: Tratado (Experimental + Documental) | Onde: `run-scenario3-kubectl-top-trials.py`, datasets `scenario3_kubectl_top_trials*.csv`, Seções 7.3–7.4 (`tab:s3_s4_comparison`, `tab:stratified_breakdown`) e Capítulo 8.
    • Ação tomada: Executado **`S3-Top`** (`kubectl top pods` + `kubectl get pods` + `kubectl logs`) nas duas sementes (`SEED=42`: `20/30 = 66,67%`; `SEED=43`: `18/30 = 60,00%`), reportados os contrastes estatísticos **com e sem `cpu-stress`** e respondida diretamente a pergunta do parecer: contra `S3-Top`, a vantagem em `pod-kill` zera (`100%` em ambos), a margem global encolhe para `+17` a `+20 pp` (McNemar $p = 0{,}063$ na `SEED=42`; $p = 0{,}109$ na `SEED=43`, poder limitado em $N=30$) e o ganho durável do PANOPTES concentra-se em **`network-delay` silencioso** (`50–70%` vs. `20–30%`) e na operação desacoplada por APIs HTTP sem acesso `kubectl`.

• 7.5 [MÉDIO] Escolhas estatísticas que precisam ser explicitadas (RMST, teste primário vs. sensibilidade, bilateralidade, ICs e tom dos p-valores)
    • Status: Tratado | Onde: `compute_all_stats.py`, Seções 5.3.4–5.3.5 e 7.4 (`tab:s3_s4_comparison`, `tab:stratified_breakdown`).
    • Ação tomada: Estabelecidos **Kaplan-Meier + RMST(300 s) + Log-Rank** como análise primária de $H_{1,1}$ (removendo o percentual `"94,24%"` dependente de $T_{\max}$), **Wilcoxon pareado bilateral** e **McNemar exato bilateral** como testes primários (com **Mann-Whitney $U$** e **Fisher** bilaterais declarados como análise de sensibilidade), adicionados **ICs de Wilson 95%** para proporções e **ICs bootstrap 95% (`10.000` reamostragens)** para $\hat{A}_{12}$, e padronizados os $p$-valores (`p < 0,001`) removendo superlativos inadequados.

• 7.6 [MÉDIO] Ausência de diferença não demonstra determinismo (`S3-Stratified` → `S3-Retest`)
    • Status: Tratado | Onde: Seção 7.3.1 (`03.censorship-analysis.tex`) e Tabela `tab:s3_s4_comparison`.
    • Ação tomada: Renomeado `S3-Stratified` para **`S3-Retest`**, removida a frase *"Proving the determinism of the Vanilla testbed"* e esclarecido que Fisher ($p = 1{,}000$) e Mann-Whitney ($p = 0{,}655$) apenas não detectam divergência entre execuções repetidas, sem estabelecer equivalência formal na ausência de teste TOST.

• 7.7 [MÉDIO] `network-delay` merece mais espaço (limite atual da abordagem e magnitude de 2000 ms)
    • Status: Tratado | Onde: Subseção 7.4.2 (`Current Operational Boundary: Network Degradation`), Seção 8.3 e Resumo.
    • Ação tomada: Criada subseção específica tratando o patamar de `5/10` (`50%`) em `network-delay` nas duas sementes como o limite operacional atual do PANOPTES, enfatizando que a perturbação sintética de `2000 ms` é muito superior a anomalias reais de cauda (`50–300 ms`), demandando refinamento com telemetria eBPF/mesh no pós-qualificação.

• 7.8 [MÉDIO] O capítulo tem resultados, mas pouca discussão (comparação com literatura e implicações para praticantes)
    • Status: Tratado | Onde: Subseção 7.4.4 (`Comparison with Literature and Implications for Practitioners`, Tabela `tab:practitioner-guidance`) e `references2.bib`.
    • Ação tomada: Expandida a Subseção 7.4.4 em três blocos explícitos: (1) diálogo nominal com todos os **10 estudos primários da Rapid Review** do Cap. 3 (`usman_2022`, `araujo_2024`, `zanatta_23`, `kosinska_2023`, `faseeha_2025`, `han_2024`, `gomes_2025`, `wei_2025`, `deng_2024`, `hartikainen_2024`), cruzando seus alertas com nossas medições reais de overhead, amostragem, complementaridade e eBPF; (2) confronto quantitativo contextualizado com acurácias Top-1 reportadas na literatura de RCA em microsserviços (`brandon_2020`, `ikram_2022`, `yu_2023` Nezha `89,8%`, `yao_2024` Chain-of-Event `79,3–85,3%`, `wang_2024` MRCA e o benchmark `pham_2025` RCAEval), destacando as diferenças metodológicas (offline/ML vs. online *zero-training*) e a assimetria comum em `network-delay`; e (3) matriz decisória prática (`tab:practitioner-guidance`) e três diretrizes operacionais para equipes de plataforma Kubernetes (DPROF).

• 7.9 [BAIXO] Repetição e densidade (enxugamento e limpeza da Tabela 17)
    • Status: Tratado | Onde: Seções 7.2–7.5, 8.1 e Tabela `tab:stratified_breakdown`.
    • Ação tomada: Reduzida a repetição numérica redundante entre Cap. 7 e Cap. 8, separada a coluna de pilar dominante (`Dominant Pillar in S4b`) na Tabela `tab:stratified_breakdown` e condensada a Seção 7.5 para foco objetivo na validação dos princípios DSR.

──────
### Capítulo 8: Conclusion and Future Work

• 8.1 [ALTO] As conclusões repetem afirmações que o Capítulo 7 não sustenta + Pergunta dos "2 minutos com o gerente de plataforma"
    • Status: Tratado | Onde: Abertura do Capítulo 8 (`conclusion.tex`), Seção 8.1 e Tabela `tab:rq_hypothesis_synthesis`.
    • Ação tomada: O primeiro parágrafo do Capítulo 8 foi reescrito como resposta executiva direta de 2 minutos para um gerente de plataforma (cobertura ampliada de `20–27%` / `60–67%` para `80–87%`, custo de `+115,6%` em CPU total sob 100% tracing e `~2,7 GiB / 33,4%` de RAM fixa, e limite de `50–70%` em `network-delay`), eliminando `"fully achieved"` e alinhando todos os vereditos (`H₁,₃` parcial, `CP1` como complementaridade multimodal).

• 8.2 [ALTO] A SRQ4 afirma ter validado o Observability Maturity Model (OMM) sem que isso tenha sido feito
    • Status: Tratado | Onde: Capítulos 1 (`statement.tex`), 3 (`03_observatility_maturity_model.tex`, `tbl-omm-becker-alignment.tex`), 4 (`05.aligment-tech-rqs.tex`), 8 (`conclusion.tex`, `tab:rq_hypothesis_synthesis`, `tab:schedule_dprof`) e Resumo/Abstract.
    • Ação tomada: Reclassificados os resultados experimentais como **evidência laboratorial inicial** diferenciando os Níveis 2, 3 e 4 do OMM, removida a alegação de resolução do *"Validation Gap"* de Wendler (2012) e alocada a validação formal com praticantes (grupo focal, *survey* e aplicação em 2–3 organizações) na Fase 3 do cronograma pós-qualificação.

• 8.3 [ALTO] O cronograma não tem datas e não inclui validade interna nem o plano de publicações do DPROF
    • Status: Tratado | Onde: Seção 8.4 e Tabela `tab:schedule_dprof` (`conclusion.tex`).
    • Ação tomada: Substituído por cronograma datado (Nov 2026 – Nov 2027) ordenando validade interna antes da externa: **Fase 0 (Concluída — Nov 2026)** com `ADR-0007`, `SEED=43`, `S3-Top`, `4a'`, `4c`, $k=5$ e finalização dos artigos de Rapid Review e Níveis de Instrumentação; **Fase 1 (Dez 2026 – Jan 2027)** com convite/confirmação da banca em dezembro/2026, **Exame de Qualificação em meados de janeiro/2027** e submissão ao *Journal of Cloud Computing* + 2 propostas recentes; **Fase 2 (Fev–Abr 2027)** em GKE (Terraform) & K3d com curva de *trace sampling* (`10%` *head* vs. *tail-sampling*), falhas compostas (`CP1`), eBPF ativo e submissão do Benchmark PANOPTES + 2 propostas restantes; **Fase 3 (Mai–Jul 2027)** de validação do OMM com praticantes e respectivo artigo; e **Fase 4 (Ago–Nov 2027)** até a Defesa Final em novembro/2027.

• 8.4 [MÉDIO] A seção de limitações é curta e afirma o contrário do que deveria
    • Status: Tratado | Onde: Seção 8.3 (`conclusion.tex`).
    • Ação tomada: Removida a abertura triunfalista e listadas explicitamente **11 limitações** (aplicação única, 2 sementes/$N=30$/falhas isoladas, único host WSL2 sem swap accounting e incremento K3s `v1.34.5→v1.35.5`, poda ADR-0005, remoção de probes em `monitoring`, motores escritos pelo autor + sensibilidade de precedência em `S3-Top`, falhas sintéticas de `2000 ms`, 100% tracing sem medição empírica de *sampling*, Beyla passivo, ruído de logs na Fase 2 e overhead OTLP omitido no protocolo inicial).

• 8.5 [MÉDIO] A Seção 8.2 mistura conhecimento de design do artefato com lições sobre o testbed
    • Status: Tratado | Onde: Seção 8.2 (`conclusion.tex`).
    • Ação tomada: Reestruturada em dois blocos distintos: **Design Principles for Kubernetes Observability Artifacts** (`self-time` + complementaridade; separação de custo OTLP *in-band* vs. RAM fixa) e **Methodological Lessons for Kubernetes Benchmarks** (paridade K3d/WSL2 com ressalva de swap; anti-pseudorreplicação em $k \ge 5$ implantações e sementes *out-of-sample*), removendo `"sub-millisecond"` e `"120+ hours"`.

• 8.6 [MÉDIO] Falta uma declaração de contribuição voltada à prática (DPROF)
    • Status: Tratado | Onde: Seção 8.2 (`Implications for SREs and Platform Teams`) e abertura do Cap. 8 (`conclusion.tex`).
    • Ação tomada: Adicionada síntese prática direta orientando times de plataforma/SRE sobre quando ferramentas nativas (`kubectl top` + logs) bastam (`60–67%`), quando o PANOPTES se justifica (latência silenciosa de RPC/rede), orçamento mínimo (`~3 GiB` RAM + *trace sampling*) e reprodutibilidade via Apêndices A–C.

• 8.7 [BAIXO] O enquadramento em Kalman voltou a ficar formal
    • Status: Tratado | Onde: Capítulos 2, 3, 5 e 8 (`02_analytical_shift.tex`, `03_observatility_maturity_model.tex`, `02.rc-instantiation.tex`, `conclusion.tex`).
    • Ação tomada: Uniformizado o enquadramento de Kalman como **metáfora arquitetural** em toda a tese, removendo referências formais a *"classical Control Theory duality"*.

• 8.8 [BAIXO] Repetição excessiva de números e p-valores nas respostas às SRQs
    • Status: Tratado | Onde: Seção 8.1 (`conclusion.tex`).
    • Ação tomada: Respostas às SRQ1–SRQ4 condensadas para resultado, direção do efeito e remissão às tabelas do Capítulo 7.

──────
### Blindagem Transversal Pós-Revisão (Auditoria Integrada Capítulos 1–8 e Reprodutibilidade)

• T.1 [ALTO] Sincronização do repositório de dados (`data/wsl/`) e reauditoria exata das figuras e tabelas
    • Status: Tratado | Onde: `chapters/06.experiment/data/wsl/`, `compute_all_stats.py`, `kaplan-meier.py`, `generate_all_plots.py`, Tabelas `tab:s3_s4_comparison` e `tab:stratified_breakdown`.
    • Ação tomada: Arquivados os CSVs legados de set/2026 em `legacy_sep2026/` e sincronizados os datasets oficiais de 25/10/2026 (incluindo `25/30` de `S4b` e audit JSONL) junto aos da Fase 2 (`27/11/2026`); recalculadas e harmonizadas todas as estatísticas (`RMST` de `S4b Seed 42 = 63,20 s`, `S3-Retest = 233,20 s`, $\hat{A}_{12} = 0{,}803$ `[0,684; 0,916]` vs. `S3` e `0,627` `[0,537; 0,733]` vs. `S3-Top`) e regenerados os gráficos incluindo as curvas brutas da `SEED=42`.

• T.2 [ALTO] Explicação explícita da mudança de censura no `S3 Log-Only` (`80,0%` → `3,3%`) e precedência de logs no `S3-Top`
    • Status: Tratado | Onde: Seções 5.4 (`04.threats.tex`), 7.1 (`01.data-collection.tex`), 7.3 (`03.censorship-analysis.tex`) e 8.3 (`conclusion.tex`).
    • Ação tomada: Documentada a proveniência das duas campanhas (`K3s v1.34.5` vs. `v1.35.5` e Beyla passivo), explicado o deslocamento de `S3 Log-Only` de *timeouts* para falsos positivos precoces por ruído de logs de fundo no cluster reutilizado e registrada a sensibilidade à ordem `kubectl logs` → `kubectl top pods` no `S3-Top`.

• T.3 [MÉDIO] Coerência da Rapid Review (`silva_2026` e rubrica de `QA`), remoção de resíduos de `p95`/swap e acabamento formal
    • Status: Tratado | Onde: Cap. 3 (`01_methodology.tex`), Cap. 5 (`01.dsr.tex`, `06.data-collection.tex`, `dsrm-mapping.tex`, `metrics.tex`), Cap. 6 (`06.fault-injection.tex`, `07.execution-procedure.tex`, `08.architectural-decisions-madr.tex`, `automated-orchestration.tex`, `testbed-comissioning.tex`), `others/acronimos.tex`, `others/resumo.tex` e Apêndice C.
    • Ação tomada: Alinhado o status de `silva_2026` como manuscrito submetido/preparado para submissão, documentado o instrumento `QA1–QA4` ($\text{QA} \ge 3{,}0 / 4{,}0$, $\kappa = 0{,}81$), removidas menções residuais a latência $p95$ no Prometheus no motor 4b, padronizada a ressalva de swap no WSL2, corrigida a sigla `MRCA` + adicionadas siglas faltantes (`CFS`, `CI`, `DPROF`, `FPR`, `GC`, `PVC`, `RMST`, `TOST`), e atualizados os PDFs `main.pdf`, `capitulos_1_a_5.pdf` e `capitulos_6_7_8.pdf`.
