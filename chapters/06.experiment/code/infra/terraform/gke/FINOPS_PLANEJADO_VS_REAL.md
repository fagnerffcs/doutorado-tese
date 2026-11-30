# Projeção FinOps GKE (Fase 2): Planejado × Real

Este documento estabelece a **linha de base financeira planejada** para a campanha de validade externa do **PANOPTES** no Google Kubernetes Engine (**GKE Standard**, região padrão `us-central1`) e o protocolo de rastreamento do **gasto real** via labels FinOps do Terraform (`providers.tf`).

---

## 1. Premissas de Tarifas GCP e Duração Empírica

### 1.1. Tarifas Unitárias de Referência (`us-central1` — Iowa vs. `southamerica-east1` — São Paulo)

| Recurso GCP | Tarifa `us-central1` (Recomendada) | Tarifa `southamerica-east1` (SP) | Observação |
| :--- | :---: | :---: | :--- |
| **GKE Control Plane (zonal)** | **US$ 0,00 / h** *(Free Tier)* / US$ 0,10 / h | **US$ 0,00 / h** *(Free Tier)* / US$ 0,10 / h | Crédito mensal gratuito de US$ 74,40 cobre 1 cluster zonal/conta. |
| **VM `e2-standard-2`** *(2 vCPU, 8 GiB)* | **US$ 0,0670 / h** | ~US$ 0,1064 / h | Perfil A (2× nós = US$ 0,1340/h) e Pool Observabilidade. |
| **VM `e2-standard-4`** *(4 vCPU, 16 GiB)* | **US$ 0,1340 / h** | ~US$ 0,2127 / h | Perfil B (workload completo sem poda `ADR-0005`). |
| **Disco `pd-balanced`** | **US$ 0,10 / GiB-mês** *(US$ 0,000137/GiB-h)* | US$ 0,15 / GiB-mês | 50 GiB por nó + 10 GiB PVC do Grafana Tempo. |
| **Cloud NAT (Gateway + IP)** | **US$ 0,0014 / VM-h + ~US$ 0,010 / h** | Igual | Ativo apenas com `enable_private_nodes = true`. |
| **Cloud NAT (Dados)** | **US$ 0,045 / GiB** | US$ 0,045 / GiB | ~5 GiB de pull de imagens Docker/Helm por cluster criado (~US$ 0,225/build). |
| **Egress Internet (`port-forward`)** | ~US$ 0,12 / GiB | ~US$ 0,15 / GiB | Tráfego JSON/PromQL/TraceQL muito baixo (< 0,5 GiB/bloco). |

### 1.2. Custo Horário Consolidado por Perfil (`us-central1`)

| Perfil Terraform | Composição | Custo/Hora *(com Free Tier)* | Custo/Hora *(sem Free Tier)* |
| :--- | :--- | :---: | :---: |
| **Perfil A (Paridade K3d)** | 2× `e2-standard-2` + 110 GiB `pd-balanced` + NAT | **US$ 0,1619 / h** | US$ 0,2619 / h |
| **Perfil B (Pool Dedicado)** | 2× `e2-standard-4` + 1× `e2-standard-2` + 160 GiB + NAT | **US$ 0,3712 / h** | US$ 0,4712 / h |

### 1.3. Durações Empíricas Medidas no Testbed K3d (`chapters/06.experiment/data/wsl/`)
Os tempos planejados derivam diretamente das execuções reais já realizadas no K3d, acrescidos do tempo de provisionamento/destruição do GKE (~10 min de nós ativos por ciclo `apply`+`destroy`) e deploy Ansible/Helm (~6–10 min):
* `S1` (30 amostras a 16 s): `7,8 min` medidos → ~`25 min` (`0,42 h`) por implantação completa;
* `S2` (30 amostras a 16 s): `8,0 min` medidos → ~`30 min` (`0,50 h`) por implantação completa;
* `S3 Log-Only` (30 ensaios): até `128,5 min` (`2,14 h` sob 80% de censura em 300 s);
* `S3-Top` (30 ensaios): `36,7 min` (`SEED=42`) e `50,4 min` (`SEED=43`);
* `S4a'` (`self-time` isolado): `74,0 min`; `S4c` (3 pilares s/ corr.): `35,8 min`;
* `S4b` (PANOPTES): `40,7 min` (`SEED=42`) e `31,6 min` (`SEED=43`).

---

## 2. Projeção Bloco a Bloco & Planilha Planejado × Real (`us-central1`)

> *Use a coluna **`Label GCP`** ao rodar `terraform apply -var="environment=<label>"` para conseguir filtrar exatamente o custo real de cada bloco no console de faturamento do GCP.*

