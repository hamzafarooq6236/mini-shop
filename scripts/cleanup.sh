#!/usr/bin/env bash
# Remove everything this project created: Kubernetes resources, stored data, containers, images.
# The Minikube cluster itself keeps running for the next build; `minikube delete` removes it.
source "$(dirname "$0")/lib.sh"

if minikube status >/dev/null 2>&1; then
  # Deleting the namespaces deletes their Deployments, Services, HPAs, PVC, Secrets and ConfigMaps.
  kubectl delete namespace shop monitoring --ignore-not-found --timeout=180s
  kubectl delete pv shop-postgres-pv --ignore-not-found
  kubectl delete clusterrole,clusterrolebinding shop-prometheus shop-kube-state-metrics --ignore-not-found
  minikube ssh -- sudo rm -rf /data/shop-postgres
  minikube ssh -- sudo crictl rmi --prune >/dev/null 2>&1 || true
  kubectl get namespaces,pv
fi

docker compose -p shop-test --profile test down -v --remove-orphans
images=$(docker images --format '{{.Repository}}:{{.Tag}}' |
  grep -E '(^|/)shop-(frontend|product-service|order-service):' || true)
if [ -n "$images" ]; then
  for image in $images; do docker ps -aq --filter "ancestor=$image" | xargs -r docker rm -f; done
  xargs docker rmi -f <<<"$images"
fi
docker ps -a
docker images
