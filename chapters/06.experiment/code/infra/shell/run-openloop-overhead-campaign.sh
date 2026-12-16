#!/usr/bin/env bash
# ==============================================================================
# Open-Loop Multi-Level Overhead & Frontend Latency (p50/p95/p99) Campaign
#
# Provisiona clusters K3d independentes (k réplicas) para S1 (Vanilla) e S2
# (Core PANOPTES com enable_beyla=false, ADR-0010), escala o pod interno
# load-generator para 0 réplicas e aplica carga externa open-loop (2, 5, 10 req/s)
# via port-forward do frontend-proxy, medindo CPU/RAM + latência p50/p95/p99.
#
# Uso:
#   run-openloop-overhead-campaign.sh [-k 3] [-r "2,5,10"] [-n 15] [-p "none"] [-o DIR] [--dry-run]
#   Políticas (-p, separadas por vírgula): none (s2), head_10pct (s2_head10), tail_latency_error (s2_tail)
# ==============================================================================
set -euo pipefail
export PATH="${HOME}/.local/bin:/usr/local/bin:${PATH}"

REPLICATIONS=3
RATES="2,5,10"
SAMPLES=15
SAMPLE_INTERVAL=16
WARMUP=20
POLICIES="none"
LOCAL_PORT=18080
DRY_RUN="false"
PYTHON="${PYTHON:-python3}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/k3s-version.env"
INFRA_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_DIR="$(cd "${INFRA_DIR}/../python" && pwd)"
OUT_DIR="$(cd "${INFRA_DIR}/../../data/wsl" && pwd)/openloop_overhead"

while [[ $# -gt 0 ]]; do
  case "$1" in
    -k) REPLICATIONS="$2"; shift 2;;
    -r) RATES="$2"; shift 2;;
    -n) SAMPLES="$2"; shift 2;;
    -p) POLICIES="$2"; shift 2;;
    -o) OUT_DIR="$2"; shift 2;;
    --dry-run) DRY_RUN="true"; shift;;
    -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}"; exit 0;;
    *) echo "Argumento desconhecido: $1" >&2; exit 2;;
  esac
done

PRUNE_DEPLOYMENTS=(
  opensearch agent chatbot mcp fraud-detection accounting telemetry-docs opamp-server
  load-generator
)

if [[ "${DRY_RUN}" == "true" ]]; then
  echo "DRY-RUN — Campanha Open-Loop Overhead (Ponto 8):"
  echo "  K3s=${K3S_VERSION} (${K3S_IMAGE}) | réplicas k=${REPLICATIONS} | taxas=${RATES} req/s | políticas=${POLICIES} | amostras=${SAMPLES}x${SAMPLE_INTERVAL}s"
  echo "  S1: deploy-vanilla.yml | S2: deploy-panoptes.yml (enable_beyla=false) | load-generator=0"
  echo "  saída: ${OUT_DIR}"
  "${PYTHON}" "${PYTHON_DIR}/run-openloop-overhead-benchmark.py" \
    --scenario s1 --rep 1 --rates "${RATES}" --samples "${SAMPLES}" \
    --sample-interval "${SAMPLE_INTERVAL}" --warmup "${WARMUP}" --output-dir "${OUT_DIR}" --dry-run
  exit 0
fi

mkdir -p "${OUT_DIR}"
PF_PID=""
cleanup() {
  if [[ -n "${PF_PID}" ]]; then kill "${PF_PID}" 2>/dev/null || true; PF_PID=""; fi
}
trap cleanup EXIT

create_k3d_cluster() {
  local name="$1"
  k3d cluster delete "${name}" 2>/dev/null || true
  k3d cluster create "${name}" \
    --image "${K3S_IMAGE}" \
    --servers 1 --agents 2 \
    --k3s-arg "--disable=traefik@server:0" \
    --wait
  for node in "${name}-server-0" "${name}-agent-0" "${name}-agent-1"; do
    docker update --cpus="2.0" --memory="4g" --memory-swap="4g" "k3d-${node}" 2>/dev/null \
      || docker update --cpus="2.0" --memory="4g" "k3d-${node}" 2>/dev/null || true
  done
  mkdir -p ~/.kube
  k3d kubeconfig write "${name}" --output ~/.kube/config
  chmod 600 ~/.kube/config
  for _ in $(seq 1 30); do
    kubectl get nodes >/dev/null 2>&1 && break
    sleep 2
  done
  kubectl taint nodes "k3d-${name}-server-0" node-role.kubernetes.io/master=true:NoSchedule --overwrite || true
}

