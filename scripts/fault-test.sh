#!/usr/bin/env bash
# Kill one frontend pod without warning and measure how Kubernetes recovers.
source "$(dirname "$0")/lib.sh"
pods() { kubectl -n shop get pods -l app=frontend -o wide; }
wait_ready
start_probe
sleep 3

{
  echo "Before:"; pods
  victim=$(kubectl -n shop get pods -l app=frontend -o jsonpath='{.items[0].metadata.name}')
  start=$(date +%s%N)
  kubectl -n shop delete pod "$victim" --grace-period=0 --force 2>&1
  # The Deployment's own status can lag, so wait for a ready pod that did not exist before.
  until [ "$(kubectl -n shop get pods -l app=frontend --field-selector="metadata.name!=$victim" \
      -o jsonpath='{range .items[*]}{.status.containerStatuses[0].ready}{"\n"}{end}' | grep -c true)" -ge 2 ]; do
    [ $(($(date +%s%N) - start)) -lt 120000000000 ] || { echo "FAILED: no replacement in 120s"; exit 1; }
    sleep 0.5
  done
  echo "Replacement pod ready after $((($(date +%s%N) - start) / 1000000)) ms"
  echo "After:"; pods
} | tee results/fault-recovery.txt

sleep 3
stop_probe
echo "Requests during the failure: $PROBE_TOTAL, failed: $PROBE_FAILED" | tee -a results/fault-recovery.txt
curl -fsS -o /dev/null "$(app_url)"
echo "Application available after recovery: yes" | tee -a results/fault-recovery.txt
