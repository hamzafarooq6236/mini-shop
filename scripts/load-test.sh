#!/usr/bin/env bash
# Measure the application under normal load, heavy load without scaling, and heavy load with
# autoscaling. Takes about 7 minutes: the autoscaler needs that long to react and settle.
source "$(dirname "$0")/lib.sh"
USERS=${USERS:-100}
MIN=2
MAX=5
OUT=results/load
rm -rf "$OUT" && mkdir -p "$OUT"
SERVICES="frontend product-service order-service"

limit_replicas() {
  local s
  for s in $SERVICES; do
    kubectl -n shop patch hpa "$s" --type=merge -p "{\"spec\":{\"maxReplicas\":$1}}" >/dev/null
  done
}

locust() { # name, users, users started per second, duration
  echo "== $1: $2 users for $4"
  PHASE=$1
  echo "$PHASE" >"$OUT/phase"
  # Failed requests are part of the result, so they do not stop the script (--exit-code-on-error 0).
  docker run --rm --network minikube --user "$(id -u)" -e HOME=/tmp \
    -v "$PWD/load:/load:ro" -v "$PWD/$OUT:/out" locustio/locust:2.48.0 \
    -f /load/locustfile.py --headless --only-summary --exit-code-on-error 0 \
    --host "$(app_url)" -u "$2" -r "$3" -t "$4" --csv "/out/$1" 2>&1 | tail -n 25
}

echo "seconds,phase,service,replicas,cpu_percent_of_request" >"$OUT/replicas.csv"
echo start >"$OUT/phase"
began=$(date +%s)
while :; do
  kubectl -n shop get hpa -o json | jq -r --arg t "$(($(date +%s) - began))" --arg p "$(cat "$OUT/phase")" \
    '.items[] | [$t, $p, .metadata.name, .status.currentReplicas,
      (.status.currentMetrics[0].resource.current.averageUtilization // "")] | @csv' |
    tr -d '"' >>"$OUT/replicas.csv" || true
  sleep 5
done &
WATCH=$!
trap 'kill $WATCH 2>/dev/null || true; limit_replicas $MAX' EXIT

limit_replicas $MIN
wait_ready $MIN
locust 1-normal 10 5 45s
locust 2-heavy-before-scaling "$USERS" 5 60s
limit_replicas $MAX
locust 3-heavy-while-scaling "$USERS" 1 150s
locust 4-heavy-after-scaling "$USERS" 5 60s
echo cooldown >"$OUT/phase"
sleep 90 # long enough to record the start of the scale-down

{
  echo "| Phase | Requests | Failed | Requests/s | Median ms | 95% ms | Max replicas (frontend / product / order) |"
  echo "|---|---|---|---|---|---|---|"
  for f in "$OUT"/*_stats.csv; do
    phase=$(basename "$f" _stats.csv)
    peak() { awk -F, -v p="$phase" -v s="$1" '$2==p && $3==s && $4>m {m=$4} END {print m+0}' "$OUT/replicas.csv"; }
    awk -F, -v p="$phase" -v r="$(peak frontend) / $(peak product-service) / $(peak order-service)" \
      '$2=="Aggregated" {printf "| %s | %d | %d | %.1f | %d | %d | %s |\n", p, $3, $4, $10, $12, $17, r}' "$f"
  done
} | tee results/load-summary.md
rm -f "$OUT/phase"
