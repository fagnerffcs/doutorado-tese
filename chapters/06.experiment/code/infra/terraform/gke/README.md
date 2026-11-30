# PANOPTES — Infraestrutura Terraform para Validação Externa no GKE (Fase 2)

Este módulo Terraform provisiona o testbed gerenciado no **Google Kubernetes Engine (GKE Standard)** planejado na **Fase 2 (Fev–Abr 2027)** do cronograma de doutorado (Capítulo 8), permitindo validar externamente a arquitetura **PANOPTES** em nuvem pública com:

* **Isolamento de rede limpo (VPC dedicada):** VPC e sub-rede nativas (`VPC_NATIVE`) com faixas secundárias para Pods e Services, Cloud Router + Cloud NAT (nós privados sem IP público) e regra de firewall explícita para *admission webhooks* (`8443`, `9443`, `10250`, `10255`) exigidos por `cert-manager`, OpenTelemetry Operator, Chaos Mesh e Prometheus Operator.
* **Higiene experimental de observabilidade ($H_{1,3}$):** por padrão (`disable_gcp_managed_observability = true`), desativa o Cloud Logging, o Cloud Monitoring e o Google Cloud Managed Service for Prometheus nativos do GKE para impedir que agentes da nuvem contaminem as medições de CPU e RAM entre o Vanilla (S1) e o PANOPTES (S2).
* **Compatibilidade com Chaos Mesh e eBPF (Beyla/Cilium):** usa **GKE Standard** (não Autopilot) com imagem **`UBUNTU_CONTAINERD`** e *auto-upgrade* desativado (evitando deriva de versão no meio da campanha experimental).
* **Alternância controlada de CNI:** a variável `enable_dataplane_v2` permite comparar o CNI VPC-native padrão (`false`, paridade com `tc-netem` do K3d) contra o **GKE Dataplane V2 / Cilium eBPF** (`true`).
* **Topologias co-alocada vs. dedicada:** `enable_dedicated_observability_pool` permite testar tanto a co-alocação (paridade com o testbed K3d) quanto o isolamento dos backends de armazenamento (Prometheus, Loki, Tempo) em um *node pool* dedicado (`panoptes.io/role=observability`), conforme recomendação do Capítulo 7/8.

---

## 📂 Estrutura dos Arquivos

| Arquivo | Função |
| :--- | :--- |
| `versions.tf` | Restrições de versão do Terraform (`>= 1.6.0`), providers `google` e `local`, e template opcional de backend GCS. |
| `providers.tf` | Configuração do provider GCP e `default_labels` FinOps para rastreamento de custos por campanha. |
| `variables.tf` | Parâmetros validados do cluster, rede, CNI, pools de nós, higiene de telemetria e política de *trace sampling*. |
| `apis.tf` | Habilitação idempotente das APIs GCP (`compute`, `container`, `iam`, `logging`, `monitoring`). |
| `network.tf` | VPC dedicada, sub-rede com secondary ranges, Cloud Router/NAT e firewall de webhooks do control plane. |
| `iam.tf` | Service Account de menor privilégio para os nós worker do GKE. |
| `gke.tf` | Cluster GKE Standard zonal + `workload-pool` + `observability-pool` opcional (com taint `NoSchedule`). |
| `outputs.tf` | Outputs operacionais e geração automática de `generated/gke-ansible-vars.yml`. |
| `terraform.tfvars.example` | Exemplo comentado com 3 perfis experimentais prontos (Paridade K3d, Pool Dedicado, Dataplane V2). |
| `scripts/gke-bootstrap.sh` | Configura o `~/.kube/config` via outputs do Terraform e valida nós, `standard-rwo` e `metrics-server`. |

---

## 🔧 Pré-requisitos

1. **Google Cloud CLI (`gcloud`)** e plugin de autenticação GKE:
   ```bash
   gcloud auth login
   gcloud auth application-default login
   gcloud components install gke-gcloud-auth-plugin
   ```
2. **Terraform `>= 1.6.0`**, `kubectl`, `helm` e `ansible-playbook`.
3. Um projeto GCP com faturamento ativo (recomendado configurar um *Budget Alert* de segurança, ex.: US$ 20).

