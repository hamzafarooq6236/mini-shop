# shellcheck shell=bash disable=SC2034
# Shared by the scripts in this folder. Source it, do not run it.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p results

app_url() { echo "http://$(minikube ip):30080"; }

# Wait until every app deployment has all its replicas ready (the HPA keeps at least 2).
wait_ready() {
  local d
  for d in product-service order-service frontend; do
    kubectl -n shop rollout status "deploy/$d" --timeout=300s
    kubectl -n shop wait "deploy/$d" --for=jsonpath='{.status.readyReplicas}'="${1:-2}" --timeout=180s
  done
}

# Retry a command for up to a minute: a new pod can be ready before traffic is routed to it.
wait_for() {
  local _
  for _ in $(seq 30); do
    "$@" >/dev/null 2>&1 && return
    sleep 2
  done
  echo "FAILED after 60s: $*"
  return 1
}

# Request the home page 5 times a second in the background, one status code per line.
start_probe() {
  PROBE_LOG=$(mktemp)
  local url; url=$(app_url)
  while :; do
    curl -s -o /dev/null -m 5 -w '%{http_code}\n' "$url" || true
    sleep 0.2
  done >"$PROBE_LOG" &
  PROBE_PID=$!
  trap 'kill $PROBE_PID 2>/dev/null || true' EXIT
}

# Stop the probe and set PROBE_TOTAL and PROBE_FAILED.
stop_probe() {
  kill "$PROBE_PID"
  wait "$PROBE_PID" 2>/dev/null || true
  PROBE_TOTAL=$(wc -l <"$PROBE_LOG")
  PROBE_FAILED=$(grep -vc '^200$' "$PROBE_LOG" || true)
  rm -f "$PROBE_LOG"
}
