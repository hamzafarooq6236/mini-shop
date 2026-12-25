#!/usr/bin/env bash
# Start the Minikube cluster, or do nothing if it is already running.
source "$(dirname "$0")/lib.sh"
minikube status >/dev/null 2>&1 || minikube start \
  --driver=docker \
  --container-runtime=containerd \
  --kubernetes-version=v1.34.13 \
  --cpus="${MINIKUBE_CPUS:-max}" \
  --memory="${MINIKUBE_MEMORY:-4096}" \
  ${MINIKUBE_ARGS:-}
# metrics-server supplies the CPU numbers the autoscaler needs.
minikube addons enable metrics-server
# It samples every 60s by default; 15s lets the autoscaler react in time for a demo.
kubectl -n kube-system get deploy metrics-server -o json |
  sed 's/--metric-resolution=60s/--metric-resolution=15s/' | kubectl apply -f -
kubectl -n kube-system rollout status deploy/metrics-server --timeout=180s
kubectl get nodes -o wide
