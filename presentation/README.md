# Apresentação de Qualificação de Doutorado (LaTeX Beamer)

Este diretório contém a apresentação de slides para o **Exame de Qualificação de Doutorado Profissional (DPROF)** de **Fagner Fernandes Candido da Silva** no Programa de Pós-Graduação Profissional em Ciência da Computação do Centro de Informática (CIn) da Universidade Federal de Pernambuco (UFPE).

**Título da Tese:** *PANOPTES: An Open-Source Reference Architecture for Observability in Kubernetes Ecosystems*  
**Orientador:** Prof. Dr. Vinícius Cardoso Garcia  
**Coorientador:** Prof. Dr. Jackson Raniel Florêncio da Silva  
**Área de Concentração:** Engenharia de Software e Linguagens de Programação  

---

## 📂 Arquivos

- `main_presentation.tex`: Código-fonte completo em LaTeX Beamer (proporção widescreen 16:9, paleta visual oficial do **Manual de Identidade Visual CIn-UFPE - Ago. 2020**).
  - **Vermelho CIn (Primária):** `#DB1E2F` (RGB: 219, 30, 47 | Pantone 1795 C)
  - **Vermelho Escuro (Secundária):** `#AF0421` (RGB: 175, 4, 33 | Pantone 200 C)
  - **Preto Institucional:** `#231F20` (RGB: 35, 31, 32 | Pantone 419 C)
  - **Cinza Claro:** `#E0E1E0` (RGB: 224, 225, 224 | Pantone 664 C)
  - **Logo Oficial:** `HC.png` (Horizontal Colorida).
- `main_presentation.pdf`: Apresentação compilada em PDF pronta para exibição.
- `compile.sh`: Script automatizado para compilar os slides utilizando a imagem Docker oficial do projeto (`texlive/texlive:TL2021-historic`).

---

## 🚀 Como Compilar

### Opção 1: Via Script Docker (Recomendado)

Na pasta `presentation`, execute:

```bash
./compile.sh
```

### Opção 2: Via Docker Diretamente

```bash
mkdir -p output
docker run --rm \
  -v "$(pwd)/..:/workdir" \
  -w /workdir/presentation \
  texlive/texlive:TL2021-historic \
  pdflatex -interaction=nonstopmode -output-directory=output main_presentation.tex
```

> Todos os arquivos auxiliares (`.aux`, `.log`, `.nav`, `.out`, `.snm`, `.toc`) são gravados exclusivamente em `presentation/output/`, mantendo o diretório raiz limpo.

### Opção 3: No VS Code (LaTeX Workshop) ou Overleaf

Abra o arquivo `main_presentation.tex` diretamente no VS Code com a extensão LaTeX Workshop (configurado com `-output-directory=output`) ou importe a pasta no Overleaf.

---

## 📑 Estrutura dos Slides (34 Frames)

