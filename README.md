```markdown
# 🚀 NubeMex AI Studio — Clúster Kubernetes ARM64 en Mini-Rack 3D

<div align="center">

**Infraestructura física modular impresa en 3D • Kubernetes `v1.30.14` + `containerd` `2.4.2` en `Rocky Linux 9.8` (`aarch64`)**  
**Inferencia local con Ollama (`qwen2.5:0.5b`) • Persistencia con PostgreSQL & Redis • Observabilidad con Prometheus, Loki & Grafana**

</div>

---

## 👤 Autor y Datos del Proyecto

* **Nombre:** Alfredo Coronel Enríquez
* **Fecha de nacimiento:** 24 de noviembre de 2003
* **GitHub:** `CoronelEnriquezAlfredo`
* **Institución y carrera:** Ingeniería en Computación — Facultad de Ingeniería, Universidad Nacional Autónoma de México (UNAM)
* **Repositorio:** `Proyectofinal_Coronel_Enriquez_Alfredo` / `nubemex-ai-studio`

---

## 🧩 Arquitectura y Funcionamiento

NubeMex AI Studio corre sobre un **mini-rack modular impreso en 3D** (rieles estructurales en filamento blanco y charolas frontales en filamento magenta) con **3 nodos ARM64 (`aarch64`)** interconectados mediante un **switch Ethernet TP-Link de 5 puertos**, arranque automático con `systemd` en el nodo maestro y dos namespaces principales: `ai-apps` (aplicaciones, IA local, base de datos y caché) y `monitoring` (observabilidad).

| Componente / Nodo | Rol / Puerto | Dirección / Ubicación | Función en el Clúster |
| :--- | :--- | :--- | :--- |
| **`k8s-master`** | Control Plane | `192.168.137.147` | API Server, `Rocky Linux 9.8`, `containerd 2.4.2`, `Kubernetes v1.30.14` y `nubemex-bootstrap.service`. |
| **`k8s-worker1`** | Worker Node | `192.168.137.146` | Ejecución de cargas de trabajo, bases de datos y pods de aplicación. |
| **`k8s-worker2`** | Worker Node | `192.168.137.243` | Ejecución de microservicios, worker asíncrono e inferencia local con **Ollama (`qwen2.5:0.5b`)**. |
| **`frontend-service`** | `:8080` (Svc `:80`) | Namespace `ai-apps` | Portal web de NubeMex AI Studio y proxy hacia los servicios internos. |
| **`auth-billing-service`** | `:8001` | Namespace `ai-apps` | Registro/inicio de sesión, planes y créditos persistidos en **PostgreSQL**. |
| **`ai-gateway-service`** | `:8002` | Namespace `ai-apps` | Envía peticiones de generación/chat a **Ollama** (`/api/generate`) usando `qwen2.5:0.5b`. |
| **`mail-service`** | `:8003` | Namespace `ai-apps` | Bandeja de entrada y registro/envío de correos en **PostgreSQL**. |
| **`bot-web` & `ai-worker`** | `:8080` / worker | Namespace `ai-apps` | Interfaz auxiliar y trabajador asíncrono integrados con **PostgreSQL**, **Redis** y **Ollama**. |
| **`ollama` (`:11434`)** | `:11434` | Namespace `ai-apps` | Motor de inferencia local en ARM64 con el modelo `qwen2.5:0.5b`. |
| **`postgres` & `redis`** | `:5432` / `:6379` | Namespace `ai-apps` | Base de datos relacional y caché/colas en memoria. |
| **`Prometheus`, `Loki`, `Promtail` & `Grafana`** | Observabilidad | Namespace `monitoring` | Métricas (`/metrics` vía `ServiceMonitor`), logs centralizados y tablero **`nubemex-ai-studio-obs`**. |

---

## ⚙️ Configuración y Despliegue (Todo en Uno)

```bash
# 1. Preparar kernel y red en los 3 nodos (k8s-master, k8s-worker1, k8s-worker2)
sudo swapoff -a && sudo sed -i '/ swap / s/^/#/' /etc/fstab
cat << 'EOF' | sudo tee /etc/modules-load.d/k8s.conf
overlay
br_netfilter
EOF
sudo modprobe overlay && sudo modprobe br_netfilter
cat << 'EOF' | sudo tee /etc/sysctl.d/k8s.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system

