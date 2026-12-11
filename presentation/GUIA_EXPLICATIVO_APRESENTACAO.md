# 🎓 Guia Explicativo da Apresentação de Qualificação de Doutorado
## Projeto PANOPTES: Arquitetura de Referência para Observabilidade em Kubernetes

> **Autor:** Fagner Fernandes Candido da Silva  
> **Orientador:** Prof. Dr. Vinícius Cardoso Garcia  
> **Coorientador:** Prof. Dr. Jackson Raniel Florêncio da Silva  
> **Instituição:** Centro de Informática (CIn) — Universidade Federal de Pernambuco (UFPE)  
> **Programa:** Pós-Graduação Profissional em Ciência da Computação (Doutorado Profissional — DPROF)  
> **Área de Concentração:** Engenharia de Software e Linguagens de Programação  
> **Previsão da Qualificação:** Meados de Janeiro de 2027  
> **Objetivo deste documento:** Explicar detalhadamente, slide por slide, todo o conteúdo atualizado da apresentação de qualificação em linguagem acessível e rigorosamente alinhada à versão consolidada da tese.

---

## 📑 Sumário

1. [O Trabalho em 2 Minutos (Visão Executiva DPROF)](#1-o-trabalho-em-2-minutos-visão-executiva-dprof)
2. [Pequeno Glossário Sem Complicações](#2-pequeno-glossário-sem-complicações)
3. [Explicação Detalhada Slide por Slide](#3-explicação-detalhada-slide-por-slide)
4. [Guia Completo dos Testes Estatísticos da Tese](#4-guia-completo-dos-testes-estatísticos-da-tese)
5. [As Principais Descobertas Científicas ("O Ouro da Tese")](#5-as-principais-descobertas-científicas-o-ouro-da-tese)
6. [Possíveis Perguntas da Banca e Como Responder](#6-possíveis-perguntas-da-banca-e-como-responder)

---

## 1. O Trabalho em 2 Minutos (Visão Executiva DPROF)

Se um **gerente de engenharia de plataforma** perguntar o que esta pesquisa entrega em dois minutos, a resposta empírica direta é:

* **O Problema:** Em clusters Kubernetes, ferramentas de terminal focadas só em logs (`S3 Log-Only`) acertam apenas **$20\text{--}27\%$** das causas-raiz sob falhas distribuídas. Quando complementadas com status de pods e métricas nativas na ordem de precedência adequada (`S3-Top`: `kubectl get pods` $\rightarrow$ `kubectl top pods` $\rightarrow$ `kubectl logs`, **ADR-0008**), sobem para **$73{,}3\text{--}76{,}7\%$** ($100\%$ em *crashes* e saturação de CPU, zero falsos positivos), mas continuam **100% cegas a atrasos silenciosos de rede gRPC** (**$0/15 = 0\%$**; acertando apenas os $5/5$ *timeouts* HTTP explícitos de `shipping`).
* **A Solução (PANOPTES):** Uma arquitetura de referência *open-source* e *vendor-agnostic* baseada em OpenTelemetry, Prometheus, Loki e Tempo (operando 100% via APIs HTTP sem acesso `kubectl`, **ADR-0002**) que atinge **$80{,}0\text{--}86{,}7\%$** de acurácia global (validada fora da amostra na `SEED=43`), isolando **$62{,}5\text{--}71{,}4\%$** ($5/8$ e $5/7$) dos atrasos silenciosos gRPC via **complementaridade multimodal** e decomposição de ***Self-Time*** exclusivo, com redução direcional do **RMST($300\,\text{s}$)** de **$84{,}4\,\text{s}$ para $63{,}2\,\text{s}$** (Seed 42) e de **$93{,}3\,\text{s}$ para $75{,}7\,\text{s}$** (Seed 43) frente ao `S3-Top` (e de $242{,}4 / 226{,}0\,\text{s}$, $p < 0{,}001$, frente à referência histórica de logs).
* **O Preço Operacional Honesto ($k=5$ implantações com RPS do Locust e `Beyla` isolado):** Em um cluster pequeno de 2 workers ($8\,\text{GiB}$ no Data Plane), a **pilha central *out-of-band* do PANOPTES** (Prometheus, Loki, Tempo, Collector, Promtail e Grafana, sem o DaemonSet `Beyla` passivo) cabe confortavelmente nos tetos operacionais de $H_{1,3}$ nas **$5/5$ implantações**: **$101{,}2\,\text{mCPU}$ ($10{,}46\%$ do workload $\le 15\%$)** e **$1\,641{,}2\,\text{MiB}$ de RAM fixa ($20{,}03\%$ do Data Plane $\le 30\%$)** — isolando em **$+1\,093{,}8\,\text{MiB}$** ($+13{,}35\%$) o custo que vinha do `grafana/beyla` passivo. Já com **100% de traces encaminhados sem amostragem**, a serialização OTLP *in-band* induz contenção bimodal nos pods da aplicação (**$+97{,}5\%$** bruto / **$+157{,}7\%$ por unidade de RPS do Locust**).
* **Regra Prática para Times:** Se os incidentes predominantes são *crashes*, saturação de CPU e *timeouts* HTTP explícitos (com acesso `kubectl` permitido), o `S3-Top` já cobre **$73{,}3\text{--}76{,}7\%$** sem pods extras. Adotar o PANOPTES central ($\sim 1{,}64\,\text{GiB}$ RAM, $20{,}0\%$ de $8\,\text{GiB}$; $+1{,}09\,\text{GiB}$ se ativar `Beyla`) se justifica quando **atrasos silenciosos de rede/gRPC** ou operação pura via APIs HTTP importam — desde que se ative **amostragem de traces** (*head/tail sampling*).

---

## 2. Pequeno Glossário Sem Complicações

* **Cloud-Native / Microsserviços:** Arquitetura em que um sistema grande é dividido em dezenas de serviços independentes que se comunicam via HTTP/gRPC.
* **Kubernetes (K8s):** O orquestrador que agenda, reinicia e escala contêineres (pods) automaticamente.
* **Telemetria ($\mathcal{O} = \{M, L, T, E\}$):**
  * **Métricas ($M$):** Séries numéricas no tempo (CPU, memória, reinícios).
  * **Logs ($L$):** Registros textuais de eventos e exceções.
  * **Traces ($T$):** O trajeto completo de uma requisição entre microsserviços, composto por *spans*.
  * **Eventos ($E$):** Mudanças estruturais do orquestrador (ex.: pod morto/reiniciado).
* **Chaos Engineering:** Injeção controlada de falhas (`cpu-stress`, `network-delay`, `pod-kill`) para testar a eficácia diagnóstica sob estresse real.
* **MTTDiag & RMST($300\,\text{s}$):** Tempo até o diagnóstico correto. Como muitos ensaios nos baselines atingem o teto de $300\,\text{s}$ (censura à direita), usamos análise de sobrevivência **Kaplan-Meier** e **RMST** (*Restricted Mean Survival Time* até $300\,\text{s}$) como métrica primária.
* **Self-Time ($T_{\text{self}}$) Seguro para Concorrência:** Tempo exclusivo gasto por um microsserviço após descontar a **união dos intervalos temporais** dos spans filhos sobrepostos ($T_{\text{self}}(s_i) = \max(0, D(s_i) - |\mathcal{U}_{\text{children}}(s_i)|)$), impedindo tempos negativos em chamadas paralelas/assíncronas.

---

## 3. Explicação Detalhada Slide por Slide

---

### Slide 01: Capa e Identificação
* **O que está na tela:** Título (*PANOPTES: An Open-Source Reference Architecture for Observability in Kubernetes Ecosystems*), candidato, orientadores, identidade visual CIn-UFPE e data (**Janeiro de 2027**).
* **Por que o nome PANOPTES?** Na mitologia grega, *Argos Panoptes* era o gigante de cem olhos que enxergava em todas as direções — metáfora para visibilidade abrangente no cluster Kubernetes.

---

### Slide 02: Agenda da Apresentação
* **O que está na tela:** Os 8 blocos da qualificação, indo do contexto e hipóteses até metodologia, arquitetura, design experimental, resultados empíricos, discussão/contribuições e cronograma datado até a defesa final.

---

### Slide 03: O Paradigma Cloud-Native & a Complexidade do Kubernetes
* **O que está na tela:** Transição de monólitos para microsserviços, efemeridade de pods, explosão telemétrica, falhas latentes (*Unknown Unknowns*) e pesquisa CNCF ($>84\%$ em produção).
* **Dica de fala:** *"O Kubernetes trouxe escala e agilidade, mas tornou o diagnóstico de falhas silenciosas extremamente difícil porque contêineres nascem e morrem em segundos e sinais isolados não contam a história completa."*

---

### Slide 04: Fundamentação Teórica: A Metáfora Arquitetural de Kalman
* **O que está na tela:** O conceito clássico de observabilidade de Rudolf Kalman (1959) e o diagrama comparando *Monitoring* vs. *Observability*.
* **Ponto crucial (correção do orientador):** Em microsserviços não existe prova algébrica de matrizes de estado ($x(t), y(t)$). Usamos Kalman explicitamente como **metáfora arquitetural de projeto**, e não como teorema formal de controle.
* **Dica de fala:** *"Resgatamos Kalman não como prova matemática linear, mas como metáfora arquitetural: enquanto o monitoramento tradicional alerta sobre sintomas conhecidos, a observabilidade estrutura sinais complementares para inferir causas internas de falhas desconhecidas."*

---

### Slide 05: Mapeamento da Observabilidade para Sistemas Cloud-Native
* **O que está na tela:** Mapeamento conceitual de $x(t)$ (estado interno), $u(t)$ (entradas/perturbações) e $y(t) = \mathcal{O} = \{M, L, T, E\}$, explicando explicitamente como **Eventos ($E$)** do Control Plane são projetados como séries estruturadas via `kube-state-metrics` (Prometheus) e streams de container (Loki), sem exigir um 4º banco de dados dedicado.

---

### Slide 06: O Diagnóstico Nativo do Kubernetes e seus Pontos Cegos
* **O que está na tela:** Análise conceitual e estrutural das ferramentas CLI nativas (`kubectl get`, `kubectl top`, `kubectl logs`) — sem antecipar códigos experimentais antes da metodologia — destacando os três pontos cegos estruturais: degradação silenciosa de rede gRPC, ausência de `trace_id` inter-serviços e volatilidade/ruído de logs locais.

---

### Slide 07: O Estado Atual do Ecossistema Open-Source (CNCF) & Escolhas de Projeto
* **O que está na tela:** Os quatro pilares CNCF com as **justificativas arquiteturais explícitas do Capítulo 4**: Prometheus (pull + `kube-state-metrics`), Loki + **Promtail** (DaemonSet Go leve que reutiliza `relabel_configs` do Prometheus garantindo paridade $1{:}1$ de labels sem duplicar heap Go de OTel Collector em cada nó), Tempo (blocos colunares *index-free* em PVC `local-path` no testbed ou Object Storage S3/GCS em nuvem, com pivô $O(1)$ por `traceID` e busca TraceQL `/api/search`) e OpenTelemetry em **modo Gateway (`Deployment`)** (concentrando *batching* e futuro *tail-sampling* sem multiplicar coletores nos workers de $4\,\text{GiB}$).

---

### Slide 08: Lacunas Arquiteturais & O Diferencial do PANOPTES
* **O que está na tela:** Por que empilhar Helm charts (stack LGTM padrão) não basta (*Cascading Span Bias*, falta de blueprint DSR auditável com MADRs e cegueira sobre o multiplicador OTLP *in-band*) e o **ineditismo de doutorado** do PANOPTES (`CP1`/`CP2`, `ConH1`–`ConH3`, 8 MADRs, *self-time* concorrente *zero-training*, decomposição de custo em $k=5$ deploys e modelo OMM).

---

### Slide 09: Perguntas de Pesquisa (RQs)
* **O que está na tela:** Questão Principal (**MRQ**) e quatro secundárias neutras e falseáveis: **SRQ1** requisitos de $\{M, L, T, E\}$, **SRQ2** *trade-off* entre integração OTLP e envelope operacional de CPU/RAM (sem pressupor ausência de sobrecarga), **SRQ3** eficácia diagnóstica frente a baselines e ablações, e **SRQ4** maturidade OMM.

---

### Slide 10: Declaração de Tese (*Thesis Statement*) & Objetivos
* **O que está na tela:** A **Declaração de Tese (*Thesis Statement*)** explícita e falseável no topo, seguida do Objetivo Geral e dos quatro Objetivos Específicos (**SO1** a **SO4**) alinhados 1-para-1 às SRQs (**SO1** requisitos $\leftrightarrow$ SRQ1; **SO2** arquitetura/IaC/overhead $\leftrightarrow$ SRQ2; **SO3** Chaos/ablações $\leftrightarrow$ SRQ3; **SO4** Rapid Review & OMM $\leftrightarrow$ SRQ4).

---

### Slide 11: Hipóteses Formais de Pesquisa
* **O que está na tela:** As duas hipóteses inferenciais ancoradas no **comparador primário `S3-Top` (`ADR-0008`)** e a proposição descritiva de envelope de recursos:
  * **$H_{1,1}$ ($MTTDiag_{\text{PANOPTES}} < MTTDiag_{\text{S3-Top}}$):** Tempo efetivo de diagnóstico frente ao comparador CLI nativo justo (`S3-Top`: `get + top + logs`).
    * *Primários:* **Kaplan-Meier / RMST($300\,\text{s}$)**, **Log-Rank** e **Wilcoxon pareado bilateral**;
    * *Referência histórica & Tamanho de Efeito:* `S3 Log-Only`, Mann-Whitney $U$ e **$\hat{A}_{12}$ com IC bootstrap 95%**.
  * **$H_{1,2}$ ($Acc_{\text{PANOPTES}} > Acc_{\text{S3-Top}}$):** Primário = **McNemar exato pareado bilateral** contra `S3-Top`; sensibilidade = referência histórica `S3 Log-Only`, ablações (`4a'`, `4c`), Fisher exato e IC Wilson 95%.
  * **$H_{1,3}$ (Proposição Descritiva de Envelope Operacional):** Avaliada descritivamente em **$k=5$ implantações independentes** (pois com $n=5$ o menor $p$ bilateral exato possível é $2/2^5 = 0{,}0625 > 0{,}05$) sob 3 perspectivas (100% tracing), usando o Data Plane útil de **$8\,\text{GiB}$** (2 workers) e reportando média $\pm$ DP, min–max e o custo total ao operador ($R_{\text{S2}} - R_{\text{S1}}$).

---

### Slide 12: Metodologia: Ciclo de Vida DSRM (Peffers et al., 2006)
* **O que está na tela:** As 6 etapas do DSRM, destacando na Etapa 5 o design fatorial $2 \times 2$ ancorado no comparador primário `S3-Top` (`ADR-0008`), ablações (`4a'`, `4c`), validação *out-of-sample* (`SEED=43`) e $k=5$ replicações de overhead, e na Etapa 6 os **8 MADRs**.

---

### Slide 13: Metodologia: Os Três Ciclos de Pesquisa DSR (Hevner et al., 2004)
* **O que está na tela:** Articulação entre Ciclo de Relevância, Ciclo de Rigor (apoiado na metáfora de Kalman, Chaos Engineering e literatura formal) e Ciclo de Design (`ADR-0001` a `ADR-0008`).

---

### Slide 14: Estado da Arte: Protocolo da Rapid Review Sistemática
* **O que está na tela:** Diretrizes de Cartaxo et al. (2018), gestão no *Parsifal*, 4 bases ($N=312$, 2018–Out 2025), funil PRISMA chegando aos **10 estudos primários nomeados** (Usman 2022 a Wei 2025; corte `QA1–QA4` $\ge 3{,}0/4{,}0$, $\kappa = 0{,}81$), esclarecendo que o Cap. 7 complementa essa revisão com a literatura geral de RCA em microsserviços.

---

### Slide 15: Posicionamento no Estado da Arte & Lacunas Endereçadas
* **O que está na tela:** **Quadro comparativo direto** posicionando o PANOPTES frente às 4 vertentes da literatura: (1) Revisões & Taxonomias (Usman 22, Kosińska 23, Faseeha 25, Wei 25), (2) Stacks K8s & Edge (Bruno 23, Araujo 24, Hartikainen 24), (3) RCA Multimodal/ML offline (Nezha 23, Han 24, MRCA 24, RCAEval/Pham 25) e (4) Modelos de Maturidade (Duarte 13, Patel 25, Wendler 2012). Deixa cristalino o diferencial: **IaC aberta + RCA *online zero-training* + custo *in-band/out-of-band* em $k=5$ deploys + OMM**.

---

### Slide 16: O Modelo de Maturidade de Observabilidade (OMM)
* **O que está na tela:** Matriz $5 \times 5$ (Becker et al., 2009; De Bruin et al., 2005) definindo os **15 QCIs (*Quantitative Capability Indicators*, $c_{k.j} \in [1, 5]$, $C(D_k) = \frac{1}{3}\sum_{j=1}^3 c_{k.j}$)** nas 5 dimensões ($D_1$–$D_5$), o índice euclidiano $\mathcal{I}(\mathcal{S}) \in [0, 1]$ e a regra *stage-gate* não-compensatória ($\text{Level}_{\text{eff}} = \min_k \lfloor C(D_k) \rfloor$).
* **Ponto forte para a banca (Tabela 7.5 — Auditoria dos 15 QCIs):** O índice euclidiano captura a progressão técnica real de `S3-Top` ($\mathcal{I} = \mathbf{0{,}210}$) $\rightarrow$ `4a'` ($\mathcal{I} = \mathbf{0{,}352}$, $C(D_2)=3{,}33$) $\rightarrow$ `4b` PANOPTES ($\mathcal{I} = \mathbf{0{,}476}$, atingindo nota de Nível 4 em $C(D_2)=4{,}00$ e $C(D_3)=4{,}00$), enquanto a regra *stage-gate* ($\text{Level}_{\text{eff}} = \mathbf{1}$) bloqueia automaticamente qualquer certificação organizacional prematura de Nível 4 por falta de SLOs em produção ($C(D_4)=1{,}67$) e *adaptive trace sampling* ($C(D_5)=2{,}33$)!

---

### Slide 17: Visão Geral da Arquitetura PANOPTES
* **O que está na tela:** Arquitetura em 4 camadas com alocação explícita nos 2 workers ($8\,\text{GiB}$ Data Plane): Coleta (OTel SDKs + Promtail, `node-exporter`, `cAdvisor` e Beyla passivo nos $k=5$ runs), Normalização (OTel Collector em `agent-1` com 100% de traces via `batch`), Backends (Prometheus em `agent-1`; Loki e Tempo com PVC de $10\,\text{GiB}$ em `agent-0`) e Consulta/RCA via APIs HTTP + Grafana (`ADR-0002`).

---

### Slide 18: Princípios de Controle (CPs) & Heurísticas de Contingência (ConHs)
* **O que está na tela:**
  * **CP1 (Complementaridade Multimodal / Vínculo Causal):** Em falhas isoladas, a ablação `4c` demonstra que o ganho atual vem da **complementaridade multimodal**; a diferenciação por vínculo causal cruzado fica para falhas compostas futuras.
  * **CP2 (Representação Unificada do Estado):** Convenções OTLP + labels Kubernetes para consultas HTTP puras.
  * **ConH1–ConH3:** Controle declarativo IaC, mitigação de *drift* e contenção de sobrecarga (condicionada a *trace sampling* e orçamento de RAM dedicado em clusters pequenos).

---

### Slide 19: Decisões Arquiteturais Registradas (MADR-0001 a MADR-0008)
* **O que está na tela:** Todas as **8 decisões metodológicas** rastreáveis:
  * **0001:** Design pareado estratificado (`SEED=42` e `43`, cadência $3\,\text{s}$/$4\,\text{s}$ nos 6 motores);
  * **0002:** Zero *data leakage* (100% APIs HTTP, sem fallback `kubectl`);
  * **0003:** Polling de $16\,\text{s}$ + **$k=5$ implantações independentes** contra pseudorreplicação temporal;
  * **0004:** Isolamento Chaos Mesh (`direction: to`, binding exato `cart` vs. `valkey-cart`, limpeza de finalizers);
  * **0005:** Poda de 8 pods não transacionais ($-1{,}86\,\text{GiB}$ RAM) para caber em $4\,\text{GiB}$/nó — também registrada como limite;
  * **0006:** Substrato K3d no WSL2 (`2.0 CPU`, `4G RAM`/nó; ressalva: WSL2 não expõe *swap-limit accounting*);
  * **0007:** Rastreia a evolução V1$\rightarrow$V2$\rightarrow$V3 do motor `4b`, limiares calibrados na `SEED=42` e avaliação congelada fora da amostra na `SEED=43` (Hastie et al., 2009);
  * **0008 (Novo — Pós-Revisão do Orientador):** Preserva os datasets iniciais `*_logfirst.csv`, reexecuta o `S3-Top` em cluster Vanilla limpo invertendo a precedência para `get pods -> top pods -> logs` (atingindo $100\%$ em `cpu-stress`/`pod-kill`, $76{,}7\%/73{,}3\%$ global e $0$ falsos positivos) e promove o `S3-Top` a **comparador primário** da tese.

---

### Slide 20: Design Fatorial $2 \times 2$ Estendido & Ambiente Experimental
* **O que está na tela:** Matriz base explicitando que **cada tratamento acopla dois fatores interagentes (*Substrato Telemétrico* + *Regras de Decisão do Motor*)**, ancorada no comparador primário `S3-Top` (`ADR-0008`), referência histórica `S3 / S3-Retest`, ablações (`4a`, `4a'`, `4c`), `SEED=42 & 43`, $k=5$ deploys com RPS do Locust medido (`:8089/stats/requests`), Chaos Mesh `v2.6.3` (justificado frente ao LitmusChaos por manipular namespaces Linux *in-place* via `chaos-daemon` sem *runner pods* por ensaio, preservando $T_0$ exato) e testbed K3d/WSL2 com **$4\,000\,\text{mCPU}$ e $8\,\text{GiB}$ RAM úteis no Data Plane**.

---

### Slide 21: Protocolo Chaos Mesh & Especificação dos 6 Motores de RCA
* **O que está na tela:** Abre a "caixa-preta" dos motores diretamente na apresentação: resume as 3 perturbações (`cpu-stress`, `network-delay` de $2000\,\text{ms}$, `pod-kill`) e traz a **tabela formal dos 6 motores** (`S3 Log`, `S3-Top`, `S4a`, `S4a'`, `S4c`, `S4b`) com fontes consultadas, ordem exata de precedência a cada ciclo de $4\,\text{s}$ e limiares calibrados (`ADR-0007`), registrando explicitamente a precedência corrigida `get -> top -> logs` no comparador primário `S3-Top` (`ADR-0008`).

---

### Slide 22: O Viés de Duração em Cascata & Decomposição *Self-Time*
* **O que está na tela:** Explicação do colapso do Cenário `4a` ($0{,}00\%$) e a **fórmula exata segura para concorrência** implementada em `calculate_exclusive_self_time`:
  $$T_{\text{self}}(s_i) = \max\!\Big(0,\; D(s_i) - \big|\mathcal{U}_{\text{children}}(s_i)\big|\Big)$$
  onde os intervalos temporais sobrepostos dos filhos são fundidos ($\mathcal{U}_{\text{children}}$) antes da subtração, evitando $T_{\text{self}} < 0$ em chamadas paralelas/assíncronas (`4a'` sobe para **$40{,}0\%$** / $60\%$ em rede; `4c`/`4b` atingem **$80{,}0\%\text{--}86{,}7\%$**).

---

### Slide 23: Proposição $H_{1,3}$: Sobrecarga de CPU & Vazão RPS ($k=5$ Implantações)
* **O que está na tela:** Tabela das **3 perspectivas de overhead de CPU + normalização por RPS do Locust** (sem `Beyla` passivo) + gráfico atualizado `k5_cpu_overhead.png`:
  * `Stack ÷ Workload S2`: **$10{,}46\% \pm 5{,}35\%$** ($[4{,}58\%;\; 14{,}99\%]$, cumprindo $\le 15\%$ nas $5/5$ implantações);
  * `Stack ÷ Baseline S1`: **$14{,}04\% \pm 0{,}99\%$**;
  * **`Total S2 − S1` (Custo Operador):** **$+691{,}9\,\text{mCPU}$ ($+97{,}5\%$ bruto)** e **$+157{,}7\%$ normalizado por RPS** ($647{,}6 \rightarrow 1\,645{,}4\,\text{mCPU}/\text{RPS}$).
* **Descoberta empírica via RPS (`App-Only` vs. `load-generator`):** Em $3/5$ deploys, S2 mantém o mesmo RPS de S1 ($1{,}03\text{--}1{,}20\,\text{req/s}$) com delta mínimo ($+2{,}3\text{--}17{,}5\%$); em $2/5$ deploys, a serialização 100% OTLP induz contenção *in-band* nos microsserviços (`App-Only` salta de $231$ para $1\,667\text{--}1\,949\,\text{mCPU}$ e reduz o RPS em malha fechada para $0{,}74\text{--}0{,}80\,\text{req/s}$), comprovando por que *trace sampling* é obrigatório.

---

### Slide 24: Proposição $H_{1,3}$: Pegada de RAM & Isolamento do `Beyla` ($k=5$)
* **O que está na tela:** Normalização sobre o Data Plane útil de **$8\,\text{GiB}$** (2 workers) + novo gráfico `k5_memory_overhead.png`:
  * **Pilha Central PANOPTES ($k=5$, sem `Beyla` passivo):** $1\,641{,}2 \pm 85{,}5\,\text{MiB}$ = **$20{,}03\% \pm 1{,}04\%$** do Data Plane ($[19{,}03\%;\; 21{,}22\%]$, **abaixo do teto de $30\%$ nas $5/5$ implantações!**);
  * **Isolamento empírico do `Beyla` passivo:** confrontando com a campanha preliminar ($2\,734{,}9\,\text{MiB} = 33{,}39\%$), demonstra-se que o DaemonSet eBPF respondia por **$+1\,093{,}8\,\text{MiB}$ ($+13{,}35\%$)** e $+120{,}7\,\text{mCPU}$.
* **Veredito descritivo honesto:** **Tetos *Out-of-Band* de $H_{1,3}$ Atendidos ($5/5$ clusters); Envelope Total Parcialmente Suportado** devido ao custo *in-band* de 100% OTLP sem amostragem.

---

### Slide 25: Hipótese $H_{1,1}$: Eficiência Diagnóstica ($MTTDiag$ & RMST)
* **O que está na tela:** Comparativo de **Mediana KM**, **RMST($300\,\text{s}$)** e coluna explícita **`Não Resolv. (Timeout)`**:
  * `S3-Top (Primário, ADR-0008)`: Mediana **$26{,}5 / 25{,}6\,\text{s}$**, RMST **$84{,}4 / 93{,}3\,\text{s}$**, $0$ falsos positivos ($23{,}3\%$ e $26{,}7\%$ censurados);
  * **`4b` PANOPTES:** Mediana **$17{,}26 / 23{,}13\,\text{s}$**, RMST **$63{,}20 / 75{,}67\,\text{s}$** (redução direcional de $-25{,}1\%$ e $-18{,}9\%$ no RMST frente ao `S3-Top`);
  * `S3 Log-Only (Ref. Histórica)`: RMST $242{,}4 / 226{,}0\,\text{s}$.
* **Veredito estatístico sem eufemismos:** **Não significativa globalmente a $\alpha = 0{,}05$ frente ao comparador primário `S3-Top`** (Seed 42: Log-Rank $p = 0{,}249$, Wilcoxon $p = 0{,}084$, $\hat{A}_{12} = 0{,}589$; Seed 43: Log-Rank $p = 0{,}682$, Wilcoxon $p = 0{,}885$, $\hat{A}_{12} = 0{,}504$), pois $20/30$ ensaios (`pod-kill` + `cpu-stress`) já são resolvidos em $100\%$ por ambos ($p < 0{,}001$ vs. referência histórica `S3 Log-Only`).

---

### Slide 26: Hipótese $H_{1,2}$: Acurácia ($Acc$), Ablações, `S3-Top` & `SEED=43`
* **O que está na tela:** Tabela estratificada pós-`ADR-0008` + gráfico dos 10 regimes (`final_accuracy_comparison.png`):
  * **Contraste global transparente (`4b` vs. `S3-Top`):** $83{,}3\%$ vs. $76{,}7\%$ (`SEED=42`) e $80{,}0\%$ vs. $73{,}3\%$ (`SEED=43`), McNemar exato **$p = 0{,}727$** em ambas as sementes (`4c` vs. `S3-Top`: $86{,}7\%$ vs. $76{,}7\%$, $p = 0{,}453$; vs. `S3 Log`: $p < 0{,}001$).
  * **Onde reside a contribuição cirúrgica (e o acoplamento das regras):** Em **`network-delay` gRPC silencioso** (`cart`, `currency`, `payment`), o `S3-Top` é **100% cego (`0/7` e `0/8` = `0%`)**, enquanto o `4b` isola **`5/7` (`71,4%`) e `5/8` (`62,5%`)** via `TEMPO_SELF_TIME` (e sem `kubectl`). Em contrapartida, nos $5$ ensaios HTTP de `shipping` ($3$ na 42 + $2$ na 43), a regex de 1 match do `S3-Top` captura $5/5$, enquanto a regra conservadora de múltiplos votos do `4b` não dispara — evidenciando que **as regras de decisão atuam como fator experimental acoplado ao substrato**.

---

### Slide 27: Análise de Sobrevivência (Kaplan-Meier) & Fragilidades Detectadas
* **O que está na tela:** Curvas de Kaplan-Meier atualizadas (`kaplan_meier_survival_curve.png`) + três lições metodológicas:
  1. **Assimetria HTTP vs. gRPC:** CLI nativa só enxerga `network-delay` quando há estouro explícito de deadline HTTP em log (`shipping`), ficando 100% censurada em gRPC silencioso;
  2. **Ruído ambiente (`S3 Log`, Seed 43):** em cluster reutilizado, censura caiu de $80{,}0\%$ para $3{,}3\%$, mas **$21/30$ ($70\%$)** viraram falsos positivos precoces;
  3. **Efeito de `top -> logs` em cluster limpo (`ADR-0008`):** eliminou todos os falsos positivos do `S3-Top` ($30\%/23\% \rightarrow \mathbf{0\%}$) e elevou `cpu-stress` a **$100\%$** ($21/21$).

---

### Slide 28: Ameaças à Validade & Limitações Explícitas
* **O que está na tela:** Quadro consolidado das 4 dimensões de validade incorporando a mitigação já executada do `S3-Top` (`ADR-0008`), o acoplamento entre regras de decisão e telemetria, a natureza descritiva de $H_{1,3}$ ($k=5$, $p_{\min}=0{,}0625$), a não-significância global frente ao `S3-Top` em $N=30$, o `Beyla` passivo nos $k=5$, os 8 pods podados e 100% tracing.

---

### Slide 29: Síntese das Contribuições (1/2) & Resposta para Gestores
* **O que está na tela:** Arquitetura PANOPTES (4 camadas, `CP1`/`CP2`, `ConH1`–`ConH3`), artefato *open-source* + **8 MADRs (`ADR-0001`–`ADR-0008`)** e o quadro de **Resposta em 2 Minutos para um Gestor de Plataforma (Impacto DPROF)** alinhado à matriz de decisão do Cap. 7.

---

### Slide 30: Síntese das Contribuições (2/2: Evidência & Maturidade)
* **O que está na tela:** Benchmark empírico sob Chaos (colapso de `4a`, recuperação por `self-time` em `4a'`, ganho específico em gRPC silencioso $62{,}5\text{--}71{,}4\%$ vs. $0\%$ no `S3-Top`, complementaridade `4c` $\approx$ `4b`, papel das regras do motor em `ADR-0008` e custo OTLP em $k=5$ deploys) e OMM $5\times 5$ com **sondagem laboratorial dos mecanismos técnicos ($D_1\text{--}D_3, D_5$)** e validação organizacional dos 15 QCIs na Fase 3.

---

### Slide 31: Produção Científica & Plano de Publicações DPROF
* **O que está na tela:** Portfólio concreto e temático (com 8 MADRs na Fase 1):
  * **Fase 0 (Nov 2026 — Finalizados):** *1. Rapid Review em K8s* (SBCARS) & *2. Taxonomia de Instrumentação*;
  * **Fase 1 (Dez 2026 – Jan 2027):** *3. PANOPTES Reference Architecture* (*Journal of Cloud Computing*) + estudos sobre *In-Band OTLP Tax* e *Cascading Span Bias*;
  * **Fase 2 (Fev – Abr 2027):** *4. PANOPTES Benchmark (K3d vs. GKE)* + recortes sobre *Trace Sampling ($10\%$/tail)* e *Falhas Compostas / eBPF sub-segundo*;
  * **Fase 3 (Mai – Jul 2027):** *5. Validação Prática do OMM* (após aprovação no **CEP/UFPE**).

---

### Slide 32: Roadmap Focalizado até a Defesa Final (Consolidação do Nível 4)
* **O que está na tela:** 4 entregas exequíveis em 9 meses para consolidar plenamente o **Nível 4** (posicionando **Autocura / Operator Nível 5** como visão pós-doutorado):
  1. **Curva de *Trace Sampling* ($10\%$ head vs. tail) & Validação Efêmera em GKE (Terraform)** (isolando `Beyla` passivo do baseline e simetrizando limiares de log);
  2. **Falhas Compostas Simultâneas para Testar Vínculo Causal (`CP1`)** (`4b` vs. `4c`);
  3. **Latência Sub-Segundo ($50\text{--}300\,\text{ms}$) com Telemetria eBPF Ativa** (Beyla / Cilium);
  4. **Validação Prática do OMM com Profissionais da Indústria** (sob protocolo aprovado no **CEP/UFPE**).

---

### Slide 33: Cronograma Datado até a Defesa Final (Nov 2026 – Nov 2027)
* **O que está na tela:** Fases 0 a 4 com marcos técnicos, éticos e de publicação: inclui explicitamente a **submissão ao CEP/UFPE (Plataforma Brasil) já na Fase 1 (Dez 2026 – Jan 2027)** para viabilizar o grupo focal, survey e casos organizacionais da Fase 3 (Mai–Jul 2027) antes da **Defesa Final DPROF em Nov 2027**.

---

### Slide 34: Agradecimentos e Encerramento
* **O que está na tela:** Encerramento institucional e abertura para arguição da banca.

---

## 4. Guia Completo dos Testes Estatísticos da Tese

Esta seção serve como guia de revisão rápida para explicar **por que cada teste foi escolhido**, **o que ele mede na prática** e **como interpretar os resultados** diante de perguntas metodológicas da banca.

### 4.1. Por que NÃO usamos um Teste $t$ Comum?

Em experimentos de engenharia de software com injeção de falhas, o teste $t$ clássico (paramétrico) viola três premissas fundamentais do nosso desenho:
1. **Censura à direita ($300\,\text{s}$):** quando um baseline não encontra a causa-raiz dentro da janela operacional, o ensaio é encerrado em $300\,\text{s}$. Sabemos que o tempo real seria $>300\,\text{s}$, mas não sabemos quanto — logo, a média aritmética comum ficaria distorcida.
2. **Distribuições não-normais (assimétricas):** tempos de diagnóstico e séries de CPU/RAM em Kubernetes possuem caudas longas e picos, não seguindo a curva normal (sino).
3. **Estrutura pareada (`ADR-0001`):** as **mesmas 30 falhas** (mesma semente `SEED=42` ou `SEED=43`, mesma ordem e mesmos serviços alvo) são executadas em cada cenário; ignorar esse pareamento desperdiçaria poder estatístico.

> **Três conceitos-base para ter na ponta da língua:**
> * **$p$-valor:** probabilidade de observar uma diferença tão grande quanto a obtida (ou maior) **se não existisse efeito real** ($H_0$ verdadeira). Usamos $\alpha = 0{,}05$ ($5\%$). $p < 0{,}05$ indica evidência contra o acaso, mas **não mede o tamanho do ganho**.
> * **Tamanho de Efeito ($\hat{A}_{12}$):** mede **o quão grande e relevante na prática** é a diferença observada, independentemente do tamanho da amostra.
> * **Intervalo de Confiança (IC 95%):** faixa de valores plausíveis para o parâmetro real considerando a incerteza da amostra ($N=30$).

---

### 4.2. Testes para $H_{1,1}$ — Eficiência Diagnóstica ($MTTDiag_{\text{PANOPTES}} < MTTDiag_{\text{Vanilla}}$)

* **Kaplan-Meier (KM) — Análise de Sobrevivência (Primário):**
  * *O que é:* estimador não-paramétrico (muito usado em ensaios clínicos) que calcula a probabilidade $P(T > t)$ de uma falha **continuar sem diagnóstico correto** após $t$ segundos.
  * *Por que usamos:* trata formalmente os ensaios **censurados à direita em $300\,\text{s}$** (e atribuições incorretas, tratadas como não convergidas no teto) sem inventar tempos artificiais. Também fornece a **Mediana KM** (instante em que $50\%$ das falhas já foram diagnosticadas).
* **RMST ($300\,\text{s}$) — *Restricted Mean Survival Time* (Primário):**
  * *O que é:* é a **área sob a curva de Kaplan-Meier** de $t=0$ até $t=300\,\text{s}$. Representa o **tempo médio esperado sem diagnóstico dentro da janela de $300\,\text{s}$**.
  * *Por que usamos:* quando o baseline censura no teto de $300\,\text{s}$, o RMST resume toda a curva de forma honesta: frente ao comparador primário `S3-Top` (`ADR-0008`), caiu direcionalmente de **$84{,}4\,\text{s}$ para $63{,}2\,\text{s}$** (`SEED=42`) e de **$93{,}3\,\text{s}$ para $75{,}7\,\text{s}$** (`SEED=43`) — e frente à referência histórica `S3 Log-Only`, de **$242{,}4\,\text{s}$** e **$226{,}0\,\text{s}$**.
* **Teste Log-Rank ($\chi^2$) (Primário):**
  * *O que é:* teste de hipótese que compara **duas curvas de Kaplan-Meier inteiras** ao longo de toda a janela temporal.
  * *Como interpretar:* frente ao comparador primário `S3-Top`, resulta em $p = 0{,}249$ (`SEED=42`) e $p = 0{,}682$ (`SEED=43`) porque $20/30$ ensaios (`pod-kill` + `cpu-stress`) são resolvidos em $100\%$ por ambos; já contra a referência histórica `S3 Log-Only`, alcança $\chi^2 = 23{,}36$ e $\chi^2 = 17{,}38$ (**$p < 0{,}001$**).
* **Wilcoxon Pareado Bilateral (*Wilcoxon Signed-Rank Test*) (Primário):**
  * *O que é:* equivalente não-paramétrico do teste $t$ pareado. Calcula as diferenças **ensaio por ensaio** ($d_i = T_{i,\text{Baseline}} - T_{i,\text{PANOPTES}}$ para $i = 1,\dots,30$), ordena os postos (*ranks*) de $|d_i|$ e testa se as diferenças positivas dominam sistematicamente.
  * *Por que usamos:* respeita o pareamento exato de `ADR-0001` sem exigir normalidade. Deu $p = 0{,}084$ (Seed 42) e $p = 0{,}885$ (Seed 43) vs. `S3-Top` (e **$p < 0{,}001$** vs. `S3 Log-Only` em ambas as seeds).
* **Mann-Whitney $U$ (Análise de Sensibilidade):**
  * *O que é:* equivalente não-paramétrico do teste $t$ para **duas amostras independentes** (ignora o pareamento entre o ensaio $i$ de um cenário e o ensaio $i$ do outro).
  * *Por que usamos:* serve como **checagem de robustez** ($p = 0{,}235$ / $0{,}959$ vs. `S3-Top`; $p < 0{,}001$ vs. `S3 Log-Only`).
* **$\hat{A}_{12}$ de Vargha-Delaney + IC Bootstrap 95% (Tamanho de Efeito):**
  * *O que é:* medida não-paramétrica de **probabilidade de superioridade estocástica**. Se escolhermos aleatoriamente um ensaio do PANOPTES e um do baseline, $\hat{A}_{12}$ é a probabilidade de o PANOPTES diagnosticar mais rápido (empates contam $0{,}5$).
  * *Escala de interpretação (Vargha & Delaney, 2000):* $0{,}50$ = sem efeito; $\ge 0{,}56$ = pequeno (*Small*); $\ge 0{,}64$ = médio (*Medium*); **$\ge 0{,}71$ = grande (*Large*)**.
  * *Na tese:* frente ao comparador primário `S3-Top`, $\hat{A}_{12} = 0{,}589$ $[0{,}499; 0{,}693]$ (`SEED=42`) e $0{,}504$ $[0{,}411; 0{,}605]$ (`SEED=43`); contra a referência histórica `S3 Log-Only`, $\hat{A}_{12} = \mathbf{0{,}803}$ (`SEED=42`) e **$\mathbf{0{,}772}$** (`SEED=43`, efeito grande).
  * *Por que Bootstrap 95%?* Como os dados são censurados e assimétricos, fazemos milhares de reamostragens com reposição dos 30 ensaios para construir o intervalo de confiança de 95% (ex.: $[0{,}684;\; 0{,}916]$). Todo o intervalo acima de $0{,}50$ confirma ganho consistente.

---

### 4.3. Testes para $H_{1,2}$ — Acurácia Diagnóstica ($Acc_{\text{PANOPTES}} > Acc_{\text{Baseline}}$)

Aqui o desfecho de cada ensaio é **binário** ($Acc \in \{0, 1\}$: errou ou acertou a causa-raiz exata).

* **Teste Exato de McNemar Pareado Bilateral (Primário):**
  * *O que é:* teste padrão para comparar **duas proporções binárias em amostras pareadas** (mesmos 30 ensaios testados em dois motores). Ele olha exclusivamente para os **pares discordantes**: quantas vezes o PANOPTES acertou onde o baseline errou ($b$) versus quantas vezes o baseline acertou onde o PANOPTES errou ($c$). Usa a distribuição binomial exata porque $b + c$ pode ser pequeno.
  * *Na tese:* contra o comparador primário `S3-Top` (`ADR-0008`), `4b` resulta em **$p = 0{,}727$** em ambas as seeds (5 vitórias de `4b` em gRPC silencioso vs. 3 vitórias de `S3-Top` em HTTP `shipping` na 42, e 5 vs. 3 na 43; `4c` vs. `S3-Top` dá $p = 0{,}453$). Contra a referência histórica `S3 Log-Only`, `4b` alcança **$p < 0{,}001$** em ambas as seeds; `4c` vs. `4b` dá **$p = 1{,}000$**.
* **Teste Exato de Fisher (Análise de Sensibilidade & Consistência):**
  * *O que é:* calcula a probabilidade exata em uma tabela de contingência $2 \times 2$ assumindo **amostras independentes** (ideal para $N$ pequeno, sem depender de aproximação qui-quadrado).
  * *Onde aparece:* como análise de sensibilidade de $H_{1,2}$ e na verificação de consistência entre `S3` ($6/30$) e `S3-Retest` ($7/30$), resultando em **$p = 1{,}000$**.
* **Intervalo de Confiança de Wilson 95% (Precisão das Proporções):**
  * *O que é:* método recomendado para calcular IC 95% de proporções binárias com amostras pequenas ($N=30$) ou taxas extremas ($0\%$ ou $100\%$).
  * *Por que Wilson e não o IC normal comum?* O IC normal simples pode gerar limites impossíveis ($<0\%$ ou $>100\%$) e dá largura zero quando acerta $0/30$ (`4a`). O método de Wilson mantém o intervalo sempre dentro de $[0\%, 100\%]$ e com cobertura real fiel (ex.: `4b` Seed 42 = $83{,}3\%$, IC $[66{,}4\%;\; 92{,}7\%]$; `4b` Seed 43 = $80{,}0\%$, IC $[62{,}7\%;\; 90{,}5\%]$).
* **Análise de Sensibilidade Excluindo `cpu-stress`:**
  * *Por que fizemos:* como o `S3 Log-Only` não coleta métricas de CPU ($0/11$ em `cpu-stress`), recalculamos Log-Rank, Wilcoxon, McNemar e $\hat{A}_{12}$ removendo todos os ensaios de `cpu-stress` para provar que o ganho do PANOPTES sobre logs puros persiste mesmo apenas em `pod-kill` + `network-delay` (Seed 42: Log-Rank $p = 0{,}011$, McNemar $p = 0{,}057$; Seed 43: Log-Rank $p = 0{,}003$, McNemar $p = 0{,}022$).

---

### 4.4. Testes para $H_{1,3}$ — Overhead de Recursos (CPU e RAM)

* **Anti-Pseudorreplicação (`ADR-0003` — Hurlbert, 1984) e $k=5$ Implantações Independentes:**
  * *O problema estatístico:* coletar 30 leituras seguidas a cada $16\,\text{s}$ no **mesmo cluster** mede a variação temporal dentro de uma única instância, mas essas 30 leituras são **autocorrelacionadas** (não são 30 observações independentes do custo de implantar o PANOPTES). Aplicar um teste de Wilcoxon direto sobre $N=30$ leituras inflava artificialmente a significância ($p \approx 10^{-9}$).
  * *A correção rigorosa:* além do intervalo de $16\,\text{s}$ (superando o cache de $15\,\text{s}$ do `metrics-server`), replicamos **todo o ciclo de provisionamento** (destruir cluster, recriar, estabilizar e coletar 30 amostras) em **$k=5$ implantações independentes**, tomando a média de cada implantação como a unidade estatística real ($n=5$).
* **Wilcoxon Pareado sobre as $k=5$ Médias de Implantação ($p = 0{,}062$):**
  * *Detalhe importantíssimo para a banca:* com $n=5$ pares independentes (S1 vs. S2 em cada implantação), mesmo quando **todas as 5 implantações** apresentam aumento consistente ($5$ de $5$ na mesma direção), o **menor $p$-valor bilateral matematicamente possível** no teste de Wilcoxon é $2 \times (1/2)^5 = 2/32 = \mathbf{0{,}0625}$ ($\approx 0{,}062$). Portanto, $p = 0{,}062$ reflete a direção unânime do aumento sob $k=5$ (limitado pelo tamanho de amostra $k=5$), e não "ausência de overhead".

---

### 4.5. Outros Conceitos Estatísticos Citados na Tese e nos Slides

* **Kappa de Cohen ($\kappa = 0{,}81$ — Rapid Review, Slide 14):**
  * Mede a **concordância entre dois avaliadores** na triagem e pontuação `QA1–QA4` dos estudos, **descontando a concordância que ocorreria por puro acaso** (diferente do percentual bruto de $91{,}3\%$). Valores $\kappa \ge 0{,}80$ indicam concordância quase perfeita / muito forte (Landis & Koch).
* **TOST (*Two One-Sided Tests* — Teste de Equivalência, Slide 27):**
  * *Por que é citado em `S3` vs. `S3-Retest`?* Um erro estatístico clássico é afirmar que "$p = 1{,}000$ prova que dois cenários são iguais/equivalentes". Na estatística clássica, não rejeitar $H_0$ significa apenas **ausência de diferença estatisticamente detectada** (consistência). Para provar equivalência formal dentro de uma margem $\pm \Delta$, seria necessário um teste **TOST**. Por isso, ajustamos o texto para falar em **consistência teste-reteste**, e não "prova de determinismo".
* **Poder Estatístico (*Statistical Power*, Slide 28):**
  * É a probabilidade de um teste detectar uma diferença real quando ela de fato existe ($1 - \beta$). Com $N=30$ ensaios onde $20/30$ (`pod-kill` + `cpu-stress`) já empatam em $100\%$ entre `4b` e `S3-Top`, a diferença global de $+6{,}7$ pp ($83{,}3\%$ vs. $76{,}7\%$ e $80{,}0\%$ vs. $73{,}3\%$) não é estatisticamente significativa ($p = 0{,}727$), pois o ganho real está concentrado nos $7\text{--}8$ ensaios de `network-delay` gRPC silencioso ($62{,}5\text{--}71{,}4\%$ vs. $0\%$). Reconhecer isso transparentemente fortalece a validade de conclusão da tese.

---

### 4.6. Tabela-Resumo ("Cola Mental" para a Banca)

| Teste / Métrica | Onde aparece | Tipo de dado | O que responde em 1 frase | Resultado-chave na tese |
| :--- | :--- | :--- | :--- | :--- |
| **Kaplan-Meier + RMST($300\,\text{s}$)** | $H_{1,1}$ (Slides 11, 25, 27) | Tempo com censura | Curva de não-resolução e tempo médio esperado sem diagnóstico até $300\,\text{s}$. | vs. `S3-Top`: `84,4→63,2 s` (42), `93,3→75,7 s` (43) |
| **Log-Rank ($\chi^2$)** | $H_{1,1}$ (Slides 11, 25, 27) | Curvas KM | As duas curvas de sobrevivência diferem ao longo dos $300\,\text{s}$? | $p = 0{,}249 / 0{,}682$ vs. `S3-Top` ($p < 0{,}001$ vs. `S3 Log`) |
| **Wilcoxon Pareado** | $H_{1,1}$ & $H_{1,3}$ (Slides 11, 23–25) | Contínuo pareado não-normal | Um cenário vence o outro sistematicamente nos mesmos pares? | $p = 0{,}084 / 0{,}885$ vs. `S3-Top`; $p = 0{,}062$ ($H_{1,3}$, $k=5$) |
| **Mann-Whitney $U$** | $H_{1,1}$ & `S3-Retest` | Contínuo independente | O ganho se mantém mesmo ignorando o pareamento (sensibilidade)? | $p < 0{,}001$ (`4b` vs. `S3 Log`); $p = 0{,}655$ (`S3` vs. `Retest`) |
| **$\hat{A}_{12}$ + Bootstrap 95%** | $H_{1,1}$ (Slides 11, 25) | Tamanho de efeito | Qual a chance de o PANOPTES vencer num sorteio aleatório, com margem de erro? | `0,589` / `0,504` vs. `S3-Top` (`0,803` / `0,772` vs. `S3 Log`) |
| **McNemar Exato** | $H_{1,2}$ (Slides 11, 26) | Binário pareado | Entre os pares onde só um acertou, houve separação estatística? | $p = 0{,}727$ vs. `S3-Top`; $p < 0{,}001$ vs. `S3`; $p = 1{,}000$ (`4c` vs. `4b`) |
| **Fisher Exato** | $H_{1,2}$ & `S3-Retest` | Binário independente ($2\times 2$) | As proporções diferem assumindo amostras independentes? | $p = 1{,}000$ (`S3` vs. `S3-Retest`) |
| **IC de Wilson 95%** | $H_{1,2}$ (Slides 11, 26) | Proporção ($N=30$) | Qual a faixa plausível real da acurácia sem distorcer extremos ($0\%$ / $100\%$)? | `S3-Top`: `[59,1; 88,2]%` (42); `4b`: `[66,4; 92,7]%` (42) |
| **Kappa de Cohen ($\kappa$)** | Rapid Review (Slide 14) | Concordância categórica | Os revisores concordaram na triagem além do que seria mero acaso? | $\kappa = 0{,}81$ ($91{,}3\%$ concordância bruta) |
| **TOST (conceito)** | `S3-Retest` (Slide 27) | Equivalência formal | Por que $p = 1{,}000$ indica consistência, mas não prova equivalência? | Evita superafirmação estatística |

---

## 5. As Principais Descobertas Científicas ("O Ouro da Tese")

1. **O Viés de Duração em Cascata e a Decomposição de *Self-Time*:** Tracing inclusivo convencional (`4a`) erra $100\%$ das causas-raiz em falhas distribuídas ($0/30$). Subtrair a união dos spans filhos ($T_{\text{self}}$) com resolução L4/L7 (`4a'`) eleva a acurácia isolada para $40{,}0\%$ ($60\%$ em `network-delay`).
2. **Isolamento Cirúrgico contra o Comparador Primário (`S3-Top`, `ADR-0008`) & Papel das Regras do Motor:** Com precedência `top -> logs` em cluster limpo, o Kubernetes nativo (`S3-Top`) resolve $100\%$ de `pod-kill` ($19/19$) e `cpu-stress` ($21/21$) com zero falsos positivos ($73{,}3\text{--}76{,}7\%$ global), mas é **100% cego ($0/15 = 0\%$) em atrasos gRPC silenciosos**, onde o PANOPTES (`4b`) isola **$62{,}5\text{--}71{,}4\%$** ($5/8$ e $5/7$) 100% via APIs HTTP — enquanto os $5$ ensaios HTTP de `shipping` demonstram empiricamente o acoplamento entre regras de decisão (1 hit vs. confirmação múltipla) e substrato de telemetria.
3. **Quantificação Honesta do Preço Operacional ($k=5$ Implantações com RPS e `Beyla` Isolado):** A pilha central *out-of-band* do PANOPTES cumpre ambos os tetos operacionais nas $5/5$ implantações ($10{,}46\%$ CPU $\le 15\%$ e $1\,641{,}2\,\text{MiB} = 20{,}03\%$ de $8\,\text{GiB}$ RAM $\le 30\%$, isolando $+1{,}09\,\text{GiB}$ do `Beyla` passivo), mas a exportação de 100% dos traces sem amostragem induz contenção bimodal OTLP *in-band* ($+97{,}5\%$ bruto / $+157{,}7\%$ por RPS) — tornando *trace sampling* requisito arquitetural indispensável.

---

## 6. Possíveis Perguntas da Banca e Como Responder

### Pergunta 1: *"Como ficou o veredito de $H_{1,3}$ após isolar o `Beyla` passivo e normalizar pela vazão (RPS) do Locust?"*
* **Como responder:**
  > *"Essa reexecução multi-implantação ($k=5$) respondeu duas questões metodológicas decisivas. Primeiro, ao isolar o DaemonSet `grafana/beyla` passivo, provamos que a **pilha central *out-of-band* do PANOPTES** (Prometheus, Loki, Tempo, Collector, Promtail e Grafana) **cumpre ambos os tetos operacionais de $H_{1,3}$ nas $5/5$ implantações**: $10{,}46\% \pm 5{,}35\%$ de CPU ($\le 15\%$) e $1\,641{,}2 \pm 85{,}5\,\text{MiB}$ de RAM ($20{,}03\% \pm 1{,}04\%$ dos $8\,\text{GiB}$ úteis, abaixo dos $30\%$), quantificando em $+1{,}09\,\text{GiB}$ ($+13{,}35\%$) o custo isolado do DaemonSet eBPF. Segundo, ao separar o pod `load-generator` e medir o RPS concorrente do Locust, descobrimos um **regime bimodal *in-band*** sob 100% tracing: em $3/5$ deploys o overhead total de CPU foi mínimo ($+2{,}3\text{--}17{,}5\%$), mas em $2/5$ deploys a serialização OTLP elevou a CPU dos microsserviços (`App-Only`) para $1{,}67\text{--}1{,}95\,\text{vCPU}$ e derrubou o RPS em malha fechada para $0{,}74\text{--}0{,}80\,\text{req/s}$ ($+97{,}5\%$ bruto / $+157{,}7\%$ por RPS na média). Isso prova empiricamente por que *head/tail trace sampling* é obrigatório em produção."*

### Pergunta 2: *"Por que o Cenário `4c` (sem correlação entre pilares) empatou com o `4b` ($86{,}7\%$ vs. $83{,}3\%$)? Então não houve correlação causal?"*
* **Como responder:**
  > *"Exatamente — a ablação `4c` foi desenhada justamente para responder essa pergunta com rigor científico. Como o protocolo atual injeta uma falha isolada por ensaio, um único pilar especializado (Prometheus para CPU, Loki/PromQL para `pod-kill`, Tempo `self-time` para `network-delay`) basta para apontar o culpado. Por isso, revisamos toda a tese para afirmar honestamente que o ganho atual vem da **complementaridade multimodal** e da decomposição de `self-time`. Para diferenciar correlação causal cruzada (`CP1`) de detectores independentes (`4c`), incluímos campanhas com **falhas compostas simultâneas** na Fase 2 (Fev–Abr 2027)."*

### Pergunta 3: *"Com `kubectl top` (`S3-Top`, `ADR-0008`) chegando a $73{,}3\text{--}76{,}7\%$ ($100\%$ em CPU e crash) e McNemar $p = 0{,}727$, vale mesmo a pena implantar toda a pilha PANOPTES?"*
* **Como responder:**
  > *"Essa reexecução limpa do `S3-Top` (`ADR-0008`) foi fundamental justamente para entregar uma regra de decisão honesta a gestores de plataforma (DPROF). Se um cluster pequeno sofre majoritariamente com crashes de pods, saturação de CPU e timeouts HTTP explícitos — e a operação permite acesso direto via `kubectl` —, o `S3-Top` (`get -> top -> logs`) já resolve $73{,}3\text{--}76{,}7\%$ sem custo de pods extras. Porém, nos $15$ ensaios de degradação silenciosa gRPC (`cart`, `currency`, `payment`), o `S3-Top` acertou **zero ($0/15 = 0\%$)**, enquanto o PANOPTES isolou **$62{,}5\text{--}71{,}4\%$** operando 100% via APIs HTTP sem acesso privilegiado `kubectl`, além de reter telemetria histórica após evicção de pods."*

### Pergunta 4: *"Por que você usou Kalman se microsserviços não são sistemas lineares com matrizes de estado?"*
* **Como responder:**
  > *"Concordamos plenamente: na versão consolidada da tese deixamos explícito que Kalman (1959) é usado como **metáfora arquitetural de projeto**, e não como prova algébrica de teoria de controle. A metáfora ajuda a separar monitoramento sintomático (*known unknowns*) de observabilidade estruturada para inferir causas internas de falhas latentes (*unknown unknowns*)."*

### Pergunta 5: *"O Modelo de Maturidade (OMM) já está validado? E como fica o Comitê de Ética (CEP)?"*
* **Como responder:**
  > *"Ainda não em campo organizacional — e assumimos isso de forma transparente. Os experimentos controlados fornecem **evidência laboratorial inicial** distinguindo os Níveis 2, 3 e 4 em capacidade diagnóstica (inclusive mostrando como a regra *stage-gate* não-compensatória $\min_k \lfloor C(D_k) \rfloor$ aponta corretamente o gargalo em $D_5$ quando se roda 100% tracing sem amostragem). Para a validação formal com praticantes na Fase 3 (Maio–Julho de 2027), já antecipamos a submissão do protocolo ao **CEP/UFPE (Plataforma Brasil)** na Fase 1, garantindo tempo hábil de tramitação ética antes do grupo focal, survey e aplicação em 2–3 organizações."*

### Pergunta 6: *"Qual é o ineditismo de doutorado além de integrar a stack LGTM padrão (OTel + Prometheus + Loki + Tempo) via Helm?"*
* **Como responder:**
  > *"Integrar charts da CNCF é apenas o meio de instanciação; a contribuição de doutorado (DSR + DPROF) está em quatro entregas de conhecimento que a stack LGTM bruta não fornece: (1) formalização e prova empírica do *Cascading Span Bias* ($0\%$ no tracing inclusivo) resolvido por decomposição *zero-training* de *self-time* com união de intervalos concorrentes (sem exigir treino histórico offline de GNN/ML como Nezha ou MRCA); (2) isolamento experimental entre complementaridade multimodal (`4c`), correlação cruzada (`4b`) e precedência de regras frente ao comparador nativo justo (`S3-Top`, `ADR-0008`); (3) decomposição multi-implantação ($k=5$) normalizada por RPS do Locust separando a pilha central *out-of-band* ($20{,}0\%$ RAM, $10{,}5\%$ CPU), o DaemonSet eBPF (`+1,09 GiB`) e o regime bimodal OTLP *in-band* ($+97{,}5\%$ bruto / $+157{,}7\%/\text{RPS}$); e (4) o modelo prescritivo $5\times 5$ do OMM com auditoria empírica dos 15 QCIs e regra *stage-gate*."*

### Pergunta 7: *"Por que `4b` acertou $50\%$ ($5/10$) em `network-delay` enquanto `4c` acertou $70\%$ ($7/10$) na `SEED=42`?"*
* **Como responder:**
  > *"Auditando os JSONLs linha a linha, verificamos que `4a'`, `4c` e `4b` isolaram **exatamente os mesmos 5 atrasos silenciosos de gRPC** (`cart` e `currency`, ensaios 3, 5, 6, 14 e 28) via `TEMPO_SELF_TIME` (McNemar $p = 1{,}000$, sem diferença estatística). A diferença de 2 ensaios ocorreu exclusivamente em `shipping` (chamado com menor frequência nas jornadas de checkout do Locust), onde na execução de `4c` houve disparo intermitente de erro HTTP em log e um restart de container capturado pelo detector isolado."*

### Pergunta 8: *"Onde está o 4º sinal — Eventos ($E$) — se a arquitetura usa apenas 3 backends (Prometheus, Loki e Tempo)?"*
* **Como responder:**
  > *"Eventos estruturais do Control Plane do Kubernetes ($E$ — criação, término abrupto, *restarts* e transições de pods) não exigem um quarto banco de dados dedicado: no PANOPTES eles são projetados em séries temporais estruturadas via `kube-state-metrics` dentro do Prometheus (consultados via PromQL `kube_pod_container_status_restarts_total` e `container_start_time_seconds`) e complementados pelos fluxos de container no Loki."*

### Pergunta 9: *"Sua fórmula de *Self-Time* gera valores negativos quando um microsserviço faz chamadas filhas em paralelo?"*
* **Como responder:**
  > *"Não! Tanto na equação do Slide 22 quanto na função Python `calculate_exclusive_self_time` do motor de RCA, nós ordenamos e fundimos todos os intervalos temporais sobrepostos dos spans filhos ($\mathcal{U}_{\text{children}}$) limitados à janela do pai antes de subtrair de $D(s_i)$, aplicando ainda $\max(0, \dots)$. Assim, chamadas paralelas (*fan-out* concorrente) nunca são contadas em dobro nem produzem *self-time* negativo."*

---
*Documento atualizado e sincronizado com a versão blindada da tese e os 34 slides da apresentação de qualificação DPROF CIn-UFPE (Janeiro de 2027).*
