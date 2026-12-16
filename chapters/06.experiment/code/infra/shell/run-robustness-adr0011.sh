#!/usr/bin/env bash
# ==============================================================================
# Orquestrador de Robustez e Sensibilidade (ADR-0011):
#   --mode polling : Sensibilidade da cadência de polling {2,4,8}s (Item 13)
#   --mode s3plus  : Comparador reforçado S3-Plus vs. 4b (Item 4)
#
# Provisiona cluster K3d limpo (K3s v1.35.5-k3s1, 9 charts fixados, enable_beyla=false),
# executa o experimento com salvamento incremental e destrói o cluster ao final.
# ==============================================================================
set -euo pipefail
export PATH="${HOME}/.local/bin:/usr/local/bin:${PATH}"

MODE=""
SEEDS="59 60"
POLL_SEED=59
POLL_INTERVALS="2,4,8"
NUM_TRIALS=30
NEG_CONTROLS=2
CLUSTER="panoptes-robustness"
PYTHON="${PYTHON:-python3}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/k3s-version.env"
INFRA_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_DIR="$(cd "${INFRA_DIR}/../python" && pwd)"
DATA_DIR="$(cd "${INFRA_DIR}/../../data/wsl" && pwd)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="$2"; shift 2;;
    --seeds) SEEDS="$2"; shift 2;;
    --poll-seed) POLL_SEED="$2"; shift 2;;
    --intervals) POLL_INTERVALS="$2"; shift 2;;
    --num-trials) NUM_TRIALS="$2"; shift 2;;
    --negative-controls) NEG_CONTROLS="$2"; shift 2;;
    *) echo "Argumento desconhecido: $1" >&2; exit 2;;
  esac
done

[[ -n "${MODE}" ]] || { echo "Use --mode polling | s3plus" >&2; exit 2; }

PRUNE_DEPLOYMENTS=(
  opensearch agent chatbot mcp fraud-detection accounting telemetry-docs opamp-server
)

teardown() {
  pkill -f "kubectl port-forward" 2>/dev/null || true
  k3d cluster delete "${CLUSTER}" 2>/dev/null || true
}
trap teardown EXIT

provision_clean_cluster() {
  local ok="false"
  for attempt in 1 2 3; do
    teardown
    k3d cluster create "${CLUSTER}" \
      --image "${K3S_IMAGE}" \
      --servers 1 --agents 2 \
      --k3s-arg "--disable=traefik@server:0" \
      --wait || { sleep 5; continue; }
    for node in "${CLUSTER}-server-0" "${CLUSTER}-agent-0" "${CLUSTER}-agent-1"; do
      docker update --cpus="2.0" --memory="4g" --memory-swap="4g" "k3d-${node}" 2>/dev/null \
        || docker update --cpus="2.0" --memory="4g" "k3d-${node}" 2>/dev/null || true
    done
    mkdir -p ~/.kube
    k3d kubeconfig write "${CLUSTER}" --output ~/.kube/config
    chmod 600 ~/.kube/config
    for _ in $(seq 1 30); do
      kubectl get nodes >/dev/null 2>&1 && break
      sleep 2
    done
    kubectl taint nodes "k3d-${CLUSTER}-server-0" node-role.kubernetes.io/master=true:NoSchedule --overwrite || true
    if ansible-playbook "${INFRA_DIR}/ansible/deploy-panoptes.yml" -e "enable_beyla=false"; then
      ok="true"
      break
    fi
    echo "[WARN] Tentativa ${attempt}/3 de provisionamento falhou; recriando cluster..." >&2
    sleep 5
  done
  [[ "${ok}" == "true" ]] || { echo "[ERRO] Provisionamento falhou 3x" >&2; return 1; }

  for dep in "${PRUNE_DEPLOYMENTS[@]}"; do
    for kind in deployment statefulset; do
      kubectl scale "${kind}/${dep}" -n otel-demo --replicas=0 2>/dev/null || true
      kubectl scale "${kind}/telemetry-shop-${dep}" -n otel-demo --replicas=0 2>/dev/null || true
    done
    for p in $(kubectl get pods -n otel-demo --no-headers -o custom-columns=:metadata.name 2>/dev/null | grep -E "^(telemetry-shop-)?${dep}-" || true); do
      kubectl delete pod "${p}" -n otel-demo --grace-period=0 --force --ignore-not-found 2>/dev/null || true
    done
  done

  kubectl wait --for=condition=Ready pods --all -n monitoring --timeout=300s || true
  kubectl wait --for=condition=Ready pods --all -n chaos-mesh --timeout=180s || true
  for d in frontend frontend-proxy checkout cart currency payment shipping product-catalog load-generator; do
    kubectl rollout status deployment/"${d}" -n otel-demo --timeout=180s 2>/dev/null || true
  done
  for _ in $(seq 1 24); do
    kubectl top pods -n otel-demo --no-headers 2>/dev/null | grep -q '[0-9]' && break
    sleep 5
  done
  sleep 20
}

if [[ "${MODE}" == "polling" ]]; then
  OUT_DIR="${DATA_DIR}/polling_sensitivity"
  mkdir -p "${OUT_DIR}"
  echo "================ ITEM 13: POLLING SENSITIVITY (${POLL_INTERVALS}s, SEED=${POLL_SEED}) ================"
  provision_clean_cluster
  "${PYTHON}" "${PYTHON_DIR}/run-polling-sensitivity.py" \
    --seed "${POLL_SEED}" --num-trials 12 --intervals "${POLL_INTERVALS}" --output-dir "${OUT_DIR}"
  teardown
elif [[ "${MODE}" == "s3plus" ]]; then
  OUT_DIR="${DATA_DIR}/s3plus_validation"
  mkdir -p "${OUT_DIR}"
  for seed in ${SEEDS}; do
    echo "================ ITEM 4: S3-PLUS vs. 4b (SEED=${seed}) ================"
    provision_clean_cluster
    "${PYTHON}" "${PYTHON_DIR}/run-s3plus-interleaved.py" \
      --seed "${seed}" --num-trials "${NUM_TRIALS}" --negative-controls "${NEG_CONTROLS}" --output-dir "${OUT_DIR}"
    teardown
  done
else
  echo "Modo inválido: ${MODE}" >&2
  exit 2
fi
