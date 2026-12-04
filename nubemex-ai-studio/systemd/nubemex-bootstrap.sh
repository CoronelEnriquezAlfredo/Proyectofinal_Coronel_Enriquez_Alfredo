#!/usr/bin/env bash
set -u

export KUBECONFIG=/etc/kubernetes/admin.conf
[ -f "$KUBECONFIG" ] || export KUBECONFIG=/home/rocky/.kube/config

echo "[nubemex-bootstrap] Esperando a que responda la API de Kubernetes..."
for i in $(seq 1 60); do
if kubectl get nodes --request-timeout=5s >/dev/null 2>&1; then
echo "[nubemex-bootstrap] API de Kubernetes disponible."
break
fi
sleep 5
done

if [ -f /tmp/nubemex-grafana-dashboard.yaml ]; then
kubectl apply -f /tmp/nubemex-grafana-dashboard.yaml --request-timeout=10s || true
fi

if [ -d /home/rocky/nubemex-ai-gitops/apps/nubemex-ai ]; then
kubectl apply -f /home/rocky/nubemex-ai-gitops/apps/nubemex-ai/ --request-timeout=10s || true
fi

echo "[nubemex-bootstrap] Estado actual de pods y apps:"
kubectl get applications -n argocd --request-timeout=10s || true
kubectl get pods -n ai-apps --request-timeout=10s || true
kubectl get pods -n monitoring --request-timeout=10s || true
