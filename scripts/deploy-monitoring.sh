#!/usr/bin/env bash
# Deploy Prometheus, kube-state-metrics and Grafana, then check that metrics arrive.
source "$(dirname "$0")/lib.sh"
kubectl apply -f k8s/monitoring/namespace.yaml
kubectl -n monitoring get secret grafana-admin >/dev/null 2>&1 ||
  kubectl -n monitoring create secret generic grafana-admin --from-literal=password="$(openssl rand -hex 12)"
kubectl -n monitoring create configmap prometheus-config --from-file=k8s/monitoring/prometheus.yml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n monitoring create configmap grafana-dashboards --from-file=shop.json=k8s/monitoring/dashboard.json \
  --dry-run=client -o yaml | kubectl apply -f -
for file in kube-state-metrics prometheus grafana; do kubectl apply -f "k8s/monitoring/$file.yaml"; done
for d in kube-state-metrics prometheus grafana; do
  kubectl -n monitoring rollout status "deploy/$d" --timeout=300s
done

PROM="http://$(minikube ip):30900"
for _ in $(seq 30); do
  up=$(curl -fsS "$PROM/api/v1/query" --data-urlencode 'query=count by (job) (up == 1)' |
    jq -r '.data.result[] | "\(.metric.job): \(.value[1]) up"' | sort || true)
  [ "$(grep -c up <<<"$up")" -ge 4 ] && break
  sleep 3
done
echo "$up" | tee results/prometheus-targets.txt
[ "$(grep -c up <<<"$up")" -ge 4 ] || { echo "FAILED: a Prometheus job has no healthy target"; exit 1; }

cat <<MSG
Grafana:    http://$(minikube ip):30300  (user admin)
Password:   kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.password}' | base64 -d
Prometheus: $PROM
MSG
