#!/usr/bin/env bash
# Deploy the application. Usage: PREFIX=<dockerhub user> TAG=<image tag> scripts/deploy.sh
source "$(dirname "$0")/lib.sh"
: "${PREFIX:?set PREFIX to the DockerHub user}" "${TAG:?set TAG to the image tag}"
export PREFIX TAG

kubectl apply -f k8s/app/namespace.yaml
# Passwords are generated once per cluster and never stored in Git.
kubectl -n shop get secret shop-secrets >/dev/null 2>&1 ||
  kubectl -n shop create secret generic shop-secrets \
    --from-literal=db-password="$(openssl rand -hex 16)" \
    --from-literal=session-key="$(openssl rand -hex 32)"
kubectl -n shop create configmap db-init --from-file=db/init.sql \
  --dry-run=client -o yaml | kubectl apply -f -

for file in k8s/app/*.yaml; do
  envsubst '$PREFIX $TAG' <"$file" | kubectl apply -f -
done
kubectl -n shop rollout status deploy/postgres --timeout=300s
wait_ready
kubectl -n shop get deploy,pods,svc,hpa,pvc -o wide
kubectl get pv shop-postgres-pv
