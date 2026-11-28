#!/usr/bin/env bash
# ==============================================================================
# Multi-Deployment Overhead Replication Runner (k >= 5 independent clusters)
# Resolves temporal pseudoreplication within a single deployment by tearing down
# and re-provisioning both Vanilla (S1) and PANOPTES (S2) clusters k times.
# ==============================================================================
set -euo pipefail

REPLICATIONS="${1:-5}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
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
    --servers 1 \
    --agents 2 \
    --k3s-arg "--disable=traefik@server:0" \
    --wait
  for node in "${name}-server-0" "${name}-agent-0" "${name}-agent-1"; do
    docker update --cpus="2.0" --memory="4g" --memory-swap="4g" "k3d-${node}" 2>/dev/null || true
  done
  mkdir -p ~/.kube
  k3d kubeconfig write "${name}" --output ~/.kube/config
  chmod 600 ~/.kube/config
  kubectl taint nodes "k3d-${name}-server-0" node-role.kubernetes.io/master=true:NoSchedule --overwrite || true
}

prune_non_essential_workload() {
  for dep in "${PRUNE_DEPLOYMENTS[@]}"; do
    kubectl scale deployment/"${dep}" -n otel-demo --replicas=0 2>/dev/null || true
    kubectl scale statefulset/"${dep}" -n otel-demo --replicas=0 2>/dev/null || true
  done
  kubectl wait --for=condition=Ready pods --all -n otel-demo --timeout=300s || true
}

for rep in $(seq 1 "${REPLICATIONS}"); do
  echo "======================================================================"
  echo "  REPLICATION ${rep}/${REPLICATIONS} — SCENARIO 1 (VANILLA BASELINE)"
  echo "======================================================================"
  create_k3d_cluster "panoptes-cluster"
  ansible-playbook "${INFRA_DIR}/ansible/deploy-vanilla.yml"
  prune_non_essential_workload
  echo "[WAIT] 60s steady-state warm-up before S1 sampling..."
  sleep 60
  (cd "${OUT_DIR}" && python3 "${PYTHON_DIR}/run-scenario1-baseline.py" && mv scenario1_workload_baseline.csv "scenario1_rep${rep}.csv")
  k3d cluster delete panoptes-cluster || true

  echo "======================================================================"
  echo "  REPLICATION ${rep}/${REPLICATIONS} — SCENARIO 2 (PANOPTES OVERHEAD)"
  echo "======================================================================"
  create_k3d_cluster "panoptes-cluster-scenario2"
  ansible-playbook "${INFRA_DIR}/ansible/deploy-panoptes.yml"
  prune_non_essential_workload
  echo "[WAIT] 60s steady-state warm-up before S2 sampling..."
  sleep 60
  (cd "${OUT_DIR}" && python3 "${PYTHON_DIR}/run-scenario2-overhead.py" && mv scenario2_overhead_panoptes.csv "scenario2_rep${rep}.csv")
  k3d cluster delete panoptes-cluster-scenario2 || true
done

echo "[OK] Completed ${REPLICATIONS} independent deployments. Analyzing results..."
python3 "${PYTHON_DIR}/analyze-overhead-replications.py" --input-dir "${OUT_DIR}"