---

## 🚀 Passo a Passo de Execução

### 1. Configurar variáveis locais

```bash
cd chapters/06.experiment/code/infra/terraform/gke
cp terraform.tfvars.example terraform.tfvars
```

Edite `terraform.tfvars` informando:
* `project_id`: seu ID de projeto no GCP;
* `master_authorized_cidr_blocks`: seu IP público atual (`curl -s ifconfig.me`) com `/32`;
* o perfil experimental desejado (**Perfil A** Paridade K3d, **Perfil B** Pool Dedicado de Observabilidade ou **Perfil C** Dataplane V2 / Cilium).

### 2. Provisionar o cluster GKE

```bash
terraform init
terraform fmt -check
terraform validate
terraform plan -out=tfplan
terraform apply tfplan
```

### 3. Configurar `kubeconfig` e validar o cluster

```bash
chmod +x scripts/gke-bootstrap.sh
./scripts/gke-bootstrap.sh
```

### 4. Implantar Vanilla (S1) ou PANOPTES (S2) no GKE via Ansible

Os playbooks `deploy-vanilla.yml` e `deploy-panoptes.yml` já estão parametrizados mantendo **100% de compatibilidade padrão com o K3d**. Ao passar o arquivo gerado automaticamente pelo Terraform (`generated/gke-ansible-vars.yml`), eles aplicam automaticamente o socket `/run/containerd/containerd.sock`, o StorageClass `standard-rwo`, os seletores/tolerations do pool dedicado (se habilitado), a política de *trace sampling* (`none`, `head_10pct` ou `tail_latency_error`) e preservam os *probes* de saúde:

```bash
cd chapters/06.experiment/code/infra/ansible

# Cenário 1 / 3 (Vanilla GKE Baseline)
ansible-playbook deploy-vanilla.yml \
  -e @../terraform/gke/generated/gke-ansible-vars.yml

# Cenário 2 / 4 (PANOPTES no GKE — usa a política de sampling definida no Terraform)
ansible-playbook deploy-panoptes.yml \
  -e @../terraform/gke/generated/gke-ansible-vars.yml
```

Depois do deploy do PANOPTES, abra túneis seguros via `kubectl port-forward` para executar os mesmos scripts Python de RCA sem expor LoadBalancers públicos:

```bash
kubectl port-forward -n monitoring svc/prometheus-operated 9090:9090 &
kubectl port-forward -n monitoring svc/loki 3100:3100 &
kubectl port-forward -n monitoring svc/tempo 3200:3200 &
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80 &
```

### 5. Replicações independentes ($k = 5$, `ADR-0003`) e destruição limpa

Com `deletion_protection = false`, cada replicação independente de overhead (S1 vs. S2) pode ser reconstruída do zero sem estado residual:

```bash
terraform destroy -auto-approve
terraform apply -auto-approve -var="environment=replication-2"
```

---

## 💰 Estimativa de Custo (Região `us-central1`, Cluster Zonal)

> *Valores aproximados de referência on-demand (sem Spot VMs) para planejamento de campanha:*

| Componente | Perfil A (2× `e2-standard-2`) | Perfil B (2× `e2-standard-4` + 1× `e2-standard-2`) |
| :--- | :---: | :---: |
| Control Plane GKE (1º cluster zonal no Free Tier GCP) | **US$ 0,00 / h** *(1 cluster grátis/conta)* | **US$ 0,00 / h** *(ou US$ 0,10/h adicional)* |
| VMs dos Worker Nodes (`on-demand`) | ~US$ 0,134 / h | ~US$ 0,335 / h |
| Discos `pd-balanced` + Cloud NAT (baixo tráfego) | ~US$ 0,05 / h | ~US$ 0,06 / h |
| **Total estimado por hora de experimento** | **~US$ 0,18 / h** | **~US$ 0,40 / h** |

* Uma janela experimental de **4 horas** no Perfil A custa **menos de US$ 1,00**, desde que `terraform destroy` seja executado ao final da sessão.
* Para ensaios de desenvolvimento (*dry-run*), ativar `use_spot_vms = true` reduz o custo de computação em ~60–70% (desative sempre antes das coletas oficiais).