1. **Slide 1**: Capa Institucional (CIn-UFPE, PPGCC, título, candidato, orientadores e data — Janeiro de 2027).
2. **Slide 2**: Agenda da Apresentação.
3. **Slides 3--8 (Seção 1)**: Contexto Cloud-Native, Metáfora Arquitetural de Kalman (1959), Mapeamento de Variáveis de Estado, Limitações Estruturais do Kubernetes Vanilla (`kubectl get`, `kubectl top`, `kubectl logs`), Ecossistema CNCF, Diferencial do PANOPTES e 8 MADRs.
4. **Slides 9--11 (Seção 2)**: Perguntas de Pesquisa (MRQ + SRQ1--SRQ4), Declaração de Tese, Objetivos (Geral + SO1--SO4) e Hipóteses Formais ($H_{1,1}$ e $H_{1,2}$ ancoradas no comparador primário `S3-Top`, `ADR-0008`, via KM/RMST/Log-Rank/Wilcoxon e McNemar exato; $H_{1,3}$ como proposição descritiva de envelope operacional em $k=5$ implantações sobre $8\,\text{GiB}$ de Data Plane).
5. **Slides 12--16 (Seção 3)**: Metodologia DSRM (Peffers et al., 2006), Três Ciclos de Hevner (2004), Protocolo PRISMA da Rapid Review ($312 \rightarrow 10$, `QA1–QA4` $\ge 3{,}0/4{,}0$, $\kappa = 0{,}81$), Posicionamento no Estado da Arte e Modelo de Maturidade OMM ($5 \times 5$, 15 QCIs, regra *stage-gate* $\min_k \lfloor C(D_k) \rfloor$, sondagem laboratorial de mecanismos técnicos em $D_1\text{--}D_3, D_5$ e validação prática na Fase 3).
6. **Slides 17--19 (Seção 4)**: A Arquitetura de Referência PANOPTES em 4 camadas (alocação nos 2 workers, 100\% tracing `batch`, Beyla passivo), Princípios de Controle (`CP1` Complementaridade Multimodal / Vínculo Causal, `CP2` Estado Unificado), Heurísticas de Contingência (`ConH1`--`ConH3`) e 8 Registros de Decisão Arquitetural (`MADR-0001` a `MADR-0008`).
7. **Slides 20--22 (Seção 5)**: Design Fatorial $2 \times 2$ estendido (comparador primário `S3-Top` `top -> logs`, ref. histórica `S3 / S3-Retest`, ablações `4a'`, `4c`, `SEED=42 & 43`, $k=5$ deploys), Testbed K3d multi-nó ($4\,000\,\text{mCPU}$ / $8\,\text{GiB}$ Data Plane, 8 pods podados), Especificação dos 6 Motores RCA e o Viés de Duração em Cascata (decomposição concorrente de *Self-Time* $T_{\text{self}}$: `4a` $0\% \rightarrow$ `4a'` $40\% \rightarrow$ `4c`/`4b` $80\text{--}87\%$).
8. **Slides 23--27 (Seção 6)**: Validação Empírica das Hipóteses:
   - $H_{1,3}$ **Tetos Out-of-Band Atendidos / Envelope Total Parcial (Descritiva)** ($k=5$ implantações com RPS do Locust e `Beyla` isolado, 100\% tracing): pilha central em $10{,}46\% \pm 5{,}35\%$ da CPU do workload ($\le 15\%$) e $20{,}03\% \pm 1{,}04\%$ ($1\,641{,}2\,\text{MiB}$) dos $8\,\text{GiB}$ do Data Plane ($\le 30\%$ nas $5/5$ implantações, isolando $+1\,093{,}8\,\text{MiB}$ do `Beyla` passivo), com contenção bimodal OTLP *in-band* elevando a CPU total `S2 - S1` em $+691{,}9\,\text{mCPU}$ ($+97{,}5\%$ bruto / $+157{,}7\%$ por RPS);
   - $H_{1,1}$ (Frente ao comparador primário `S3-Top`, redução direcional do RMST($300\,\text{s}$) de $84{,}4 \rightarrow 63{,}2\,\text{s}$ na `SEED=42` e de $93{,}3 \rightarrow 75{,}7\,\text{s}$ na `SEED=43`, Log-Rank $p = 0{,}249 / 0{,}682$, Wilcoxon $p = 0{,}084 / 0{,}885$, sem significância global a $\alpha=0{,}05$; frente à ref. histórica `S3 Log-Only`, $242{,}4 / 226{,}0\,\text{s}$ com $p < 0{,}001$ e $\hat{A}_{12} = 0{,}803 / 0{,}772$);
   - $H_{1,2}$ (Acurácia global de $83{,}3\%$ na `SEED=42` e $80{,}0\%$ na `SEED=43`, com `4c` em $86{,}7\%$, vs. $76{,}7\% / 73{,}3\%$ no comparador primário `S3-Top`, McNemar $p = 0{,}727$, e $20{,}0\text{--}26{,}7\%$ no `S3 Log-Only`, $p < 0{,}001$; paridade de $100\%$ em `pod-kill`/`cpu-stress` e ganho específico em atrasos gRPC silenciosos: $62{,}5\text{--}71{,}4\%$ vs. $0\%$ no `S3-Top`, explicitando também o acoplamento das regras do motor em HTTP `shipping`);
   - Análise de Sobrevivência de Kaplan-Meier, assimetria HTTP vs. gRPC, ruído ambiente na `SEED=43` e impacto do `ADR-0008` (`top -> logs` em cluster limpo: zero falsos positivos).
9. **Slides 28--31 (Seção 7)**: Ameaças à Validade e Limitações Explícitas, Síntese das Contribuições (1/2 com 8 MADRs e resposta prática em 2 minutos para gestores de plataforma DPROF, e 2/2) e Plano de Publicações DPROF alinhado às Fases 0--3.
10. **Slides 32--33 (Seção 8)**: Roadmap Pós-Qualificação priorizado (Curva de *Trace Sampling* + GKE via Terraform isolando `Beyla`, Falhas Compostas `CP1`, Latência Sub-Segundo + eBPF ativo, Validação Prática do OMM sob CEP/UFPE) e Cronograma Datado (Nov 2026 -- Nov 2027).
11. **Slide 34**: Conclusão, Agradecimentos e Sessão de Perguntas.
