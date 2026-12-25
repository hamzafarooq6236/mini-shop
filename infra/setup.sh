#!/usr/bin/env bash
# Install Docker, kubectl, Minikube and a ready-to-use Jenkins on Ubuntu 24.04 (EC2). Safe to re-run.
#   sudo GITHUB_REPO=https://github.com/<you>/<repo> DOCKERHUB_USER=<you> infra/setup.sh
# It asks for the DockerHub token so the token never lands in your shell history.
set -euo pipefail
cd "$(dirname "$0")/.."
[ "$(id -u)" -eq 0 ] || { echo "run with sudo"; exit 1; }
: "${GITHUB_REPO:?}" "${DOCKERHUB_USER:?}"
# Try the token right away: input is hidden, so a double paste would otherwise only fail in the pipeline.
token_works() {
  printf '{"identifier":"%s","secret":"%s"}' "$DOCKERHUB_USER" "$DOCKERHUB_TOKEN" |
    curl -fsS -o /dev/null -H 'Content-Type: application/json' -d @- https://hub.docker.com/v2/auth/token 2>/dev/null
}
until [ -n "${DOCKERHUB_TOKEN:-}" ] && token_works; do
  [ -z "${DOCKERHUB_TOKEN:-}" ] || echo "DockerHub refused it (${#DOCKERHUB_TOKEN} characters read, a token has about 36). Paste it once."
  read -rsp "DockerHub access token: " DOCKERHUB_TOKEN
  echo
done
echo "DockerHub accepted the token"

MINIKUBE_VERSION=v1.39.0
KUBECTL_VERSION=v1.34.13
PLUGIN_MANAGER_VERSION=2.17.0
export DEBIAN_FRONTEND=noninteractive
fetch() { curl -fsSL --retry 3 "$@"; }

echo "== Docker and tools"
apt-get update -q
apt-get install -yq ca-certificates curl docker.io docker-buildx docker-compose-v2 fontconfig \
  gettext-base git jq openjdk-21-jre-headless openssl
systemctl enable --now docker

echo "== kubectl and Minikube"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
fetch "https://dl.k8s.io/release/$KUBECTL_VERSION/bin/linux/amd64/kubectl" -o "$tmp/kubectl"
echo "$(fetch "https://dl.k8s.io/release/$KUBECTL_VERSION/bin/linux/amd64/kubectl.sha256")  $tmp/kubectl" | sha256sum -c -
mk="https://github.com/kubernetes/minikube/releases/download/$MINIKUBE_VERSION/minikube-linux-amd64"
fetch "$mk" -o "$tmp/minikube"
echo "$(fetch "$mk.sha256" | cut -d' ' -f1)  $tmp/minikube" | sha256sum -c -
install -m 755 "$tmp/kubectl" "$tmp/minikube" /usr/local/bin/

echo "== Jenkins"
fetch https://pkg.jenkins.io/debian-stable/jenkins.io-2026.key -o /etc/apt/keyrings/jenkins.asc
echo "deb [signed-by=/etc/apt/keyrings/jenkins.asc] https://pkg.jenkins.io/debian-stable binary/" \
  >/etc/apt/sources.list.d/jenkins.list
apt-get update -q
# Configure first, so Jenkins never runs with its open setup wizard.
systemctl mask --runtime jenkins
apt-get install -yq jenkins
systemctl unmask --runtime jenkins
usermod -aG docker jenkins

fetch "https://github.com/jenkinsci/plugin-installation-manager-tool/releases/download/$PLUGIN_MANAGER_VERSION/jenkins-plugin-manager-$PLUGIN_MANAGER_VERSION.jar" \
  -o "$tmp/plugins.jar"
java -jar "$tmp/plugins.jar" --war /usr/share/java/jenkins.war \
  --plugin-file jenkins/plugins.txt --plugin-download-directory /var/lib/jenkins/plugins
install -d -o jenkins -g jenkins /var/lib/jenkins/init.groovy.d
install -m 644 jenkins/report-csp.groovy /var/lib/jenkins/init.groovy.d/
install -D -m 644 jenkins/casc.yaml /etc/jenkins/casc.yaml
chown -R jenkins:jenkins /var/lib/jenkins/plugins

if [ -f /etc/jenkins/lab.env ]; then
  JENKINS_ADMIN_PASSWORD=$(sed -n 's/^JENKINS_ADMIN_PASSWORD=//p' /etc/jenkins/lab.env)
fi
JENKINS_ADMIN_PASSWORD=${JENKINS_ADMIN_PASSWORD:-$(openssl rand -hex 12)}
# EC2 instance metadata gives the public address; elsewhere this falls back to localhost.
token=$(curl -fsS -m 2 -X PUT http://169.254.169.254/latest/api/token \
  -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' 2>/dev/null || true)
ip=$(curl -fsS -m 2 http://169.254.169.254/latest/meta-data/public-ipv4 \
  -H "X-aws-ec2-metadata-token: $token" 2>/dev/null || echo localhost)
umask 077
cat >/etc/jenkins/lab.env <<ENV
CASC_JENKINS_CONFIG=/etc/jenkins/casc.yaml
JENKINS_ADMIN_PASSWORD=$JENKINS_ADMIN_PASSWORD
JENKINS_URL=http://$ip:8080/
GITHUB_REPO=$GITHUB_REPO
DOCKERHUB_USER=$DOCKERHUB_USER
DOCKERHUB_TOKEN=$DOCKERHUB_TOKEN
ENV
umask 022
mkdir -p /etc/systemd/system/jenkins.service.d
cat >/etc/systemd/system/jenkins.service.d/lab.conf <<'UNIT'
[Service]
EnvironmentFile=/etc/jenkins/lab.env
Environment="JAVA_OPTS=-Djava.awt.headless=true -Djenkins.install.runSetupWizard=false -Xmx1g"
UNIT
systemctl daemon-reload
systemctl enable jenkins
systemctl restart jenkins

cat <<MSG

Jenkins:  http://$ip:8080   user: admin
Password: sudo grep ADMIN_PASSWORD /etc/jenkins/lab.env
Webhook:  http://$ip:8080/github-webhook/  (GitHub > Settings > Webhooks, type application/json)
MSG
