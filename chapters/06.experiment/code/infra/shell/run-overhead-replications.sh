#!/usr/bin/env bash
# ==============================================================================
# Multi-Deployment Overhead Replication Runner (k >= 5 independent clusters)
# Resolves temporal pseudoreplication within a single deployment by tearing down
# and re-provisioning both Vanilla (S1) and PANOPTES (S2, without passive Beyla)
# clusters k times, capturing concurrent Locust throughput (RPS).
# ==============================================================================
set -euo pipefail
export PATH="${HOME}/.local/bin:/usr/local/bin:${PATH}"

REPLICATIONS="${1:-5}"
START_REP="${2:-1}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/k3s-version.env"
INFRA_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_DIR="$(cd "${INFRA_DIR}/../python" && pwd)"
OUT_DIR="$(cd "${INFRA_DIR}/../../data/wsl" && pwd)/replications"
mkdir -p "${OUT_DIR}"

PRUNE_DEPLOYMENTS=(
  opensearch
  agent
  chatbot
  mcp
  fraud-detection
  accounting
  telemetry-docs
  opamp-server
)

create_k3d_cluster() {
  local name="$1"
  k3d cluster delete "${name}" 2>/dev/null || true
  k3d cluster create "${name}" \
    --image "${K3S_IMAGE}" \
    --servers 1 \
    --agents 2 \
    --k3s-arg "--disable=traefik@server:0" \
    --wait
  for node in "${name}-server-0" "${name}-agent-0" "${name}-agent-1"; do
    docker update --cpus="2.0" --memory="4g" --memory-swap="4g" "k3d-${node}" 2>/dev/null \
      || docker update --cpus="2.0" --memory="4g" "k3d-${node}" 2>/dev/null || true
  done
  mkdir -p ~/.kube
  k3d kubeconfig write "${name}" --output ~/.kube/config
  chmod 600 ~/.kube/config
  kubectl taint nodes "k3d-${name}-server-0" node-role.kubernetes.io/master=true:NoSchedule --overwrite || true
}

prune_and_wait_workload() {
  local wait_monitoring="${1:-false}"
  for dep in "${PRUNE_DEPLOYMENTS[@]}"; do
    kubectl scale deployment/"${dep}" -n otel-demo --replicas=0 2>/dev/null || true
    kubectl scale statefulset/"${dep}" -n otel-demo --replicas=0 2>/dev/null || true
    kubectl scale deployment/"telemetry-shop-${dep}" -n otel-demo --replicas=0 2>/dev/null || true
    kubectl scale statefulset/"telemetry-shop-${dep}" -n otel-demo --replicas=0 2>/dev/null || true
  done
  if [[ "${wait_monitoring}" == "true" ]]; then
    kubectl wait --for=condition=Ready pods --all -n monitoring --timeout=240s || true
  fi
  for active_dep in frontend frontend-proxy checkout cart currency payment shipping product-catalog load-generator; do
    kubectl rollout status deployment/"${active_dep}" -n otel-demo --timeout=180s 2>/dev/null || true
  done

  # Wait until metrics-server reports non-empty pod metrics in otel-demo
  for _ in $(seq 1 24); do
    if kubectl top pods -n otel-demo --no-headers 2>/dev/null | grep -q '[0-9]'; then
      break
    fi
    sleep 5
  done
}

for rep in $(seq "${START_REP}" "${REPLICATIONS}"); do
  if [[ -s "${OUT_DIR}/scenario1_rep${rep}.csv" ]] && grep -q "locust_rps" "${OUT_DIR}/scenario1_rep${rep}.csv" && [[ "$(wc -l < "${OUT_DIR}/scenario1_rep${rep}.csv")" -ge 31 ]]; then
    echo "[SKIP] Replication ${rep}/${REPLICATIONS} Scenario 1 already complete (${OUT_DIR}/scenario1_rep${rep}.csv)"
  else
    echo "======================================================================"
    echo "  REPLICATION ${rep}/${REPLICATIONS} — SCENARIO 1 (VANILLA BASELINE)"
    echo "======================================================================"
    k3d cluster delete panoptes-cluster-scenario2 2>/dev/null || true
    create_k3d_cluster "panoptes-cluster"
    ansible-playbook "${INFRA_DIR}/ansible/deploy-vanilla.yml"
    prune_and_wait_workload "false"
    echo "[WAIT] 60s steady-state warm-up before S1 sampling..."
    sleep 60
    (cd "${OUT_DIR}" && python3 "${PYTHON_DIR}/run-scenario1-baseline.py" && mv scenario1_workload_baseline.csv "scenario1_rep${rep}.csv")
    k3d cluster delete panoptes-cluster || true
  fi

  if [[ -s "${OUT_DIR}/scenario2_rep${rep}.csv" ]] && grep -q "locust_rps" "${OUT_DIR}/scenario2_rep${rep}.csv" && [[ "$(wc -l < "${OUT_DIR}/scenario2_rep${rep}.csv")" -ge 31 ]]; then
    echo "[SKIP] Replication ${rep}/${REPLICATIONS} Scenario 2 already complete (${OUT_DIR}/scenario2_rep${rep}.csv)"
  else
    echo "======================================================================"
    echo "  REPLICATION ${rep}/${REPLICATIONS} — SCENARIO 2 (PANOPTES OVERHEAD, NO BEYLA)"
    echo "======================================================================"
    k3d cluster delete panoptes-cluster 2>/dev/null || true
    create_k3d_cluster "panoptes-cluster-scenario2"
    ansible-playbook "${INFRA_DIR}/ansible/deploy-panoptes.yml" -e "enable_beyla=false"
    prune_and_wait_workload "true"
    echo "[WAIT] 60s steady-state warm-up before S2 sampling..."
    sleep 60
    (cd "${OUT_DIR}" && python3 "${PYTHON_DIR}/run-scenario2-overhead.py" && mv scenario2_overhead_panoptes.csv "scenario2_rep${rep}.csv")
    k3d cluster delete panoptes-cluster-scenario2 || true
  fi
done

echo "[OK] Completed ${REPLICATIONS} independent deployments. Analyzing results..."
python3 "${PYTHON_DIR}/analyze-overhead-replications.py" --input-dir "${OUT_DIR}"