| Bloco | Escopo Experimental | Perfil | Label GCP (`environment`) | Builds Limpos | Tempo Plan. (h) | **Plan. Free Tier (US$)** | **Plan. s/ Free Tier (US$)** | Tempo Real (h) | **Custo Real (US$)** | **Desvio (%)** |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **B1** | Overhead $k=5$ (5× S1 + 5× S2, `ADR-0003`) | A | `b1-overhead-k5` | 10 | 4,6 | **3,02** | 3,48 | — | — | — |
| **B2** | Baselines Vanilla (`S3 Log` + `S3-Top`, Seeds 42 & 43) | A | `b2-vanilla` | 1 | 5,8 | **1,20** | 1,78 | — | — | — |
| **B3** | PANOPTES `4b` + Ablações `4a'`/`4c` (Seeds 42 & 43) | A | `b3-panoptes-4b` | 1 | 3,4 | **0,87** | 1,21 | — | — | — |
| **B4** | Curva *Trace Sampling* (`head_10pct` + `tail_latency_error`) | A | `b4-sampling` | 0 *(reúsa B3)* | 3,0 | **0,56** | 0,86 | — | — | — |
| **B5** | Pool Dedicado + *Astronomy Shop* sem poda (`ADR-0005`) | B | `b5-dedicated` | 1 | 2,5 | **1,21** | 1,46 | — | — | — |
| **B6** | Cloud CNI Dataplane V2 (Cilium eBPF) + Beyla ativo | A | `b6-cilium-ebpf` | 1 | 2,0 | **0,61** | 0,81 | — | — | — |
| **B7** | Falhas Compostas Simultâneas (`CP1` vs. `4c`) | A | `b7-compound` | 1 | 2,0 | **0,61** | 0,81 | — | — | — |
| **Subtotal** | **Campanha Fase 2 Completa (líquido)** | — | — | **15** | **23,3** | **US$ 8,08** | **US$ 10,41** | — | — | — |
| **B8** | Margem de segurança (+30% debug, *dry-runs*, *retries*) | A/B | `b8-debug` | ~4 | 7,0 | **US$ 2,42** | **US$ 3,12** | — | — | — |
| **TOTAL** | **Orçamento Planejado Completo (`us-central1`)** | — | — | **~19** | **30,3** | **US$ 10,50** | **US$ 13,53** | — | — | — |

### Comparativo Rápido de Cenários de Orçamento

| Pacote de Execução | Horas Totais | `us-central1` (Free Tier) | `us-central1` (s/ Free Tier) | `southamerica-east1` (SP, Free Tier) |
| :--- | :---: | :---: | :---: | :---: |
| **Pacote Essencial (B1–B4)** *(c/ +30% margem)* | 21,8 h | **~US$ 7,34** | ~US$ 9,53 | ~US$ 11,00 |
| **Fase 2 Completa (B1–B7)** *(líquido)* | 23,3 h | **~US$ 8,08** | ~US$ 10,41 | ~US$ 12,10 |
| **Fase 2 Completa (B1–B7)** *(c/ +30% margem)* | 30,3 h | **~US$ 10,50** | ~US$ 13,53 | ~US$ 15,75 |

---

## 3. Como Medir o Gasto Real no GCP para Comparar com o Planejado

O nosso [providers.tf](providers.tf) aplica automaticamente `default_labels` (`project = "panoptes"` e `environment = var.environment`) em todos os recursos faturáveis provisionados pelo Terraform.

1. **Ao iniciar cada bloco**, passe a label correspondente:
   ```bash
   terraform apply -var="environment=b1-overhead-k5"
   ```
2. **Anote o horário de início (`apply`) e fim (`destroy`)** no arquivo [finops_planned_vs_actual.csv](finops_planned_vs_actual.csv).
3. **Consulte o gasto real (após ~24h de fechamento no GCP Billing):**
   * Acesse **Google Cloud Console → Billing → Reports**;
   * Em **Filters → Labels**, filtre `project:panoptes`;
   * Em **Group by**, selecione **Label → `environment`** (ou **SKU** para separar Compute vs. Disk vs. Cloud NAT);
   * Transfira o valor líquido faturado (coluna *Subtotal* ou *Cost after credits*) para a coluna `actual_usd` do arquivo [finops_planned_vs_actual.csv](finops_planned_vs_actual.csv).

---

## 4. Principais Fatores de Risco de Desvio (Planejado × Real)

1. **Cluster esquecido ligado ocioso (Maior risco):** deixar o Perfil B ligado por 7 dias ociosos custa **~US$ 62,36** (quase 6× o orçamento de toda a tese!). **Mitigação:** rodar sempre a Etapa 5 do `ROTEIRO_EXECUCAO_GKE.md` ao encerrar o dia + configurar *Budget Alert* de US$ 20.
2. **Processamento de dados no Cloud NAT durante $k=5$ (`B1`):** recriar o cluster 10 vezes puxando ~5 GiB de imagens por build gera **~US$ 2,25** só em taxa de NAT (mais caro que as próprias VMs das 4,6 h!). **Otimização opcional:** se quiser reduzir esse componente, usar `enable_private_nodes = false` durante o bloco `B1` economiza ~US$ 2,25–3,40 no total (mantendo `master_authorized_cidr_blocks` restrito ao seu IP).
3. **Discos Persistent Disk órfãos (Tempo PVC `10 GiB`):** apagar o namespace `monitoring` **antes** do `terraform destroy` evita cobranças contínuas de US$ 1,00/mês por disco esquecido.
4. **Escolha de região:** rodar em `us-central1` economiza **~35–50%** em comparação a `southamerica-east1` (São Paulo), sem impacto na validade experimental interna.
