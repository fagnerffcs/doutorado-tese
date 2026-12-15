#!/usr/bin/env bash
# ==============================================================================
# Campanha confirmatória (ADR-0009): seeds 44..58, um cluster K3d LIMPO por seed.
#
# Por seed: (1) destrói qualquer cluster anterior, (2) cria 3 nós (1 server + 2 agents,
# 2 vCPU/4 GiB cada, taint no control plane), (3) implanta PANOPTES + Astronomy Shop +
# Chaos Mesh via Ansible, (4) poda ADR-0005, (5) aquece, (6) executa o orquestrador
# intercalado (S3-Top x 4b em ordem randomizada), (7) registra proveniência e destrói o cluster.
#
# Política de retomada: seeds COMPLETAS (30 trials nos dois CSVs) são puladas. Uma seed
# PARCIAL nunca é continuada em cluster novo (misturaria clusters dentro da seed): seus
# arquivos são movidos para <out>/incomplete/ e a seed é refeita do zero.
#
# Uso:
#   run-confirmatory-campaign.sh [-s 44] [-e 58] [-o DIR] [--beyla] [--allow-dirty]
#                                [--continue-on-error] [--dry-run]
# Variáveis de ambiente:
#   (K3s) Versão fixada em shell/k3s-version.env, compartilhada por todos os scripts de IaC
#   (S1, S2, réplicas de overhead e esta campanha). A versão efetiva dos nós é verificada
#   em TODAS as seeds.
#   PYTHON      interpretador (padrão: python3)
# ==============================================================================
set -euo pipefail
export PATH="${HOME}/.local/bin:/usr/local/bin:${PATH}"

START_SEED=44
END_SEED=58
NUM_TRIALS=30
NEGATIVE_CONTROLS=2         # controles negativos (no-fault, 300s) intercalados por seed (FPR)
ENABLE_BEYLA="false"        # Core PANOPTES sem Beyla passivo (ADR-0010); idêntico nos dois braços
COMMIT_PER_SEED="false"     # se true, commita CSVs/proveniência de cada seed concluída
ALLOW_DIRTY="false"
CONTINUE_ON_ERROR="false"
DRY_RUN="false"
PYTHON="${PYTHON:-python3}"
K3S_EXPECTED=""   # preenchido a partir do `k3d version` (padrão do IaC)
CLUSTER="panoptes-cluster-confirmatory"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/k3s-version.env"
INFRA_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_DIR="$(cd "${INFRA_DIR}/../python" && pwd)"
OUT_DIR="$(cd "${INFRA_DIR}/../../data/wsl" && pwd)/confirmatory"

while [[ $# -gt 0 ]]; do
  case "$1" in
    -s) START_SEED="$2"; shift 2;;
    -e) END_SEED="$2"; shift 2;;
    -o) OUT_DIR="$2"; shift 2;;
    --negative-controls) NEGATIVE_CONTROLS="$2"; shift 2;;
    --beyla) ENABLE_BEYLA="true"; shift;;
    --commit-per-seed) COMMIT_PER_SEED="true"; shift;;
    --allow-dirty) ALLOW_DIRTY="true"; shift;;
    --continue-on-error) CONTINUE_ON_ERROR="true"; shift;;
    --dry-run) DRY_RUN="true"; shift;;
    -h|--help) sed -n '2,22p' "${BASH_SOURCE[0]}"; exit 0;;
    *) echo "Argumento desconhecido: $1" >&2; exit 2;;
  esac
done

PRUNE_DEPLOYMENTS=(opensearch agent chatbot mcp fraud-detection accounting telemetry-docs opamp-server)
ENGINE_FILES=(run-scenario3-kubectl-top-trials.py run-scenario4-optimized-trials.py run-confirmatory-interleaved.py)

mkdir -p "${OUT_DIR}/logs" "${OUT_DIR}/incomplete" "${OUT_DIR}/provenance"
log() { echo "[$(date -u +%FT%TZ)] $*"; }

