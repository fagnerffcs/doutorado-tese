# Roteiro Operacional Completo: Provisionamento GKE & Execução do Experimento PANOPTES (Fase 2)

Este guia passo a passo cobre desde a preparação inicial da conta GCP até a coleta dos dados experimentais (Cenários 1, 2, 3, 3-Top e 4a'--4c), a curva de *trace sampling* e a destruição segura do cluster sem deixar recursos faturáveis órfãos.

---

## 1. Onde os dados ficam salvos? (Local vs. GKE)

| Tipo de Dado | Onde fica salvo? | Sobrevive ao `terraform destroy`? |
| :--- | :--- | :---: |
| **Datasets experimentais (`*.csv` e `*.jsonl` de auditoria)** | **Localmente na sua máquina (WSL2/Linux)**, no diretório atual (`pwd`) de onde você executa os scripts Python (recomendado: `chapters/06.experiment/data/gke/`). | **Sim (100% local)** |
| **Telemetria operacional bruta** (séries Prometheus, chunks Loki, PVC `10 GiB` do Tempo) | **Temporariamente no cluster GKE** durante a janela do experimento. | **Não** *(apagada para evitar custo ocioso)* |
| **Estado do Terraform (`terraform.tfstate`)** | **Localmente** em `chapters/06.experiment/code/infra/terraform/gke/` (ou em bucket GCS se descomentar `backend "gcs"`). | **Sim** |

**Por que isso funciona tão bem?**
Todos os scripts Python (`run-scenario1-baseline.py` até `run-scenario4-optimized-trials.py`) rodam **fora do cluster (*out-of-band*)** na sua estação de trabalho, consultando o GKE via `~/.kube/config`. Além disso, os scripts do Cenário 4 (`4b`, `4a'`, `4c`) já abrem e gerenciam **automaticamente** os túneis `kubectl port-forward` para Tempo (`3200`), Loki (`3100`) e Prometheus (`9090`), gravando os arquivos `.csv` e `.jsonl` diretamente no seu disco local a cada ensaio (`f.flush()`).

---

## 2. Etapa 0 — Pré-requisitos (Execução Única)

### 2.1. Ferramentas na sua estação (WSL2/Linux)
Garanta que você tenha instalados:
* `gcloud` + `gke-gcloud-auth-plugin`
* `terraform >= 1.6.0` *(ou use a imagem Docker `hashicorp/terraform:1.9`)*
* `kubectl`, `helm`, `ansible-playbook` e `python3`

### 2.2. Autenticação e proteção financeira no GCP
1. Crie um projeto dedicado no Console do GCP (ex.: `panoptes-phd-exp`) com faturamento ativo.
2. Em **Billing → Budgets & alerts**, crie um alerta preventivo (ex.: **US$ 20** com avisos em 50%, 80% e 100%).
3. Autentique o CLI e o Terraform (ADC):
   ```bash
   gcloud auth login
   gcloud auth application-default login
   gcloud config set project SEU_PROJECT_ID
   gcloud components install gke-gcloud-auth-plugin
   ```

---

## 3. Etapa 1 — Provisionar o Cluster GKE com Terraform

### 3.1. Configurar `terraform.tfvars`
```bash
cd "/mnt/e/CIN - UFPE/Doutorado/doutorado-tese/chapters/06.experiment/code/infra/terraform/gke"
cp terraform.tfvars.example terraform.tfvars
```

Descubra seu IP público atual para liberar apenas sua estação no API Server do GKE:
```bash
curl -s ifconfig.me
```

Edite `terraform.tfvars` definindo:
* `project_id` = seu projeto GCP;
* `master_authorized_cidr_blocks` = `["SEU_IP/32"]`;
* **Perfil experimental:**
  * **Perfil A (Paridade K3d):** `workload_node_count = 2`, `workload_machine_type = "e2-standard-2"`, `enable_dedicated_observability_pool = false`, `enable_dataplane_v2 = false`, `trace_sampling_policy = "none"`.
  * **Perfil B (Pool Dedicado + App sem poda + Sampling):** `workload_machine_type = "e2-standard-4"`, `enable_dedicated_observability_pool = true`, `observability_machine_type = "e2-standard-2"`, `trace_sampling_policy = "head_10pct"` (ou `"tail_latency_error"`).
  * **Perfil C (Cloud CNI Dataplane V2 / Cilium eBPF):** `enable_dataplane_v2 = true`.

### 3.2. Aplicar a infraestrutura (~6 a 10 minutos)
```bash
terraform init
terraform fmt -check
terraform validate
terraform plan -out=tfplan
terraform apply tfplan
```

### 3.3. Conectar o `kubectl` e validar o cluster
```bash
./scripts/gke-bootstrap.sh
```
Verifique na saída que:
1. Todos os nós estão `Ready` com a imagem Ubuntu (`UBUNTU_CONTAINERD`) e label `panoptes.io/role=...`;
2. O StorageClass `standard-rwo` existe;
3. `kubectl top nodes` retorna métricas de CPU e RAM (`metrics-server` ativo).

---

## 4. Etapa 2 — Executar os Baselines Vanilla (Cenários 1, 3 e 3-Top)

Defina atalhos de diretório no terminal para garantir que **todos os resultados sejam gravados localmente** em `chapters/06.experiment/data/gke/`:

```bash
export REPO_ROOT="/mnt/e/CIN - UFPE/Doutorado/doutorado-tese"
export ANSIBLE_DIR="${REPO_ROOT}/chapters/06.experiment/code/infra/ansible"
export PYTHON_DIR="${REPO_ROOT}/chapters/06.experiment/code/python"
export GKE_VARS="${REPO_ROOT}/chapters/06.experiment/code/infra/terraform/gke/generated/gke-ansible-vars.yml"
export DATA_DIR="${REPO_ROOT}/chapters/06.experiment/data/gke/profile_a_none"

mkdir -p "${DATA_DIR}"
```

### 4.1. Implantar o ambiente Vanilla (sem agentes PANOPTES)
```bash
cd "${ANSIBLE_DIR}"
ansible-playbook deploy-vanilla.yml -e @"${GKE_VARS}"
```

*(Opcional — somente se quiser paridade exata de pods com o K3d `ADR-0005`; pule este bloco no Perfil B para testar o Astronomy Shop completo sem poda!)*:
```bash
for dep in opensearch agent chatbot mcp fraud-detection accounting telemetry-docs opamp-server; do
  kubectl scale deployment/"${dep}" -n otel-demo --replicas=0 2>/dev/null || true
  kubectl scale statefulset/"${dep}" -n otel-demo --replicas=0 2>/dev/null || true
done
```

### 4.2. Coletar Cenário 1 (Baseline de Recursos — ~8 min)
```bash
echo "Aguardando 60s de estabilizacao..." && sleep 60
cd "${DATA_DIR}"
python3 "${PYTHON_DIR}/run-scenario1-baseline.py"
# Saida local: ${DATA_DIR}/scenario1_workload_baseline.csv
```

### 4.3. Coletar Cenário 3 (Log-Only) e Cenário 3-Top (`kubectl top + get + logs`)
```bash
cd "${DATA_DIR}"
python3 "${PYTHON_DIR}/run-scenario3-trials.py" --seed 42
python3 "${PYTHON_DIR}/run-scenario3-kubectl-top-trials.py" --seed 42
python3 "${PYTHON_DIR}/run-scenario3-kubectl-top-trials.py" --seed 43
# Saidas locais:
#   scenario3_vanilla_trials.csv
#   scenario3_kubectl_top_trials.csv
#   scenario3_kubectl_top_trials_seed43.csv
```

---

## 5. Etapa 3 — Implantar PANOPTES e Executar Cenários 2 e 4 (4b, 4a', 4c)

> **Boas práticas de validade interna:** para medição oficial de overhead ($H_{1,3}$, `ADR-0003`), o ideal é recriar o cluster limpo (`Etapa 7` → `Etapa 1`) entre S1 e S2. Para a campanha diagnóstica (Cenário 4), você pode limpar apenas `otel-demo` e `chaos-mesh` antes de instalar o PANOPTES:
> ```bash
> helm uninstall telemetry-shop -n otel-demo 2>/dev/null || true
> helm uninstall chaos-mesh -n chaos-mesh 2>/dev/null || true
> ```

### 5.1. Implantar a pilha PANOPTES no GKE
```bash
cd "${ANSIBLE_DIR}"
ansible-playbook deploy-panoptes.yml -e @"${GKE_VARS}"
```

Verifique se todos os pods subiram saudáveis:
```bash
kubectl get pods -n monitoring -o wide
kubectl get pods -n otel-demo
kubectl get pods -n chaos-mesh
```

*(Opcional — para inspecionar dashboards do Grafana no navegador local em `http://localhost:3000`, abra em outro terminal:)*
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80
```
*(Não abra `port-forward` manual nas portas `3200`, `3100` ou `9090`: os scripts do Cenário 4 gerenciam essas três portas automaticamente!)*

### 5.2. Coletar Cenário 2 (Overhead Steady-State — ~8 min)
```bash
echo "Aguardando 60s de estabilizacao..." && sleep 60
cd "${DATA_DIR}"
python3 "${PYTHON_DIR}/run-scenario2-overhead.py"
# Saida local: ${DATA_DIR}/scenario2_overhead_panoptes.csv
```

### 5.3. Coletar Cenário 4b (PANOPTES Multimodal) e Ablações (4a', 4c)
```bash
cd "${DATA_DIR}"
python3 "${PYTHON_DIR}/run-scenario4-optimized-trials.py" --seed 42
python3 "${PYTHON_DIR}/run-scenario4-optimized-trials.py" --seed 43

# Ablacoes opcionais na SEED=42:
python3 "${PYTHON_DIR}/run-scenario4a-selftime-trials.py"
python3 "${PYTHON_DIR}/run-scenario4c-uncorrelated-trials.py"
```

Saídas salvas localmente em `${DATA_DIR}`:
* `scenario4b_optimized_trials.csv` + `scenario4b_evidence_audit.jsonl`
* `scenario4b_optimized_trials_seed43.csv` + `scenario4b_evidence_audit_seed43.jsonl`
* `scenario4a_selftime_trials.csv` + `scenario4c_uncorrelated_trials.csv`

---

## 6. Etapa 4 — Curva de *Trace Sampling* (Pareto CPU vs. Recall em `network-delay`)

Para medir o trade-off da Fase 2 sem precisar destruir o cluster entre políticas de amostragem:

1. Altere `trace_sampling_policy` em `terraform.tfvars` para `"head_10pct"` e rode `terraform apply -auto-approve` (atualiza apenas o arquivo local `generated/gke-ansible-vars.yml` e a label do cluster, em segundos!).
2. Reaplique o playbook (injeta `OTEL_TRACES_SAMPLER=parentbased_traceidratio` a `0.10` diretamente nos SDKs dos pods do `otel-demo` para cortar a serialização OTLP *in-band*, mantendo `batch` no `panoptes-collector` sem dupla amostragem):
   ```bash
   cd "${ANSIBLE_DIR}"
   ansible-playbook deploy-panoptes.yml -e @"${GKE_VARS}"
   kubectl rollout status deployment/panoptes-collector-collector -n monitoring --timeout=120s
   kubectl get deployment frontend -n otel-demo -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="OTEL_TRACES_SAMPLER")]}'; echo
   ```
3. Crie nova subpasta local e colete S2 + S4b:
   ```bash
   export DATA_DIR="${REPO_ROOT}/chapters/06.experiment/data/gke/sampling_head10"
   mkdir -p "${DATA_DIR}" && cd "${DATA_DIR}"
   sleep 60
   python3 "${PYTHON_DIR}/run-scenario2-overhead.py"
   python3 "${PYTHON_DIR}/run-scenario4-optimized-trials.py" --seed 42
   ```
4. Repita com `trace_sampling_policy = "tail_latency_error"` salvando em `chapters/06.experiment/data/gke/sampling_tail/` (o playbook restaura automaticamente `parentbased_always_on` nos SDKs da aplicação e ativa `tail_sampling` no `panoptes-collector`).

---

## 7. Etapa 5 — Encerramento Seguro e Destruição do Cluster (OBRIGATÓRIO!)

> **CUIDADO IMPORTANTE COM DISCOS ÓRFÃOS NO GCP:** PVCs criados dinamicamente pelo Kubernetes (como o disco `standard-rwo` de `10 GiB` do Grafana Tempo) **não ficam no estado do Terraform**. Sempre apague os namespaces/PVCs **antes** de rodar `terraform destroy` para garantir custo zero após o experimento!

```bash
# 1. Remove PVCs e servicos do Kubernetes (evita discos PD orfaos no GCP)
kubectl delete namespace monitoring otel-demo chaos-mesh --wait=true --timeout=180s || true

# 2. Destroi toda a infraestrutura GCP (GKE, node pools, NAT, VPC, SA)
cd "${REPO_ROOT}/chapters/06.experiment/code/infra/terraform/gke"
terraform destroy -auto-approve

# 3. Verificacao final de custo zero (ambos devem retornar vazios)
gcloud container clusters list
gcloud compute disks list
```

---

## 8. Etapa 6 — Backup e Análise Local (K3d vs. GKE)

Como todos os CSVs e JSONLs já foram gravados em `chapters/06.experiment/data/gke/`:
1. *(Opcional)* Faça backup em um bucket GCS se desejar redundância em nuvem:
   ```bash
   gsutil -m cp -r "${REPO_ROOT}/chapters/06.experiment/data/gke" gs://SEU-BUCKET-BACKUP/panoptes/
   ```
2. Execute os scripts estatísticos localmente sobre os novos arquivos (ex.: `analyze-overhead-replications.py` e `compute_all_stats.py`) e versione os resultados consolidados no GitHub.