# 2. Verificar nodos, servicio de arranque systemd y estado de namespaces
kubectl get nodes -o wide
systemctl is-enabled nubemex-bootstrap.service
kubectl get pods,svc -n ai-apps -o wide
kubectl get pods -n monitoring

# 3. Asegurar el modelo qwen2.5:0.5b en Ollama
OLLAMA_POD=$(kubectl get pod -n ai-apps -l app=ollama -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n ai-apps "$OLLAMA_POD" -- ollama pull qwen2.5:0.5b
kubectl exec -n ai-apps "$OLLAMA_POD" -- ollama list

# 4. Crear/actualizar ConfigMap con el código fuente y dependencias
kubectl create configmap nubemex-py-code -n ai-apps \
  --from-file=requirements.txt=/home/rocky/nubemex-ai-app/requirements.txt \
  --from-file=telemetry.py=/home/rocky/nubemex-ai-app/telemetry.py \
  --from-file=frontend_app.py=/home/rocky/nubemex-ai-app/services/frontend/app.py \
  --from-file=auth_app.py=/home/rocky/nubemex-ai-app/services/auth-billing/app.py \
  --from-file=ai_app.py=/home/rocky/nubemex-ai-app/services/ai-gateway/app.py \
  --from-file=mail_app.py=/home/rocky/nubemex-ai-app/services/mail-service/app.py \
  --dry-run=client -o yaml | kubectl apply -f -

# 5. Desplegar los 4 microservicios con python:3.12-slim (1 réplica y 1 contenedor por pod)
for item in "frontend-service:frontend:frontend_app.py:8080" "auth-billing-service:auth-billing:auth_app.py:8001" "ai-gateway-service:ai-gateway:ai_app.py:8002" "mail-service:mail-service:mail_app.py:8003"; do
  IFS=":" read -r dep lbl scr prt <<< "$item"
  cat << EOF | kubectl apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: ${dep}
  namespace: ai-apps
spec:
  replicas: 1
  selector:
    matchLabels:
      app: ${lbl}
  template:
    metadata:
      labels:
        app: ${lbl}
    spec:
      containers:
      - name: app
        image: python:3.12-slim
        imagePullPolicy: IfNotPresent
        command: ["/bin/sh", "-c"]
        args:
        - "mkdir -p /app && cp /code/requirements.txt /code/telemetry.py /code/${scr} /app/ && pip install --no-cache-dir -r /app/requirements.txt && python -u /app/${scr}"
        ports:
        - containerPort: ${prt}
        env:
        - name: PORT
          value: "${prt}"
        - name: POSTGRES_HOST
          value: "postgres.ai-apps.svc.cluster.local"
        - name: REDIS_HOST
          value: "redis.ai-apps.svc.cluster.local"
        - name: OLLAMA_URL
          value: "[http://ollama.ai-apps.svc.cluster.local:11434](http://ollama.ai-apps.svc.cluster.local:11434)"
        - name: OLLAMA_MODEL
          value: "qwen2.5:0.5b"
        envFrom:
        - secretRef:
            name: postgres-credentials
        volumeMounts:
        - name: py-code
          mountPath: /code
      volumes:
      - name: py-code
        configMap:
          name: nubemex-py-code
EOF
done

```

### Acceso Local a la Web vía Túnel SSH (PowerShell)

```powershell
$ip = (ssh k8s-master "kubectl get svc frontend-service -n ai-apps -o jsonpath='{.spec.clusterIP}'").Trim()
ssh -L 8080:${ip}:80 k8s-master -N

```

Abrir en el navegador: **`http://localhost:8080`**

---

## 🛠️ Incidencias Resueltas

* **`ImagePullBackOff` / `ErrImagePull**`: Se evita usando `python:3.12-slim` con `imagePullPolicy: IfNotPresent` y montando los scripts desde el `ConfigMap` `nubemex-py-code`.
* **`spec.selector: field is immutable`**: Al modificar etiquetas de selector en un `Deployment`, se elimina y recrea el `Deployment`.
* **`Connection refused` en `localhost:8080**`: Se confirma antes de abrir el túnel que el pod de `frontend-service` esté `1/1 Running` y tenga `ENDPOINTS` activos.
* **Saltos de línea CRLF (`\r`) desde PowerShell**: Al enviar scripts multilínea a `bash` por SSH, se limpian con `($cmd -replace "`r", "")`.

```

```