# ---------------------------------------------------------------- pré-condições
check_code_frozen() {
  local repo_root dirty=""
  repo_root="$(git -C "${PYTHON_DIR}" rev-parse --show-toplevel 2>/dev/null || true)"
  if [[ -z "${repo_root}" ]]; then
    log "[WARN] Não é um repositório git: COMMIT_HASH não pode ser registrado."; return 0
  fi
  for f in "${ENGINE_FILES[@]}"; do
    if [[ -n "$(git -C "${repo_root}" status --porcelain -- "${PYTHON_DIR}/${f}")" ]]; then dirty+=" ${f}"; fi
  done
  for f in "ansible/deploy-panoptes.yml" "shell/k3s-version.env"; do
    if [[ -n "$(git -C "${repo_root}" status --porcelain -- "${INFRA_DIR}/${f}")" ]]; then dirty+=" ${f}"; fi
  done
  if [[ -n "${dirty}" && "${ALLOW_DIRTY}" != "true" ]]; then
    echo "[ERRO] Motores com alterações não commitadas:${dirty}" >&2
    echo "       Congele o código (commit) antes da campanha ou use --allow-dirty (não recomendado)." >&2
    exit 3
  fi
  COMMIT_HASH="$(git -C "${repo_root}" rev-parse HEAD)"
  log "Código congelado em COMMIT_HASH=${COMMIT_HASH}"
}

seed_rows() {  # nº de linhas de dados de um CSV (0 se ausente)
  [[ -s "$1" ]] && echo $(( $(wc -l < "$1") - 1 )) || echo 0
}

seed_complete() {
  local p="${OUT_DIR}/confirmatory_seed$1"
  local expected=$(( NUM_TRIALS + NEGATIVE_CONTROLS ))
  [[ "$(seed_rows "${p}_s3top.csv")" -ge "${expected}" && "$(seed_rows "${p}_4b.csv")" -ge "${expected}" ]]
}

