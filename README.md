# Mini Shop: CI/CD, scaling and monitoring for a microservices app

CSC336 lab project. Three Flask services and PostgreSQL, built and tested by Jenkins, deployed to
Minikube on AWS EC2, and monitored with Prometheus and Grafana.

- Code: https://github.com/hamzafarooq6236/mini-shop
- Images: `hamzafarooq6236/shop-frontend`, `hamzafarooq6236/shop-product-service`, `hamzafarooq6236/shop-order-service` on DockerHub

```
 browser ──> frontend ──> product-service ──> PostgreSQL (PV/PVC)
                │               ▲                  ▲
                └────> order-service ──────────────┘
                        reserves stock
```

| Service | Job | Endpoints |
|---|---|---|
| `frontend` | Web page | `/`, `POST /products`, `POST /orders` |
| `product-service` | Catalogue and stock | `/products`, `/products/<id>/reserve`, `/products/<id>/release` |
| `order-service` | Orders; reserves stock through `product-service` | `/orders` |

Each service also has `/healthz` and `/metrics`. The two with a database also have `/readyz`.

## Run it on your computer

```bash
docker compose up --build      # http://localhost:8000
```

Unit tests, for each folder in `services/`:

```bash
pip install -r requirements-dev.txt && pytest
```

## Run the full pipeline on AWS

**1. GitHub and DockerHub.** Push this folder to a public GitHub repository. On DockerHub, create an
access token with Read and Write permission.

**2. EC2 instance.** The default `m7i-flex.large` (2 vCPU, 8 GB) is the largest type the AWS Free plan
allows. It costs about $0.10 an hour in Mumbai, plus disk and public address. Stop it when you are not using it.

```bash
aws cloudformation deploy --stack-name mini-shop --template-file infra/ec2.yaml \
  --parameter-overrides KeyName=<key pair> MyCidr=<your public IP>/32
aws cloudformation describe-stacks --stack-name mini-shop --query "Stacks[0].Outputs"
```

**3. Jenkins.** SSH in as `ubuntu`, then:

```bash
git clone https://github.com/<you>/<repo> && cd <repo>
sudo GITHUB_REPO=https://github.com/<you>/<repo> DOCKERHUB_USER=<you> infra/setup.sh
```

This installs Docker, Minikube, Jenkins, the plugins, the DockerHub credential and the `mini-shop` job.

**4. Webhook.** In the GitHub repository open Settings > Webhooks > Add webhook. Use the URL
`http://<public IP>:8080/github-webhook/`, content type `application/json`, and the push event.

**5. Run.** Push a commit, or press *Build Now* in Jenkins. After the first run the button becomes
*Build with Parameters*, where you can change the cleanup delay.

**6. Open the app and dashboards.** Minikube is reachable only from the instance, so use an SSH tunnel:

```bash
ssh -L 30080:192.168.49.2:30080 -L 30300:192.168.49.2:30300 -L 30900:192.168.49.2:30900 ubuntu@<public IP>
```

| What | Address |
|---|---|
| Mini Shop | http://localhost:30080 |
| Grafana | http://localhost:30300 (user `admin`) |
| Prometheus | http://localhost:30900 |

The Grafana password is generated at deploy time. Read it on the instance:

```bash
sudo -u jenkins -H kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.password}' | base64 -d
```

They stay up for `CLEANUP_DELAY_MINUTES` (15 by default) after the load test. Raise it when you need more
time for screenshots.

**7. Remove everything.** `aws cloudformation delete-stack --stack-name mini-shop`

## Where each requirement is met

| # | Requirement | Where |
|---|---|---|
| 1 | Fetch from GitHub, webhook, repository info | `Jenkinsfile` *Code Fetch*, `jenkins/casc.yaml` |
| 2 | Build each service in a Docker agent, stop on failure | `Jenkinsfile` *Code Build* |
| 3 | pytest unit tests, published results | `services/*/tests`, *Unit Tests* |
| 4 | Dockerfiles, tags, DockerHub push | `services/*/Dockerfile`, *Docker Images* |
| 5 | Selenium tests, HTML report, failure screenshots | `tests/functional`, *Functional Tests* |
| 6a | Deployments, Services, PV and PVC, checks | `k8s/app`, `scripts/deploy.sh`, `scripts/verify.sh` |
| 6b | HPA, CPU requests and limits, scaling demo | `k8s/app/hpa.yaml`, `scripts/load-test.sh` |
| 6c | Pod failure and recovery | `scripts/fault-test.sh` |
| 6d | Rolling update without downtime | `scripts/rolling-update.sh` |
| 7a, 7b | Prometheus, Grafana, dashboard | `k8s/monitoring`, `scripts/deploy-monitoring.sh` |
| 7c | Locust load levels, before and after scaling | `load/locustfile.py`, `scripts/load-test.sh` |
| 8 | Delay, then remove containers, images and resources | *Cleanup*, `scripts/cleanup.sh` |

The written report is in `docs/report.docx`.

Every measurement script writes to `results/`, which Jenkins archives with the build.
