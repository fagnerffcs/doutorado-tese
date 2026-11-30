#!/usr/bin/env bash
# ==============================================================================
# PANOPTES — GKE Post-Provisioning Bootstrap & Sanity Check
# Configures ~/.kube/config from Terraform outputs and validates GKE readiness
# for Ansible/Helm deployment of PANOPTES, Astronomy Shop, and Chaos Mesh.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TF_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

cd "${TF_DIR}"

echo "==> Reading Terraform outputs from ${TF_DIR}..."
CLUSTER_NAME="$(terraform output -raw cluster_name)"
CLUSTER_ZONE="$(terraform output -raw cluster_zone)"
KUBECONFIG_CMD="$(terraform output -raw kubeconfig_command)"
ANSIBLE_VARS_FILE="$(terraform output -raw ansible_vars_file)"

echo "==> Fetching GKE credentials into ~/.kube/config..."
eval "${KUBECONFIG_CMD}"

echo "==> Verifying Kubernetes node readiness and labels..."
kubectl get nodes -o wide --show-labels

echo "==> Verifying GKE CSI StorageClass (standard-rwo) for Grafana Tempo PVC..."
kubectl get storageclass standard-rwo

echo "==> Verifying metrics-server availability (required for Scenario 1/2 & S3-Top)..."
kubectl top nodes || echo "[WARN] metrics-server still warming up; retry 'kubectl top nodes' in ~30s."

echo ""
echo "=============================================================================="
echo " GKE Cluster Ready: ${CLUSTER_NAME} (${CLUSTER_ZONE})"
echo " Generated Ansible Vars: ${ANSIBLE_VARS_FILE}"
echo "=============================================================================="
echo ""
echo "Next steps:"
echo "  1. Note GKE runtime overrides vs. K3d:"
echo "     - Chaos Mesh containerd socket: /run/containerd/containerd.sock"
echo "     - Tempo StorageClass:           standard-rwo"
echo "  2. After deploying PANOPTES, open local HTTP API tunnels for Python RCA scripts:"
echo "     kubectl port-forward -n monitoring svc/prometheus-operated 9090:9090 &"
echo "     kubectl port-forward -n monitoring svc/loki 3100:3100 &"
echo "     kubectl port-forward -n monitoring svc/tempo 3200:3200 &"
echo "     kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80 &"
echo "  3. Always tear down after each experiment window to avoid idle GCP charges:"
echo "     terraform destroy"