quarantine_partial() {
  local seed="$1" ts; ts="$(date -u +%Y%m%dT%H%M%SZ)"
  shopt -s nullglob
  local files=("${OUT_DIR}/confirmatory_seed${seed}_"*)
  shopt -u nullglob
  if (( ${#files[@]} )); then
    mkdir -p "${OUT_DIR}/incomplete/seed${seed}_${ts}"
    mv "${files[@]}" "${OUT_DIR}/incomplete/seed${seed}_${ts}/"
    log "Seed ${seed}: arquivos parciais preservados em incomplete/seed${seed}_${ts}/"
  fi
}

# ---------------------------------------------------------------- cluster
create_k3d_cluster() {
  k3d cluster delete "${CLUSTER}" 2>/dev/null || true
  k3d cluster create "${CLUSTER}" \
    --image "${K3S_IMAGE}" \
    --servers 1 --agents 2 \
    --k3s-arg "--disable=traefik@server:0" \
    --wait || return 1
  for node in "${CLUSTER}-server-0" "${CLUSTER}-agent-0" "${CLUSTER}-agent-1"; do
    docker update --cpus="2.0" --memory="4g" --memory-swap="4g" "k3d-${node}" 2>/dev/null \
      || docker update --cpus="2.0" --memory="4g" "k3d-${node}" 2>/dev/null || true
  done
  mkdir -p ~/.kube
  k3d kubeconfig write "${CLUSTER}" --output ~/.kube/config
  chmod 600 ~/.kube/config
  kubectl taint nodes "k3d-${CLUSTER}-server-0" node-role.kubernetes.io/master=true:NoSchedule --overwrite || true
  verify_k3s_version || return 1
}

detect_expected_k3s() {
  K3S_EXPECTED="${K3S_VERSION}"
  log "K3s fixado em k3s-version.env: ${K3S_EXPECTED} (imagem ${K3S_IMAGE})"
}

verify_k3s_version() {
  local versions
  versions="$(kubectl get nodes -o jsonpath='{range .items[*]}{.status.nodeInfo.kubeletVersion}{"\n"}{end}' | sort -u)"
  # kubeletVersion usa "+k3s1"; a tag da imagem usa "-k3s1"
  if [[ "${versions}" != "${K3S_EXPECTED/-k3s/+k3s}" ]]; then
    echo "[ERRO] Versão dos nós (${versions//$'\n'/,}) difere da esperada pelo IaC (${K3S_EXPECTED})." >&2
    return 1
  fi
}

prune_and_wait_workload() {
  for dep in "${PRUNE_DEPLOYMENTS[@]}"; do
    for kind in deployment statefulset; do
      kubectl scale "${kind}/${dep}" -n otel-demo --replicas=0 2>/dev/null || true
      kubectl scale "${kind}/telemetry-shop-${dep}" -n otel-demo --replicas=0 2>/dev/null || true
    done
    # Remove imediatamente pods já em encerramento dos deployments podados (evita Error/Terminating residual)
    for p in $(kubectl get pods -n otel-demo --no-headers -o custom-columns=:metadata.name 2>/dev/null | grep -E "^(telemetry-shop-)?${dep}-" || true); do
      kubectl delete pod "${p}" -n otel-demo --grace-period=0 --force --ignore-not-found 2>/dev/null || true
    done
  done
  kubectl wait --for=condition=Ready pods --all -n monitoring --timeout=300s || true
  kubectl wait --for=condition=Ready pods --all -n chaos-mesh --timeout=180s || true
  for d in frontend frontend-proxy checkout cart currency payment shipping product-catalog load-generator; do
    kubectl rollout status deployment/"${d}" -n otel-demo --timeout=180s 2>/dev/null || true
  done
  for _ in $(seq 1 24); do  # metrics-server precisa reportar métricas (S3-Top depende de kubectl top)
    kubectl top pods -n otel-demo --no-headers 2>/dev/null | grep -q '[0-9]' && break
    sleep 5
  done
}

sanity_check_cluster() {
  local bad non_term
  for _ in $(seq 1 24); do
    bad="$(kubectl get pods -A --no-headers 2>/dev/null | awk '$4!="Running" && $4!="Completed" && $4!="Succeeded"' || true)"
    if [[ -z "${bad}" ]]; then
      return 0
    fi
    non_term="$(echo "${bad}" | awk '$4!="Terminating"' || true)"
    if [[ -n "${non_term}" ]]; then
      log "[ERRO] Pods fora de Running/Completed após o provisionamento:"; echo "${bad}" >&2; return 1
    fi
    log "Aguardando pods podados em Terminating finalizarem..."
    sleep 5
  done
  log "[ERRO] Pods permaneceram em Terminating após 120s:"; echo "${bad}" >&2; return 1
}

record_provenance() {
  local seed="$1" f="${OUT_DIR}/provenance/seed${seed}_env.txt"
  {
    echo "seed=${seed}"
    echo "timestamp_utc=$(date -u +%FT%TZ)"
    echo "commit_hash=${COMMIT_HASH:-unknown}"
    echo "enable_beyla=${ENABLE_BEYLA}"
    echo "k3s_expected_by_iac=${K3S_EXPECTED}"
    echo "k3s_image=${K3S_IMAGE}"
    echo "k3d_version=$(k3d version | head -1)"
    echo "--- kubectl version"; kubectl version 2>&1 || true
    echo "--- nodes"; kubectl get nodes -o wide 2>&1 || true
    echo "--- helm releases"; helm list -A 2>&1 || true
    echo "--- docker limits"
    docker inspect --format '{{.Name}} cpus={{.HostConfig.NanoCpus}} mem={{.HostConfig.Memory}}' \
      "k3d-${CLUSTER}-server-0" "k3d-${CLUSTER}-agent-0" "k3d-${CLUSTER}-agent-1" 2>&1 || true
    echo "--- running images"
    kubectl get pods -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name} {range .spec.containers[*]}{.image} {end}{"\n"}{end}' 2>&1 || true
  } > "${f}"
}

teardown() {
  pkill -f "kubectl port-forward" 2>/dev/null || true   # port-forwards do 4b apontam para o cluster antigo
  k3d cluster delete "${CLUSTER}" 2>/dev/null || true
}

# ---------------------------------------------------------------- loop de seeds
run_seed() {
  local seed="$1"
  # `|| return 1` explícito: run_seed roda dentro de um contexto `if`, onde `set -e` é ignorado.
  teardown
  create_k3d_cluster || return 1
  ansible-playbook "${INFRA_DIR}/ansible/deploy-panoptes.yml" -e "enable_beyla=${ENABLE_BEYLA}" || return 1
  prune_and_wait_workload || return 1
  sanity_check_cluster || return 1
  log "Seed ${seed}: aquecimento de 60 s"
  sleep 60
  record_provenance "${seed}"
  ( cd "${PYTHON_DIR}" && "${PYTHON}" run-confirmatory-interleaved.py \
      --seed "${seed}" --num-trials "${NUM_TRIALS}" --negative-controls "${NEGATIVE_CONTROLS}" \
      --output-dir "${OUT_DIR}" ) || return 1
}

if [[ "${DRY_RUN}" == "true" ]]; then
  detect_expected_k3s
  echo "DRY-RUN — plano:"
  echo "  seeds ${START_SEED}..${END_SEED}, trials=${NUM_TRIALS}+${NEGATIVE_CONTROLS} no-fault, saída ${OUT_DIR}, beyla=${ENABLE_BEYLA}, K3s esperado (IaC)='${K3S_EXPECTED}'"
  for s in $(seq "${START_SEED}" "${END_SEED}"); do
    if seed_complete "${s}"; then echo "  seed ${s}: COMPLETA (pular)"; else echo "  seed ${s}: executar (cluster novo)"; fi
  done
  exit 0
fi

detect_expected_k3s
check_code_frozen
trap 'teardown' EXIT
FAILED=()

for seed in $(seq "${START_SEED}" "${END_SEED}"); do
  if seed_complete "${seed}"; then log "Seed ${seed}: já completa — pulando"; continue; fi
  quarantine_partial "${seed}"
  log "=============== SEED ${seed} ($((seed - START_SEED + 1))/$((END_SEED - START_SEED + 1))) ==============="
  if run_seed "${seed}" 2>&1 | tee "${OUT_DIR}/logs/seed${seed}.log"; [[ "${PIPESTATUS[0]}" -eq 0 ]]; then
    log "Seed ${seed}: concluída"
    if [[ "${COMMIT_PER_SEED}" == "true" ]]; then
      repo_root="$(git -C "${PYTHON_DIR}" rev-parse --show-toplevel 2>/dev/null || true)"
      if [[ -n "${repo_root}" ]]; then
        git -C "${repo_root}" add \
          "${OUT_DIR}/confirmatory_seed${seed}_schedule.json" \
          "${OUT_DIR}/confirmatory_seed${seed}_s3top.csv" \
          "${OUT_DIR}/confirmatory_seed${seed}_4b.csv" \
          "${OUT_DIR}/confirmatory_seed${seed}_4b_evidence_audit.jsonl" \
          "${OUT_DIR}/provenance/seed${seed}_env.txt" 2>/dev/null || true
        git -C "${repo_root}" commit -m "Salva dados confirmatorios da seed ${seed} (ADR-0009)" 2>/dev/null || true
      fi
    fi
  else
    log "[ERRO] Seed ${seed} falhou (ver logs/seed${seed}.log)"
    FAILED+=("${seed}")
    [[ "${CONTINUE_ON_ERROR}" == "true" ]] || exit 1
  fi
  teardown
done

if (( ${#FAILED[@]} )); then log "Seeds com falha: ${FAILED[*]}"; exit 1; fi
log "Campanha confirmatória concluída: seeds ${START_SEED}..${END_SEED}"
