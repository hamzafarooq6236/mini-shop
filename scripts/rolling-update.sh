#!/usr/bin/env bash
# Roll the frontend to another image while users keep loading the page.
# Usage: PREFIX=<dockerhub user> NEW_TAG=<image tag> scripts/rolling-update.sh
source "$(dirname "$0")/lib.sh"
: "${PREFIX:?}" "${NEW_TAG:?}"
version() { curl -fsS "$(app_url)" | sed -n 's/.*id="version">\([^<]*\)<.*/\1/p'; }
wait_ready
start_probe
sleep 3

{
  echo "Version before: $(version)"
  kubectl -n shop set image deploy/frontend "frontend=$PREFIX/shop-frontend:$NEW_TAG"
  kubectl -n shop rollout status deploy/frontend --timeout=300s
  sleep 8 # old pods finish their preStop wait
  echo "Version after:  $(version)"
  kubectl -n shop rollout history deploy/frontend
} | tee results/rolling-update.txt

stop_probe
echo "Requests during the update: $PROBE_TOTAL, failed: $PROBE_FAILED" | tee -a results/rolling-update.txt
[ "$(version)" = "$NEW_TAG" ] || { echo "FAILED: the new version is not live"; exit 1; }
[ "$PROBE_FAILED" -eq 0 ] || { echo "FAILED: the update dropped requests"; exit 1; }
