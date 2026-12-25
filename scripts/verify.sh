#!/usr/bin/env bash
# Check every service, the calls between them, and that data survives a database restart.
source "$(dirname "$0")/lib.sh"
URL=$(app_url)
in_cluster() { # deployment, url -> response body, fetched from inside that pod
  kubectl -n shop exec "deploy/$1" -- python -c \
    "import sys, urllib.request as u; print(u.urlopen(sys.argv[1], timeout=10).read().decode())" "$2"
}

{
  echo "frontend from outside:        $(curl -fsS -o /dev/null -w '%{http_code}' "$URL")"
  echo "frontend -> product-service:  $(in_cluster frontend http://product-service:8000/readyz)"
  echo "frontend -> order-service:    $(in_cluster frontend http://order-service:8000/readyz)"
  echo "order-service -> product-service: $(in_cluster order-service http://product-service:8000/readyz)"

  curl -fsS -o /dev/null -L -d 'product_id=1&quantity=2' "$URL/orders"
  before=$(in_cluster frontend http://order-service:8000/orders)
  [ "$before" != "[]" ] || { echo "FAILED: the order was not saved"; exit 1; }
  echo "order placed through all services: ok"

  kubectl -n shop delete pod -l app=postgres
  kubectl -n shop rollout status deploy/postgres --timeout=120s
  after=$(in_cluster frontend http://order-service:8000/orders)
  [ "$before" = "$after" ] || { echo "FAILED: orders changed after the database restart"; exit 1; }
  echo "orders kept after the database pod was replaced (PV/PVC): ok"
} | tee results/verify.txt