prune_and_wait_workload() {
  local wait_monitoring="${1:-false}"
  for dep in "${PRUNE_DEPLOYMENTS[@]}"; do
    for kind in deployment statefulset; do
      kubectl scale "${kind}/${dep}" -n otel-demo --replicas=0 2>/dev/null || true
      kubectl scale "${kind}/telemetry-shop-${dep}" -n otel-demo --replicas=0 2>/dev/null || true
    done
  done
  if [[ "${wait_monitoring}" == "true" ]]; then
    kubectl wait --for=condition=Ready pods --all -n monitoring --timeout=240s || true
  fi
  for active_dep in frontend frontend-proxy checkout cart currency payment shipping product-catalog; do
    kubectl rollout status deployment/"${active_dep}" -n otel-demo --timeout=180s 2>/dev/null || true
  done
  for _ in $(seq 1 24); do
    kubectl top pods -n otel-demo --no-headers 2>/dev/null | grep -q '[0-9]' && break
    sleep 5
  done
}

start_frontend_port_forward() {
  cleanup
  local svc="frontend-proxy"
  if ! kubectl get svc "${svc}" -n otel-demo >/dev/null 2>&1; then
    svc="frontend"
  fi
  kubectl port-forward "svc/${svc}" "${LOCAL_PORT}:8080" -n otel-demo >/dev/null 2>&1 &
  PF_PID=$!
  for _ in $(seq 1 20); do
    if curl -fsS -o /dev/null --max-time 3 "http://127.0.0.1:${LOCAL_PORT}/"; then
      echo "[OK] Port-forward ativo em http://127.0.0.1:${LOCAL_PORT} (svc/${svc})"
      return 0
    fi
    sleep 2
  done
  echo "[ERRO] Falha ao estabilizar port-forward para svc/${svc}" >&2
  return 1
}

policy_to_scenario() {
  case "$1" in
    none) echo "s2" ;;
    head_10pct) echo "s2_head10" ;;
    tail_latency_error) echo "s2_tail" ;;
    *) echo "Política desconhecida: $1" >&2; exit 2 ;;
  esac
}

IFS=',' read -r -a POLICY_LIST <<< "${POLICIES}"

for rep in $(seq 1 "${REPLICATIONS}"); do
  if [[ -s "${OUT_DIR}/s1_rep${rep}_summary.csv" ]]; then
    echo "[SKIP] S1 rep ${rep} já concluída"
  else
    echo "================ OPEN-LOOP S1 (VANILLA) — REP ${rep}/${REPLICATIONS} ================"
    k3d cluster delete panoptes-openloop-s2 2>/dev/null || true
    create_k3d_cluster "panoptes-openloop-s1"
    ansible-playbook "${INFRA_DIR}/ansible/deploy-vanilla.yml"
    prune_and_wait_workload "false"
    sleep 30
    start_frontend_port_forward
    "${PYTHON}" "${PYTHON_DIR}/run-openloop-overhead-benchmark.py" \
      --scenario s1 --rep "${rep}" --rates "${RATES}" \
      --samples "${SAMPLES}" --sample-interval "${SAMPLE_INTERVAL}" --warmup "${WARMUP}" \
      --target-url "http://127.0.0.1:${LOCAL_PORT}" --output-dir "${OUT_DIR}"
    cleanup
    k3d cluster delete panoptes-openloop-s1 || true
  fi

  for policy in "${POLICY_LIST[@]}"; do
    scen="$(policy_to_scenario "${policy}")"
    if [[ -s "${OUT_DIR}/${scen}_rep${rep}_summary.csv" ]]; then
      echo "[SKIP] ${scen} (policy=${policy}) rep ${rep} já concluída"
    else
      echo "================ OPEN-LOOP ${scen^^} (policy=${policy}, NO BEYLA) — REP ${rep}/${REPLICATIONS} ================"
      provisioned="false"
      for attempt in 1 2 3; do
        k3d cluster delete panoptes-openloop-s1 2>/dev/null || true
        k3d cluster delete panoptes-openloop-s2 2>/dev/null || true
        if create_k3d_cluster "panoptes-openloop-s2" && \
           ansible-playbook "${INFRA_DIR}/ansible/deploy-panoptes.yml" -e "enable_beyla=false trace_sampling_policy=${policy}"; then
          provisioned="true"
          break
        fi
        echo "[WARN] Tentativa ${attempt}/3 de provisionamento falhou para ${scen} rep ${rep}; recriando cluster..." >&2
        sleep 5
      done
      [[ "${provisioned}" == "true" ]] || { echo "[ERRO] Provisionamento falhou 3x para ${scen} rep ${rep}" >&2; exit 1; }
      prune_and_wait_workload "true"
      sleep 30
      start_frontend_port_forward
      "${PYTHON}" "${PYTHON_DIR}/run-openloop-overhead-benchmark.py" \
        --scenario "${scen}" --rep "${rep}" --rates "${RATES}" \
        --samples "${SAMPLES}" --sample-interval "${SAMPLE_INTERVAL}" --warmup "${WARMUP}" \
        --target-url "http://127.0.0.1:${LOCAL_PORT}" --output-dir "${OUT_DIR}"
      cleanup
      k3d cluster delete panoptes-openloop-s2 || true
    fi
  done
done

echo "[OK] Consolidando análise S1 vs. S2 por nível de taxa..."
"${PYTHON}" "${PYTHON_DIR}/analyze-openloop-overhead.py" --input-dir "${OUT_DIR}"
