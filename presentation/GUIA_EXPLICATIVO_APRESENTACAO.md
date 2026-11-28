# 🎓 Guia Explicativo da Apresentação de Qualificação de Doutorado
## Projeto PANOPTES: Arquitetura de Referência para Observabilidade em Kubernetes

> **Autor:** Fagner Fernandes Candido da Silva  
> **Orientador:** Prof. Dr. Vinícius Cardoso Garcia  
> **Coorientador:** Prof. Dr. Jackson Raniel Florêncio da Silva  
> **Instituição:** Centro de Informática (CIn) — Universidade Federal de Pernambuco (UFPE)  
> **Área:** Engenharia de Software e Linguagens de Programação (PPGCC — DPROF)  
> **Previsão da Qualificação:** Meados de Janeiro de 2027  
> **Objetivo deste documento:** Explicar detalhadamente, slide por slide, todo o conteúdo atualizado da apresentação de qualificação em linguagem acessível e rigorosamente alinhada à versão consolidada da tese.

---

## 📑 Sumário

1. [O Trabalho em 2 Minutos (Visão Executiva DPROF)](#1-o-trabalho-em-2-minutos-visão-executiva-dprof)
2. [Pequeno Glossário Sem Complicações](#2-pequeno-glossário-sem-complicações)
3. [Explicação Detalhada Slide por Slide](#3-explicação-detalhada-slide-por-slide)
4. [As Principais Descobertas Científicas ("O Ouro da Tese")](#4-as-principais-descobertas-científicas-o-ouro-da-tese)
5. [Possíveis Perguntas da Banca e Como Responder](#5-possíveis-perguntas-da-banca-e-como-responder)

---

## 1. O Trabalho em 2 Minutos (Visão Executiva DPROF)

Se um **gerente de engenharia de plataforma** perguntar o que esta pesquisa entrega em dois minutos, a resposta empírica direta é:

* **O Problema:** Em clusters Kubernetes, ferramentas de terminal focadas só em logs (`S3 Log-Only`) acertam apenas **$20\text{--}27\%$** das causas-raiz sob falhas distribuídas. Quando complementadas com métricas nativas e status de pods (`S3-Top`: `kubectl top` + `get pods`), sobem para **$60\text{--}67\%$**, mas continuam estruturalmente cegas a atrasos silenciosos de rede/RPC (**$20\text{--}30\%$** em `network-delay`).
* **A Solução (PANOPTES):** Uma arquitetura de referência *open-source* e *vendor-agnostic* baseada em OpenTelemetry, Prometheus, Loki e Tempo que amplia a acurácia diagnóstica automatizada para **$80{,}0\text{--}86{,}7\%$** (validada também fora da amostra na `SEED=43`), reduzindo o tempo médio restrito de diagnóstico (**RMST em $300\,\text{s}$**) de **$242{,}4\,\text{s}$ para $63{,}2\,\text{s}$** (Seed 42) e de **$226{,}0\,\text{s}$ para $75{,}7\,\text{s}$** (Seed 43), graças à **complementaridade multimodal** e à decomposição de ***Self-Time*** exclusivo.
* **O Preço Operacional Honesto:** Em um cluster pequeno de 2 workers ($8\,\text{GiB}$ no Data Plane) com **100% de traces encaminhados sem amostragem**, a CPU total do cluster mais que dobra (**$+115{,}6\%$** na média de $k=5$ implantações independentes, impulsionada pela serialização OTLP dentro dos pods), os backends consomem **$\sim 2{,}7\text{--}3{,}2\,\text{GiB}$ de RAM fixa** ($33{,}4\%$ do Data Plane) e atrasos severos de rede ($2000\,\text{ms}$) ainda atingem um teto de **$50\text{--}70\%$**.
* **Regra Prática para Times:** Se os incidentes predominantes são *crashes* e saturação de CPU, `kubectl top`, status de pods e logs já cobrem **$60\text{--}67\%$**. Adotar o PANOPTES completo se justifica quando atrasos silenciosos de rede/RPC importam — desde que se reserve **$\sim 3\,\text{GiB}$ de RAM** fixa e se ative **amostragem de traces** (*head/tail sampling*).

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
* **Self-Time ($T_{\text{self}}$):** Tempo exclusivo gasto por um microsserviço, descontando o tempo que ele apenas aguardou respostas de chamadas filhas ($T_{\text{self}} = T_{\text{span}} - \sum T_{\text{children}}$).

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
* **O que está na tela:** Mapeamento conceitual de $x(t)$ (estado interno), $u(t)$ (entradas/perturbações) e $y(t) = \mathcal{O} = \{M, L, T, E\}$, destacando o risco de ações cegas de orquestração e o objetivo do PANOPTES (integrar sinais com custo operacional quantificado).

---

### Slide 06: O Diagnóstico Padrão do Kubernetes e suas Limitações
* **O que está na tela:** Limitações da CLI nativa (`kubectl logs/describe/top`), três pontos cegos críticos e a evidência empírica comparando os dois baselines nativos:
  * **`S3 Log-Only`:** $20{,}0\text{--}26{,}7\%$ de acurácia ($73\text{--}80\%$ censurados em cluster limpo; $0/11$ em `cpu-stress`);
  * **`S3-Top` (`kubectl top + get + logs`):** sobe para $60{,}0\text{--}66{,}7\%$ (recupera `pod-kill` e grande parte de `cpu-stress`);
  * **Gargalo estrutural restante:** apenas $20\text{--}30\%$ em `network-delay` silencioso (gRPC).

---

### Slide 07: O Estado Atual do Ecossistema Open-Source (CNCF)
* **O que está na tela:** Os quatro pilares abertos consolidados pela CNCF: Prometheus (métricas), Grafana Loki (logs indexados por *labels*), Grafana Tempo (traces *index-free*) e OpenTelemetry (instrumentação e convenções semânticas neutras).

---

### Slide 08: Lacunas Arquiteturais & A Missão do PANOPTES
* **O que está na tela:** As 3 lacunas (silos, integração manual, Efeito Observador) e a missão do PANOPTES: harmonizar componentes CNCF via IaC reproduzível, aplicar `CP1`/`CP2` (complementaridade multimodal + *self-time* via APIs HTTP OTLP) e avaliar `ConH1`–`ConH3` expondo com transparência o custo de CPU/RAM (100% tracing vs. amostragem).

---

### Slide 09: Perguntas de Pesquisa (RQs)
* **O que está na tela:** Pergunta Principal (**MRQ**) e quatro secundárias (**SRQ1** requisitos, **SRQ2** integração vs. overhead, **SRQ3** eficácia diagnóstica sob Chaos, **SRQ4** maturidade OMM).

---

### Slide 10: Objetivos da Pesquisa (Geral e Específicos)
* **O que está na tela:** Objetivo Geral e quatro Objetivos Específicos (**SO1** a **SO4**), alinhados diretamente às SRQs.

---

### Slide 11: Hipóteses Formais de Pesquisa
* **O que está na tela:** As três hipóteses formais com os testes estatísticos revisados:
  * **$H_{1,1}$ ($MTTDiag_{\text{PANOPTES}} < MTTDiag_{\text{Vanilla}}$):** O tempo efetivo de diagnóstico no PANOPTES é menor que no Kubernetes Vanilla.
    * *Primários:* **Kaplan-Meier / RMST($300\,\text{s}$)** (curva de sobrevivência lidando com censura em $300\,\text{s}$ e área sob a curva = tempo médio esperado sem diagnóstico na janela), **Log-Rank** (testa se as curvas inteiras diferem) e **Wilcoxon pareado bilateral** (compara par a par cada uma das 30 falhas idênticas sem assumir normalidade);
    * *Sensibilidade & Tamanho de Efeito:* **Mann-Whitney $U$** (checa robustez ignorando o pareamento) e **$\hat{A}_{12}$ com IC bootstrap 95%** (probabilidade de o PANOPTES ser mais rápido que o Vanilla em sorteios aleatórios; $\ge 0{,}71$ = efeito grande).
  * **$H_{1,2}$ ($Acc_{\text{PANOPTES}} > Acc_{\text{Baseline}}$):** Primário = **McNemar exato pareado bilateral**; sensibilidade = Fisher exato e IC Wilson 95% (com e sem `cpu-stress`).
  * **$H_{1,3}$ (Overhead):** Avaliada em **$k=5$ implantações independentes** sob 3 perspectivas (100% tracing), usando o Data Plane útil de **$8\,\text{GiB}$** (2 workers) e reportando o custo total ao operador ($R_{\text{S2}} - R_{\text{S1}}$).

---

### Slide 12: Metodologia: Ciclo de Vida DSRM (Peffers et al., 2006)
* **O que está na tela:** As 6 etapas do DSRM, destacando na Etapa 5 o design fatorial $2 \times 2$ estendido com `S3-Top`, ablações (`4a'`, `4c`), validação *out-of-sample* (`SEED=43`) e $k=5$ replicações de overhead.

---

### Slide 13: Metodologia: Os Três Ciclos de Pesquisa DSR (Hevner et al., 2004)
* **O que está na tela:** Articulação entre Ciclo de Relevância, Ciclo de Rigor (apoiado na metáfora de Kalman, Chaos Engineering e literatura formal) e Ciclo de Design.

---

### Slide 14: Estado da Arte: Protocolo da Rapid Review Sistemática
* **O que está na tela:** Diretrizes de Cartaxo et al. (2018), gestão no *Parsifal*, 4 bases ($N=312$, 2018–2025) e funil PRISMA chegando a **10 estudos primários** (8 diretos + 2 via *snowballing* com $\text{QA} = 3{,}5$), usando rubrica `QA1–QA4` com corte global $\text{QA} \ge 3{,}0/4{,}0$ e concordância inter-avaliadores de $91{,}3\%$ ($\kappa = 0{,}81$).

---

### Slide 15: Estado da Arte: Lacunas da Literatura & Contribuições
* **O que está na tela:** A *Lacuna de Validação* (Wendler, 2012) e a resposta honesta desta tese: OMM com **evidência laboratorial inicial (L2–L4)** e validação prática pós-qualificação; arquitetura PANOPTES mirando Nível 4 com custo quantificado; e avaliação pareada com ablações, baseline justo (`S3-Top`) e semente inédita (`SEED=43`).

---

### Slide 16: O Modelo de Maturidade de Observabilidade (OMM)
* **O que está na tela:** Matriz $5 \times 5$ (Becker et al., 2009; De Bruin et al., 2005) com **5 dimensões ($D_1$–$D_5$, 15 QCIs)** e função *stage-gate* não-compensatória ($\text{Level}_{\text{eff}} = \min_k \lfloor C(D_k) \rfloor$):
  * **L1 (Opaque):** Sem instrumentação ($\mathcal{O}(t)=\emptyset$).
  * **L2 (Reactive):** CLI nativa (`kubectl logs/get/top`) — $20\text{--}27\%$ (logs), $60\text{--}67\%$ (`S3-Top`), cego em rede gRPC.
  * **L3 (Fragmented):** Silos sem integração — sofre *Cascading Span Bias* ($0\%$ inclusivo; $40\%$ em `4a'`).
  * **L4 (Correlated — Alvo PANOPTES):** Complementaridade multimodal + `self-time` ($80\text{--}87\%$ acc; RMST $59\text{--}76\,\text{s}$; gargalo atual em $D_5$ sem *sampling*).
  * **L5 (Autonomous):** AIOps/self-healing em malha fechada (roadmap).
* **Nota importante:** Evite dizer "Validação Tipo 3 concluída" ou "preenchemos a lacuna de Wendler" — a evidência atual é **laboratorial inicial (L2–L4)**, com validação formal junto a profissionais na **Fase 3 (2027)**.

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

### Slide 19: Decisões Arquiteturais Registradas (MADR-0001 a MADR-0007)
* **O que está na tela:** Todas as **7 decisões metodológicas** rastreáveis:
  * **0001:** Design pareado estratificado (`SEED=42` e `43`, cadência $3\,\text{s}$/$4\,\text{s}$ nos 6 motores);
  * **0002:** Zero *data leakage* (100% APIs HTTP, sem fallback `kubectl`);
  * **0003:** Polling de $16\,\text{s}$ + **$k=5$ implantações independentes** contra pseudorreplicação temporal;
  * **0004:** Isolamento Chaos Mesh (`direction: to`, binding exato `cart` vs. `valkey-cart`, limpeza de finalizers);
  * **0005:** Poda de 8 pods não transacionais ($-1{,}86\,\text{GiB}$ RAM) para caber em $4\,\text{GiB}$/nó — também registrada como limite;
  * **0006:** Substrato K3d no WSL2 (`2.0 CPU`, `4G RAM`/nó; ressalva: WSL2 não expõe *swap-limit accounting*);
  * **0007 (Novo):** Rastreia a evolução V1$\rightarrow$V2$\rightarrow$V3 do motor `4b`, limiares calibrados na `SEED=42` e avaliação congelada fora da amostra na `SEED=43` (Hastie et al., 2009).

---

### Slide 20: Design Fatorial $2 \times 2$ Estendido & Ambiente Experimental
* **O que está na tela:** Matriz base ampliada com os braços de validade interna (`S3-Retest`, `S3-Top`, `4a'`, `4c`, `SEED=42 & 43`, $k=5$ deploys) e testbed K3d/WSL2 com **$4\,000\,\text{mCPU}$ e $8\,\text{GiB}$ RAM úteis no Data Plane** (Control Plane com taint `NoSchedule`, K3s `v1.34.5 / v1.35.5`, 8 pods podados, 100% traces).

---

### Slide 21: Protocolo de Injeção de Falhas (Chaos Mesh)
* **O que está na tela:** Três classes de falhas (`cpu-stress`, `network-delay` de $2000\,\text{ms}$, `pod-kill`), duas sementes pareadas (`SEED=42`: $11/10/9$ e `SEED=43`: $10/10/10$), censura em $300\,\text{s}$, *cooldown* de $20\,\text{s}$, auditoria JSONL e especificação formal dos 6 motores no Apêndice C.

---

### Slide 22: O Viés de Duração em Cascata: Por que o Tracing Isolado Falhou?
* **O que está na tela:** Explicação do colapso do Cenário `4a` ($0{,}00\%$ — duração inclusiva culpa o gateway `frontend`) e a escada de melhora com `self-time` ($T_{\text{self}} = T_{\text{span}} - \sum T_c$):
  * Apenas Tempo + `self-time` (**`4a'`**): sobe de $0\%$ para **$40{,}0\%$** ($60\%$ em `network-delay`);
  * Combinando os 3 pilares (**`4c`/`4b`**): atinge **$80{,}0\%\text{--}86{,}7\%$**.

---

### Slide 23: Hipótese $H_{1,3}$: Sobrecarga de CPU ($k=5$ Implantações)
* **O que está na tela:** As **3 perspectivas de overhead de CPU** sob 100% de traces sem amostragem ($k=5$ implantações independentes vs. execução inicial):
  * `Stack ÷ Workload S2`: **$14{,}48\% \pm 5{,}99\%$** ($9{,}51\%$ no run inicial);
  * `Stack ÷ Baseline S1`: **$24{,}20\% \pm 2{,}67\%$** ($25{,}27\%$ inicial);
  * **`Total S2 − S1` (Custo Real ao Operador):** **$+1\,058{,}9\,\text{mCPU}$ ($+115{,}6\%$)** ($+191{,}2\%$ inicial), porque a serialização OTLP dobra a CPU dentro dos próprios pods da aplicação ($920{,}4 \rightarrow 1\,757{,}3\,\text{mCPU}$).
* **Nota estatística:** Variância relevante do Locust entre implantações ($\text{SD} = 745{,}5\,\text{mCPU}$); Wilcoxon pareado nas $k=5$ médias: $p = 0{,}062$ (mínimo exato para $n=5$).

---

### Slide 24: Hipótese $H_{1,3}$: Pegada de RAM & Veredito (Parcialmente Suportada)
* **O que está na tela:** Normalização correta sobre o Data Plane útil de **$8\,\text{GiB}$** (2 workers):
  * Pilha PANOPTES ($k=5$): $2\,734{,}9 \pm 128{,}5\,\text{MiB}$ = **$33{,}39\% \pm 1{,}57\%$** do Data Plane ($39{,}50\%$ no run inicial);
  * Delta Total (`S2 − S1`): $+2\,975{,}4 \pm 216{,}5\,\text{MiB}$ (**$+139{,}17\%$**; $114{,}95\%$ da RAM do workload podado).
* **Veredito honesto:** **$H_{1,3}$ Parcialmente Suportada** — a CPU *out-of-band* da pilha fica próxima de $15\%$, mas a RAM fixa excede o teto de $30\%$ e a CPU total dobra sem *trace sampling*.

---

### Slide 25: Hipótese $H_{1,1}$: Eficiência Diagnóstica ($MTTDiag$ & RMST)
* **O que está na tela:** Comparativo de **Mediana KM** e **RMST($300\,\text{s}$)** nas Seeds 42 e 43, acompanhado do boxplot completo de 8 regimes (`final_mttdiag_comparison.png`):
  * `S3 Log-Only`: RMST $242{,}4\,\text{s}$ (42) / $226{,}0\,\text{s}$ (43);
  * `S3-Top`: Mediana $35{,}5 / 23{,}7\,\text{s}$, RMST $116{,}5 / 127{,}4\,\text{s}$;
  * `4a'`: RMST $194{,}2\,\text{s}$; `4c`: Mediana $20{,}54\,\text{s}$, RMST $59{,}32\,\text{s}$;
  * **`4b` PANOPTES:** Mediana **$17{,}26 / 23{,}13\,\text{s}$**, RMST **$63{,}20 / 75{,}67\,\text{s}$**.
* **Testes:** Frente ao `S3 Log-Only`, Log-Rank e Wilcoxon $p < 0{,}001$ em ambas as seeds ($\hat{A}_{12} = 0{,}803$ e $0{,}772$; significativo mesmo removendo `cpu-stress`). Frente ao `S3-Top`, a margem se estreita (Seed 42 Wilcoxon $p = 0{,}003$, Log-Rank $p = 0{,}054$, $\hat{A}_{12} = 0{,}627$; Seed 43 $p = 0{,}439$ / $0{,}319$, $\hat{A}_{12} = 0{,}517$).
* **Importante:** Não apresente mais "$-94{,}24\%$ na mediana" — esse número dependia do teto arbitrário de $300\,\text{s}$; use **RMST($300\,\text{s}$)** e mediana KM!

---

### Slide 26: Hipótese $H_{1,2}$: Acurácia ($Acc$), Ablações, `S3-Top` & `SEED=43`
* **O que está na tela:** Tabela estratificada completa e gráfico de barras de todos os 10 cenários (`final_accuracy_comparison.png`):
  * **Generalização *out-of-sample* (`SEED=43`):** `4b` manteve **$80{,}0\%$** (`[62,7; 90,5]`; McNemar $p < 0{,}001$ vs. `S3 Log` nas duas seeds; vs. `S3-Top` $p = 0{,}063$ na 42 e $p = 0{,}109$ na 43; `4c` vs. `S3-Top` $p = 0{,}031$).
  * **Complementaridade > Correlação (em falhas únicas):** `4c` (**$86{,}7\%$**) empatou com `4b` (**$83{,}3\%$**, McNemar $p = 1{,}000$) porque cada classe é resolvida por um pilar dominante.
  * **Fronteira em `network-delay` ($2000\,\text{ms}$):** $50\text{--}70\%$ vs. $20\text{--}30\%$ (`S3-Top`) é a principal vantagem real do PANOPTES e seu limite atual.

---

### Slide 27: Análise de Sobrevivência (Kaplan-Meier) & Baselines
* **O que está na tela:** Curvas de Kaplan-Meier dos 8 regimes (`kaplan_meier_survival_curve.png`) + três achados sobre os baselines:
  1. **`S3-Retest` (Seed 42):** $23{,}3\%$ vs. $20{,}0\%$ (Fisher $p = 1{,}000$, MW-U $p = 0{,}655$) — demonstra consistência entre execuções, mas não prova formal de equivalência sem teste TOST;
  2. **Ruído ambiente (`S3 Log`, Seed 43):** censura caiu de $80{,}0\%$ para $3{,}3\%$, mas **$21/30$ ($70\%$)** foram falsas atribuições prematuras por logs ambientes de `shipping`/`cart`;
  3. **Precedência no `S3-Top`:** avaliar `kubectl logs` antes de `kubectl top` explicou parte das perdas em `cpu-stress` ($3/11$ na 42; $4/10$ na 43).

---

### Slide 28: Ameaças à Validade & Limitações Explícitas
* **O que está na tela:** Quadro consolidado das 4 dimensões de validade com todas as limitações honestas da tese (K3s `v1.34.5→v1.35.5`, remoção de probes de `monitoring`, WSL2 sem *swap-limit accounting*, `S3-Top` precedência, Beyla passivo, poder limitado em $N=30$ frente ao `S3-Top`, 8 pods podados, falhas isoladas de $2000\,\text{ms}$ e 100% tracing).

---

### Slide 29: Síntese das Contribuições (1/2) & Resposta para Gestores
* **O que está na tela:** Arquitetura PANOPTES (4 camadas, `CP1`/`CP2`, `ConH1`–`ConH3`), artefato *open-source* + **7 MADRs (`ADR-0001`–`ADR-0007`)** e o quadro de **Resposta em 2 Minutos para um Gestor de Plataforma (Impacto DPROF)**.

---

### Slide 30: Síntese das Contribuições (2/2: Evidência & Maturidade)
* **O que está na tela:** Benchmark empírico honesto sob Chaos (colapso de `4a`, ganho de `self-time` em `4a'`, complementaridade em `4b`/`4c`, validação na `SEED=43`, RMST e custo em $k=5$ implantações) e OMM em 5 níveis com **evidência laboratorial inicial (L2–L4)** e validação formal programada na Fase 3 (2027).

---

### Slide 31: Produção Científica & Plano de Publicações DPROF
* **O que está na tela:** Portfólio real alinhado à Tabela do Capítulo 8:
  * **Fase 0 (Nov 2026 — Finalizados):** *Rapid Review* & *Instrumentation Levels*;
  * **Fase 1 (Dez 2026 – Jan 2027):** *PANOPTES Architecture* (*Journal of Cloud Computing*) + 2 propostas recentes;
  * **Fase 2 (Fev – Abr 2027):** *PANOPTES Empirical Benchmark* (K3d + GKE, *sampling* e falhas compostas) + 2 propostas restantes;
  * **Fase 3 (Mai – Jul 2027):** *OMM Practitioner Validation* (grupo focal, survey e 2–3 casos organizacionais).

---

### Slide 32: Roadmap de Extensões até a Defesa Final
* **O que está na tela:** 4 frentes em ordem de prioridade:
  1. **Curva de *Trace Sampling* ($10\%$ head vs. tail) & Validação Externa em GKE (Terraform);**
  2. **Validação Prática do OMM com Profissionais da Indústria** (grupo focal, survey, 2–3 organizações);
  3. **Latência Sub-Segundo ($50\text{--}300\,\text{ms}$) & Telemetria eBPF Ativa** (Beyla / Cilium + *exemplars*);
  4. **Falhas Compostas Simultâneas (`CP1`) & Autocura (OMM Nível 5)**.

---

### Slide 33: Cronograma Datado até a Defesa Final (Nov 2026 – Nov 2027)
* **O que está na tela:** Fases 0 a 4 ancoradas em datas reais: **Fase 0 concluída em Nov 2026**, convites da banca em Dez 2026, **Exame de Qualificação em meados de Jan 2027**, campanha GKE/*sampling* em Fev–Abr 2027, validação prática do OMM em Mai–Jul 2027 e **Defesa Final em Nov 2027**.

---

### Slide 34: Agradecimentos e Encerramento
* **O que está na tela:** Encerramento institucional e abertura para arguição da banca.

---

## 4. As Principais Descobertas Científicas ("O Ouro da Tese")

1. **O Viés de Duração em Cascata e a Decomposição de *Self-Time*:** Tracing inclusivo convencional (`4a`) erra $100\%$ das causas-raiz em falhas distribuídas ($0/30$). Subtrair os spans filhos ($T_{\text{self}}$) com resolução L4/L7 (`4a'`) eleva a acurácia isolada para $40{,}0\%$ ($60\%$ em `network-delay`).
2. **Complementaridade Multimodal vs. Correlação Causal + Baseline Justo (`S3-Top`):** Em falhas isoladas, a combinação de 3 detectores independentes (`4c`: $86{,}7\%$) empata com o motor `4b` ($83{,}3\%$ na Seed 42; $80{,}0\%$ fora da amostra na Seed 43). Comparando com um baseline justo (`S3-Top`: $60\text{--}67\%$), fica claro que o diferencial decisivo do PANOPTES está nas falhas silenciosas de rede/RPC ($50\text{--}70\%$ vs. $20\text{--}30\%$).
3. **Quantificação Honesta do Preço Operacional ($k=5$ Implantações):** Sem amostragem de traces, o custo real total de CPU mais que dobra ($+115{,}6\%$) por serialização OTLP *in-band*, e a RAM fixa dos backends ocupa $33{,}4\%$ de um Data Plane de $8\,\text{GiB}$ — tornando *trace sampling* e orçamento dedicado de memória requisitos arquiteturais indispensáveis.

---

## 5. Possíveis Perguntas da Banca e Como Responder

### Pergunta 1: *"Sua hipótese $H_{1,3}$ não foi plenamente aceita. Isso enfraquece a contribuição da tese?"*
* **Como responder:**
  > *"Pelo contrário, professor — consideramos esse resultado uma das descobertas mais úteis para a engenharia de plataforma (DPROF). Na primeira análise, olhávamos apenas para a CPU da pilha fora de banda em um único deploy ($9{,}5\%$) e normalizávamos a RAM por $12\,\text{GiB}$ incluindo o Control Plane com taint `NoSchedule`. Ao replicar o deploy completo $k=5$ vezes e corrigir o denominador para os $8\,\text{GiB}$ úteis do Data Plane, expusemos duas realidades práticas cruciais: a serialização OTLP a 100% dobra a CPU total ($+115{,}6\%$) e os backends exigem um piso fixo de $\sim 2{,}7\text{--}3{,}2\,\text{GiB}$ ($33{,}4\%$). Isso transforma `ConH3` em uma diretriz acionável: em clusters pequenos, amostragem de traces (que vamos medir via curva de Pareto na Fase 2) e nós dedicados de observabilidade não são opcionais."*

### Pergunta 2: *"Por que o Cenário `4c` (sem correlação entre pilares) empatou com o `4b` ($86{,}7\%$ vs. $83{,}3\%$)? Então não houve correlação causal?"*
* **Como responder:**
  > *"Exatamente — a ablação `4c` foi desenhada justamente para responder essa pergunta com rigor científico. Como o protocolo atual injeta uma falha isolada por ensaio, um único pilar especializado (Prometheus para CPU, Loki/PromQL para `pod-kill`, Tempo `self-time` para `network-delay`) basta para apontar o culpado. Por isso, revisamos toda a tese para afirmar honestamente que o ganho atual vem da **complementaridade multimodal** e da decomposição de `self-time`. Para diferenciar correlação causal cruzada (`CP1`) de detectores independentes (`4c`), incluímos campanhas com **falhas compostas simultâneas** na Fase 2 (Fev–Abr 2027)."*

### Pergunta 3: *"Com `kubectl top` (`S3-Top`) chegando a $60\text{--}67\%$, vale mesmo a pena implantar toda a pilha PANOPTES?"*
* **Como responder:**
  > *"Essa é exatamente a regra de decisão prática que entregamos a gestores de plataforma. Se um cluster pequeno sofre majoritariamente com crashes de pods e saturação de CPU, `kubectl top`, status de pods e logs centralizados já cobrem $60\text{--}67\%$ com custo mínimo. O PANOPTES se paga quando a operação precisa diagnosticar degradações silenciosas de rede e RPC entre microsserviços — onde a CLI nativa estagna em $20\text{--}30\%$ e o PANOPTES atinge $50\text{--}70\%$ — e oferece uma base extensível para eBPF ativo e latências sub-segundo."*

### Pergunta 4: *"Por que você usou Kalman se microsserviços não são sistemas lineares com matrizes de estado?"*
* **Como responder:**
  > *"Concordamos plenamente: na versão consolidada da tese deixamos explícito que Kalman (1959) é usado como **metáfora arquitetural de projeto**, e não como prova algébrica de teoria de controle. A metáfora ajuda a separar monitoramento sintomático (*known unknowns*) de observabilidade estruturada para inferir causas internas de falhas latentes (*unknown unknowns*)."*

### Pergunta 5: *"O Modelo de Maturidade (OMM) já está validado?"*
* **Como responder:**
  > *"Ainda não em campo organizacional — e assumimos isso de forma transparente. Os experimentos controlados fornecem **evidência laboratorial inicial** distinguindo os Níveis 2, 3 e 4 em capacidade diagnóstica. A validação formal do OMM junto a praticantes — via grupo focal, survey estruturado e aplicação em 2 a 3 organizações, endereçando o *Validation Gap* de Wendler (2012) — está planejada como a Fase 3 do nosso cronograma (Maio a Julho de 2027)."*

---
*Documento atualizado e sincronizado com a versão consolidada da tese e os 34 slides da apresentação de qualificação (Janeiro de 2027).*
