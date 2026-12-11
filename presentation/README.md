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
3. **Slides 3--8 (Seção 1)**: Contexto Cloud-Native, Metáfora Arquitetural de Kalman (1959), Mapeamento de Variáveis de Estado, Limitações do Kubernetes Vanilla (`S3 Log-Only` $20\text{--}27\%$ vs. `S3-Top` $60\text{--}67\%$ e gargalo de $20\text{--}30\%$ em `network-delay`), Ecossistema CNCF e Missão do PANOPTES.
4. **Slides 9--11 (Seção 2)**: Perguntas de Pesquisa (MRQ + SRQ1--SRQ4), Objetivos (Geral + SO1--SO4) e Hipóteses Formais ($H_{1,1}$ via KM/RMST/Log-Rank + Wilcoxon pareado, $H_{1,2}$ via McNemar exato + IC Wilson, $H_{1,3}$ em $k=5$ implantações sob 3 perspectivas e $8\,\text{GiB}$ de Data Plane).
5. **Slides 12--16 (Seção 3)**: Metodologia DSRM (Peffers et al., 2006), Três Ciclos de Hevner (2004), Protocolo PRISMA da Rapid Review ($312 \rightarrow 10$, `QA1–QA4` $\ge 3{,}0/4{,}0$, $\kappa = 0{,}81$), Lacuna de Validação (Wendler, 2012) e Modelo de Maturidade OMM ($5 \times 5$, $D_1$--$D_5$, regra *stage-gate* $\min_k \lfloor C(D_k) \rfloor$, evidência laboratorial inicial L2--L4 e validação prática na Fase 3).
6. **Slides 17--19 (Seção 4)**: A Arquitetura de Referência PANOPTES em 4 camadas (alocação nos 2 workers, 100\% tracing `batch`, Beyla passivo), Princípios de Controle (`CP1` Complementaridade Multimodal / Vínculo Causal, `CP2` Estado Unificado), Heurísticas de Contingência (`ConH1`--`ConH3`) e 7 Registros de Decisão Arquitetural (`MADR-0001` a `MADR-0007`).
7. **Slides 20--22 (Seção 5)**: Design Fatorial $2 \times 2$ estendido (`S3-Retest`, `S3-Top`, `4a'`, `4c`, `SEED=42 & 43`, $k=5$ deploys), Testbed K3d multi-nó ($4\,000\,\text{mCPU}$ / $8\,\text{GiB}$ Data Plane, 8 pods podados), Protocolo Chaos Mesh e o Viés de Duração em Cascata (decomposição de *Self-Time* $T_{\text{self}}$: `4a` $0\% \rightarrow$ `4a'` $40\% \rightarrow$ `4c`/`4b` $80\text{--}87\%$).
8. **Slides 23--27 (Seção 6)**: Validação Empírica das Hipóteses:
   - $H_{1,3}$ **Parcialmente Suportada** ($k=5$ implantações, 100\% tracing): CPU da pilha em $14{,}48\% \pm 5{,}99\%$ do workload ($24{,}20\%$ do baseline S1), custo total `S2 - S1` de $+1\,058{,}9\,\text{mCPU}$ ($+115{,}6\%$) e RAM fixa da pilha em $33{,}39\% \pm 1{,}57\%$ ($2\,734{,}9\,\text{MiB}$) dos $8\,\text{GiB}$ do Data Plane (exigindo *trace sampling* ou nós dedicados);
   - $H_{1,1}$ (RMST($300\,\text{s}$) reduzido de $242{,}4\,\text{s}$ para $63{,}2\,\text{s}$ na `SEED=42` e de $226{,}0\,\text{s}$ para $75{,}7\,\text{s}$ na `SEED=43`, KM Mediana $17{,}26\,\text{s}$ / $23{,}13\,\text{s}$, Log-Rank e Wilcoxon $p < 0{,}001$, $\hat{A}_{12} = 0{,}803$ e $0{,}772$ vs. `S3 Log-Only`; margem estreitada frente ao `S3-Top`);
   - $H_{1,2}$ (Acurácia de $83{,}3\%$ na `SEED=42` e $80{,}0\%$ fora da amostra na `SEED=43`, com `4c` em $86{,}7\%$, vs. $20{,}0\text{--}26{,}7\%$ no `S3 Log-Only`, $60{,}0\text{--}66{,}7\%$ no `S3-Top`, $0{,}0\%$ no `4a` e $40{,}0\%$ no `4a'`; ganho em falha única dirigido por complementaridade multimodal e fronteira atual em `network-delay` de $50\text{--}70\%$ vs. $20\text{--}30\%$);
   - Análise de Sobrevivência de Kaplan-Meier, consistência de `S3-Retest` (Fisher $p = 1{,}000$), ruído ambiente na `SEED=43` e precedência de regras no `S3-Top`.
9. **Slides 28--31 (Seção 7)**: Ameaças à Validade e Limitações Explícitas, Síntese das Contribuições (1/2 com resposta prática em 2 minutos para gestores de plataforma DPROF, e 2/2) e Plano de Publicações DPROF alinhado às Fases 0--3.
10. **Slides 32--33 (Seção 8)**: Roadmap Pós-Qualificação priorizado (Curva de *Trace Sampling* + GKE via Terraform, Validação Prática do OMM com indústria, Latência Sub-Segundo + eBPF ativo, Falhas Compostas `CP1` + Autocura Nível 5) e Cronograma Datado (Nov 2026 -- Nov 2027).
11. **Slide 34**: Conclusão, Agradecimentos e Sessão de Perguntas.
