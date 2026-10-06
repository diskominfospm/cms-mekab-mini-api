from __future__ import annotations
import subprocess
import os
import time
import json
import tempfile
import random
import string
from typing import Optional, List, Dict, Set

from dotenv import load_dotenv
load_dotenv()

NAMESPACE = os.getenv("KUBE_NAMESPACE", "desa")
NODEPORT_START = int(os.getenv("KUBE_NODEPORT_START", "30000"))
NODEPORT_END = int(os.getenv("KUBE_NODEPORT_END", "32767"))
DOCKER_TEMPLATE_REPO = os.getenv("DOCKER_TEMPLATE_REPO", "kominfomuaraenim/cms-mekab-user-fe")


def _run_kubectl(args: list, capture_output: bool = True) -> subprocess.CompletedProcess:
    """Jalankan perintah kubectl dan kembalikan hasilnya."""
    cmd = ["kubectl"] + args
    return subprocess.run(cmd, capture_output=capture_output, text=True)


def _random_suffix(length: int = 6) -> str:
    """Generate random suffix untuk nama container."""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))


# ---------------------------------------------------------------------------
# Cluster Query Helpers
# ---------------------------------------------------------------------------

def check_deployment_exists(name: str) -> bool:
    """
    Cek apakah deployment dengan nama tertentu sudah ada di namespace desa.

    Args:
        name: Nama deployment (contoh: 'desa-air-asam')

    Returns:
        True jika deployment sudah ada, False jika belum.
    """
    result = _run_kubectl(["get", "deployment", name, "-n", NAMESPACE])
    exists = result.returncode == 0
    if exists:
        print(f"☸️  Deployment '{name}' ditemukan di namespace '{NAMESPACE}'.")
    else:
        print(f"☸️  Deployment '{name}' tidak ditemukan di namespace '{NAMESPACE}'.")
    return exists


def get_used_nodeports() -> set:
    """
    Ambil semua NodePort yang sudah digunakan di namespace desa.

    Returns:
        Set berisi port yang sudah terpakai.
    """
    result = _run_kubectl(["get", "services", "-n", NAMESPACE, "-o", "json"])
    if result.returncode != 0:
        print(f"⚠️  Gagal mengambil daftar service: {result.stderr}")
        return set()

    try:
        services_data = json.loads(result.stdout)
        used_ports = set()
        for svc in services_data.get("items", []):
            for port in svc.get("spec", {}).get("ports", []):
                node_port = port.get("nodePort")
                if node_port:
                    used_ports.add(node_port)
        return used_ports
    except json.JSONDecodeError:
        print("⚠️  Gagal parse JSON dari kubectl output.")
        return set()


def get_existing_service_nodeport(name: str) -> Optional[int]:
    """
    Ambil NodePort yang saat ini sudah terpasang pada Service Kubernetes eksis.
    Mencegah alokasi port baru secara tidak perlu saat update deployment desa.
    """
    result = _run_kubectl(["get", "service", name, "-n", NAMESPACE, "-o", "json"])
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout)
        for port in data.get("spec", {}).get("ports", []):
            node_port = port.get("nodePort")
            if node_port:
                return int(node_port)
    except (json.JSONDecodeError, KeyError, ValueError):
        pass
    return None


def get_available_port() -> int:
    """
    Cari NodePort yang belum digunakan secara otomatis.

    Returns:
        Port integer yang tersedia.

    Raises:
        RuntimeError: Jika tidak ada port tersedia di range yang ditentukan.
    """
    used_ports = get_used_nodeports()
    for port in range(NODEPORT_START, NODEPORT_END + 1):
        if port not in used_ports:
            print(f"🔌 Port tersedia: {port}")
            return port
    raise RuntimeError(f"Tidak ada NodePort tersedia di range {NODEPORT_START}-{NODEPORT_END}")


def get_deployments_by_template(template_id: int) -> list:
    """
    Ambil daftar nama deployment yang menggunakan template_id tertentu via Kubernetes label selector.

    Args:
        template_id: ID template dari CMS (e.g. 6)

    Returns:
        List nama deployment (contoh: ['puskesmas-ujanmas', 'desa-air-asam', ...])
    """
    result = _run_kubectl([
        "get", "deployments",
        "-n", NAMESPACE,
        "-l", f"template-id={template_id}",
        "-o", "json"
    ])
    if result.returncode != 0:
        print(f"⚠️  Gagal query deployments dengan template-id={template_id}: {result.stderr}")
        return []

    try:
        data = json.loads(result.stdout)
        names = [item["metadata"]["name"] for item in data.get("items", [])]
        print(f"🔍 Ditemukan {len(names)} deployment dengan template-id={template_id}: {names}")
        return names
    except (json.JSONDecodeError, KeyError):
        print("⚠️  Gagal parse output kubectl get deployments.")
        return []


# ---------------------------------------------------------------------------
# YAML Generators
# ---------------------------------------------------------------------------

def _build_env_block_next(
    village_id: str,
    name: str,
    domain: str,
    chatbot_id: str,
    container_port: int,
    api_url: str,
    chatbot_base_url: str,
    gmaps_api_key: str,
    google_analytics_id: str,
) -> str:
    """
    Bangun blok env YAML untuk template Next.js (NEXT_PUBLIC_* prefix).
    Semua nilai berasal dari parameter runtime — tidak ada nilai yang
    di-hardcode di dalam image Docker.
    """
    from src.Domain.Apps.Traefik import sanitize_domain
    clean_domain = sanitize_domain(domain)
    domain_url = f"https://{clean_domain}"

    return f"""          env:
            - name: VILLAGE_ID
              value: "{village_id}"
            - name: VILLAGE_NAME
              value: "{name}"
            - name: DOMAIN_URL
              value: "{domain_url}"
            - name: API_URL
              value: "{api_url}"
            - name: CHATBOT_BASE_URL
              value: "{chatbot_base_url}"
            - name: CHATBOT_ID
              value: "{chatbot_id}"
            - name: GMAPS_API_KEY
              value: "{gmaps_api_key}"
            - name: GOOGLE_ANALYTICS_ID
              value: "{google_analytics_id}"
            - name: NEXT_PUBLIC_API_URL
              value: "{api_url}"
            - name: NEXT_PUBLIC_DOMAIN_URL
              value: "{domain_url}"
            - name: NEXT_PUBLIC_VILLAGE_ID
              value: "{village_id}"
            - name: NEXT_PUBLIC_VILLAGE_NAME
              value: "{name}"
            - name: NEXT_PUBLIC_CHATBOT_BASE_URL
              value: "{chatbot_base_url}"
            - name: NEXT_PUBLIC_CHATBOT_ID
              value: "{chatbot_id}"
            - name: NEXT_PUBLIC_GMAPS_API_KEY
              value: "{gmaps_api_key}"
            - name: NEXT_PUBLIC_GOOGLE_ANALYTICS_ID
              value: "{google_analytics_id}"
            - name: ALLOWED_HOSTS
              value: "{clean_domain}"
            - name: PORT
              value: "{container_port}"
"""


def _build_env_block_react(
    village_id: str,
    name: str,
    domain: str,
    chatbot_id: str,
    container_port: int,
    api_url: str,
    chatbot_base_url: str,
    gmaps_api_key: str,
    google_analytics_id: str,
) -> str:
    """
    Bangun blok env YAML untuk template React/Vite (VITE_* prefix).
    Nilai-nilai ini diinjeksi ke Pod saat container start — bukan saat build image.
    """
    from src.Domain.Apps.Traefik import sanitize_domain
    clean_domain = sanitize_domain(domain)
    domain_url = f"https://{clean_domain}"

    return f"""          env:
            - name: VILLAGE_ID
              value: "{village_id}"
            - name: VILLAGE_NAME
              value: "{name}"
            - name: DOMAIN_URL
              value: "{domain_url}"
            - name: API_URL
              value: "{api_url}"
            - name: CHATBOT_BASE_URL
              value: "{chatbot_base_url}"
            - name: CHATBOT_ID
              value: "{chatbot_id}"
            - name: VITE_API_URL
              value: "{api_url}"
            - name: VITE_DOMAIN_URL
              value: "{domain_url}"
            - name: VITE_VILLAGE_ID
              value: "{village_id}"
            - name: VITE_VILLAGE_NAME
              value: "{name}"
            - name: VITE_CHATBOT_BASE_URL
              value: "{chatbot_base_url}"
            - name: VITE_CHATBOT_ID
              value: "{chatbot_id}"
            - name: VITE_GMAPS_API_KEY
              value: "{gmaps_api_key}"
            - name: VITE_GOOGLE_ANALYTICS_ID
              value: "{google_analytics_id}"
            - name: ALLOWED_HOSTS
              value: "{clean_domain}"
            - name: NGINX_PORT
              value: "{container_port}"
"""


def generate_deployment_yaml(
    name: str,
    framework: str,
    image: str,
    template_id: int,
    village_id: str,
    domain: str,
    chatbot_id: str,
) -> str:
    """
    Generate YAML Deployment sesuai framework template dengan Safe Runtime Env Injection.
    Image ditentukan dari template registry (bukan per nama desa).
    Semua data desa diinjeksi langsung ke Pod spec — tidak disimpan di dalam image.

    Args:
        name: Nama deployment (contoh: 'puskesmas-ujanmas')
        framework: 'next_js' atau 'react'
        image: Docker image tag dari template registry (contoh: 'kominfomuaraenim/cms-mekab-user-fe:template-6')
        template_id: ID template dari CMS (untuk Kubernetes label selector)
        village_id: ID desa dari CMS
        domain: Domain website desa
        chatbot_id: ID chatbot desa

    Returns:
        String YAML deployment.
    """
    api_url = os.getenv("DEFAULT_API_URL", "https://desa-api.muaraenimkab.go.id")
    chatbot_base_url = os.getenv("DEFAULT_CHATBOT_BASE_URL", "https://aruna-ai.muaraenimkab.go.id")
    default_chatbot_id = os.getenv("DEFAULT_CHATBOT_ID", "57101eb8-d89c-4c6b-b6e2-4c299565e498")
    gmaps_api_key = os.getenv("DEFAULT_GMAPS_API_KEY", "")
    google_analytics_id = os.getenv("DEFAULT_GA_ID", "")

    # Fallback chatbot_id jika kosong / None
    if not chatbot_id or str(chatbot_id).strip() in ("", "None", "null", "none"):
        chatbot_id = default_chatbot_id

    if framework == "next_js":
        container_port = 3000
        app_type = "nextjs"
        env_block = _build_env_block_next(
            village_id, name, domain, chatbot_id, container_port,
            api_url, chatbot_base_url, gmaps_api_key, google_analytics_id,
        )
        container_name = f"container-{_random_suffix(6)}"
        yaml_content = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: {NAMESPACE}
  labels:
    app: {name}
    app-type: {app_type}
    template-id: "{template_id}"
    template-type: "template_next"
spec:
  replicas: 1
  revisionHistoryLimit: 10
  progressDeadlineSeconds: 600
  selector:
    matchLabels:
      app: {name}
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 25%
      maxUnavailable: 25%
  template:
    metadata:
      labels:
        app: {name}
        template-id: "{template_id}"
    spec:
      automountServiceAccountToken: false
      restartPolicy: Always
      dnsPolicy: ClusterFirst
      schedulerName: default-scheduler
      terminationGracePeriodSeconds: 30
      securityContext:
        fsGroup: 1000
      serviceAccountName: default
      containers:
        - name: {container_name}
          image: {image}
          imagePullPolicy: Always
          ports:
            - containerPort: {container_port}
              protocol: TCP
{env_block}          resources:
            limits:
              cpu: 500m
              memory: 512Mi
            requests:
              cpu: 100m
              memory: 100Mi
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop:
                - ALL
            readOnlyRootFilesystem: true
            runAsNonRoot: true
            runAsUser: 1000
          terminationMessagePath: /dev/termination-log
          terminationMessagePolicy: File
          volumeMounts:
            - mountPath: /tmp
              name: tmp-storage
            - mountPath: /app/.next/cache
              name: next-cache
            - mountPath: /app/public
              name: public-storage
      volumes:
        - name: tmp-storage
          emptyDir: {{}}
        - name: next-cache
          emptyDir: {{}}
        - name: public-storage
          emptyDir: {{}}
"""
    else:
        # React / Vite dengan Nginx (hardened)
        container_port = 8080
        app_type = "react-nginx"
        env_block = _build_env_block_react(
            village_id, name, domain, chatbot_id, container_port,
            api_url, chatbot_base_url, gmaps_api_key, google_analytics_id,
        )
        yaml_content = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: {NAMESPACE}
  labels:
    app: {name}
    app-type: {app_type}
    template-id: "{template_id}"
    template-type: "template_react"
spec:
  replicas: 1
  revisionHistoryLimit: 10
  progressDeadlineSeconds: 600
  selector:
    matchLabels:
      app: {name}
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 25%
      maxUnavailable: 25%
  template:
    metadata:
      labels:
        app: {name}
        template-id: "{template_id}"
    spec:
      automountServiceAccountToken: false
      restartPolicy: Always
      dnsPolicy: ClusterFirst
      schedulerName: default-scheduler
      terminationGracePeriodSeconds: 30
      securityContext:
        fsGroup: 1000
      containers:
        - name: fe
          image: {image}
          imagePullPolicy: Always
          ports:
            - containerPort: {container_port}
              protocol: TCP
{env_block}          resources:
            limits:
              cpu: 500m
              memory: 512Mi
            requests:
              cpu: 100m
              memory: 100Mi
          securityContext:
            allowPrivilegeEscalation: false
            capabilities:
              drop:
                - ALL
            readOnlyRootFilesystem: true
            runAsNonRoot: true
            runAsUser: 101
          terminationMessagePath: /dev/termination-log
          terminationMessagePolicy: File
          volumeMounts:
            - mountPath: /tmp
              name: tmp-storage
            - mountPath: /usr/share/nginx/html/env-config.js
              name: env-config-vol
              subPath: env-config.js
            - mountPath: /var/cache/nginx
              name: nginx-cache
            - mountPath: /var/run
              name: nginx-run
            - mountPath: /var/log/nginx
              name: nginx-log
            - mountPath: /etc/nginx/conf.d/default.conf
              name: nginx-conf-vol
              subPath: default.conf
      volumes:
        - name: tmp-storage
          emptyDir: {{}}
        - name: env-config-vol
          emptyDir: {{}}
        - name: nginx-cache
          emptyDir: {{}}
        - name: nginx-run
          emptyDir: {{}}
        - name: nginx-log
          emptyDir: {{}}
        - name: nginx-conf-vol
          configMap:
            defaultMode: 420
            name: hardened-nginx-config
"""
    return yaml_content


def generate_service_yaml(name: str, port: int, node_port: int) -> str:
    """
    Generate YAML Service (NodePort) untuk deployment (mode Caddy).

    Args:
        name: Nama service (sama dengan nama deployment)
        port: Container port yang akan di-expose
        node_port: Port eksternal yang akan dipakai di Node

    Returns:
        String YAML service.
    """
    yaml_content = f"""apiVersion: v1
kind: Service
metadata:
  name: {name}
  namespace: {NAMESPACE}
  labels:
    app: {name}
spec:
  type: NodePort
  selector:
    app: {name}
  ports:
    - name: http
      protocol: TCP
      port: {port}
      targetPort: {port}
      nodePort: {node_port}
  sessionAffinity: None
  externalTrafficPolicy: Cluster
"""
    return yaml_content


def generate_service_clusterip_yaml(name: str, port: int) -> str:
    """
    Generate YAML Service (ClusterIP) untuk deployment pada Ingress Controller (seperti Traefik).

    Args:
        name: Nama service (sama dengan nama deployment)
        port: Container port yang akan di-expose

    Returns:
        String YAML service.
    """
    yaml_content = f"""apiVersion: v1
kind: Service
metadata:
  name: {name}
  namespace: {NAMESPACE}
  labels:
    app: {name}
spec:
  type: ClusterIP
  selector:
    app: {name}
  ports:
    - name: http
      protocol: TCP
      port: {port}
      targetPort: {port}
"""
    return yaml_content


# ---------------------------------------------------------------------------
# Apply Helpers
# ---------------------------------------------------------------------------

def apply_from_file(file_path: str) -> None:
    """
    Apply YAML ke Kubernetes dari file yang tersimpan.

    Args:
        file_path: Path absolut/relatif ke file YAML.

    Raises:
        RuntimeError: Jika kubectl apply gagal.
    """
    try:
        result = _run_kubectl(["apply", "-f", file_path], capture_output=True)
        if result.returncode != 0:
            raise RuntimeError(f"kubectl apply gagal:\n{result.stderr}")
        print(f"✅ kubectl apply berhasil:\n{result.stdout.strip()}")
    except Exception as e:
        raise RuntimeError(f"Gagal menjalankan kubectl untuk {file_path}: {e}")


def rollout_restart(name: str) -> None:
    """
    Lakukan rollout restart pada satu deployment.

    Args:
        name: Nama deployment (contoh: 'puskesmas-ujanmas')

    Raises:
        RuntimeError: Jika rollout restart gagal.
    """
    print(f"🔄 Rollout restart deployment '{name}'...")
    result = _run_kubectl([
        "rollout", "restart", "deployment",
        "-n", NAMESPACE,
        "-l", f"app={name}"
    ])
    if result.returncode != 0:
        raise RuntimeError(f"Rollout restart gagal:\n{result.stderr}")
    print(f"✅ Rollout restart berhasil untuk '{name}'.")


def batch_rollout_restart_by_template(
    template_id: int,
    batch_size: int = 10,
    delay_seconds: int = 4,
) -> dict:
    """
    Safe Batching Rollout Restart untuk seluruh deployment yang menggunakan template_id tertentu.

    Deployment di-restart secara bertahap (per batch) dengan jeda antar batch
    untuk mencegah lonjakan CPU/RAM pada server Kubernetes.

    Args:
        template_id: ID template dari CMS yang baru saja diupdate
        batch_size: Jumlah deployment yang di-restart per gelombang (default: 10)
        delay_seconds: Jeda waktu (detik) antar gelombang restart (default: 4)

    Returns:
        Dict berisi total, success, failed deployment counts.
    """
    deployments = get_deployments_by_template(template_id)
    total = len(deployments)

    if total == 0:
        print(f"ℹ️  Tidak ada deployment aktif dengan template-id={template_id}. Skip rollout.")
        return {"total": 0, "success": 0, "failed": 0}

    print(f"🚀 Memulai Safe Batch Rollout Restart untuk {total} deployment (template-id={template_id})")
    print(f"   ⚙️  Konfigurasi: batch_size={batch_size}, delay={delay_seconds}s antar batch")

    success_count = 0
    failed_count = 0
    failed_names = []

    for batch_num, i in enumerate(range(0, total, batch_size), start=1):
        batch = deployments[i:i + batch_size]
        batch_end = min(i + batch_size, total)
        print(f"\n📦 Batch {batch_num}: Restart deployment {i + 1}–{batch_end} dari {total}...")

        for dep_name in batch:
            try:
                rollout_restart(dep_name)
                success_count += 1
            except RuntimeError as e:
                print(f"❌ Gagal restart '{dep_name}': {e}")
                failed_count += 1
                failed_names.append(dep_name)

        # Jeda antar batch — kecuali batch terakhir
        if batch_end < total:
            print(f"⏳ Menunggu {delay_seconds} detik sebelum batch berikutnya...")
            time.sleep(delay_seconds)

    print(f"\n✅ Batch Rollout selesai: {success_count} berhasil, {failed_count} gagal dari {total} total.")
    if failed_names:
        print(f"⚠️  Deployment gagal di-restart: {failed_names}")

    return {
        "total": total,
        "success": success_count,
        "failed": failed_count,
        "failed_names": failed_names,
    }


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def apply_deployment(
    name: str,
    framework: str,
    image: str,
    template_id: int,
    village_id: str,
    domain: str,
    chatbot_id: str,
) -> Optional[int]:
    """
    Orkestrasi pembuatan Deployment + Service baru di Kubernetes.
    1. Generate YAML Deployment dengan Safe Env Injection
    2. Cari port tersedia (jika mode caddy/NodePort)
    3. Generate YAML Service (NodePort atau ClusterIP)
    4. Gabungkan & simpan permanent di folder deployments/{name}/{name}.yaml
    5. Apply file tersebut ke cluster

    Args:
        name: Nama deployment (contoh: 'puskesmas-ujanmas')
        framework: 'next_js' atau 'react'
        image: Docker image tag dari template registry
        template_id: ID template dari CMS (untuk Kubernetes label selector)
        village_id: ID desa dari CMS
        domain: Domain website desa
        chatbot_id: ID chatbot desa

    Returns:
        int | None: NodePort jika mode caddy/NodePort, None jika mode traefik/ClusterIP
    """
    from src.Domain.Apps.TemplateStore import FRAMEWORK_PORTS
    container_port = FRAMEWORK_PORTS.get(framework, 8080)
    driver = os.getenv("REVERSE_PROXY_DRIVER", "caddy")

    print(f"📄 Membuat definisi Deployment untuk '{name}' (framework: {framework}, template_id: {template_id})...")
    deployment_yaml = generate_deployment_yaml(
        name=name,
        framework=framework,
        image=image,
        template_id=template_id,
        village_id=str(village_id),
        domain=domain,
        chatbot_id=str(chatbot_id),
    )

    if driver == "traefik":
        print(f"📄 Driver 'traefik' terdeteksi → Membuat Service ClusterIP (port: {container_port})...")
        service_yaml = generate_service_clusterip_yaml(name, container_port)
        available_port = None
    else:
        # Periksa apakah service desa sudah memiliki NodePort eksis
        existing_port = get_existing_service_nodeport(name)
        if existing_port:
            print(f"🔄 NodePort eksis ditemukan untuk '{name}': {existing_port} (Port Tetap Stabil)")
            available_port = existing_port
        else:
            print(f"🔍 Driver '{driver}' terdeteksi → Mencari NodePort baru tersedia...")
            available_port = get_available_port()

        print(f"📄 Membuat definisi Service NodePort untuk '{name}' (port: {available_port} → {container_port})...")
        service_yaml = generate_service_yaml(name, container_port, available_port)

    # Gabungkan menjadi satu file YAML
    full_yaml = f"{deployment_yaml}\n---\n{service_yaml}"

    # Simpan YAML di folder /deployments/{name}/
    output_dir = f"./deployments/{name}"
    os.makedirs(output_dir, exist_ok=True)
    yaml_path = os.path.join(output_dir, f"{name}.yaml")

    with open(yaml_path, "w", encoding="utf-8") as f:
        f.write(full_yaml)

    print(f"💾 File konfigurasi disimpan permanen di: {yaml_path}")

    # Apply ke cluster dari file fisik
    print(f"🚀 Applying Deployment & Service untuk '{name}' ke Kubernetes...")
    apply_from_file(yaml_path)

    return available_port


def kubectl_deploy(
    name: str,
    template_id: int,
    village_id: str,
    domain: str,
    chatbot_id: str,
) -> Optional[int]:
    """
    Entry point utama: periksa keberadaan deployment lalu rollout restart
    atau buat deployment baru beserta servicenya.

    Image ditentukan dari template registry berdasarkan template_id — bukan dari nama desa.
    Semua data desa diinjeksi ke Pod secara runtime (Safe Env Injection).

    Args:
        name: Nama deployment (dari data site, contoh: 'puskesmas-ujanmas')
        template_id: ID template dari CMS (e.g. 6)
        village_id: ID desa dari CMS
        domain: Domain website desa
        chatbot_id: ID chatbot desa

    Returns:
        int  → NodePort yang baru dialokasikan (deployment baru, mode Caddy)
        None → deployment sudah ada (rollout restart) atau mode Traefik ClusterIP
    """
    from src.Domain.Apps.TemplateStore import template_store

    # Ambil image dan framework dari template registry
    image = template_store.get_image_tag(template_id)
    framework = template_store.get_framework(template_id)

    print(f"\n☸️  Memproses kubectl deployment untuk '{name}'")
    print(f"   📦 Image: {image}")
    print(f"   🔧 Framework: {framework}")
    print(f"   🏷️  Template ID: {template_id}")

    if check_deployment_exists(name):
        print(f"🔄 Deployment '{name}' sudah ada → memperbarui manifest YAML & rollout restart...")
        node_port = apply_deployment(
            name=name,
            framework=framework,
            image=image,
            template_id=template_id,
            village_id=village_id,
            domain=domain,
            chatbot_id=chatbot_id,
        )
        rollout_restart(name)
        print(f"✅ Proses kubectl selesai untuk '{name}'.\n")
        return node_port
    else:
        print(f"🆕 Deployment '{name}' belum ada → membuat deployment dan service baru...")
        node_port = apply_deployment(
            name=name,
            framework=framework,
            image=image,
            template_id=template_id,
            village_id=village_id,
            domain=domain,
            chatbot_id=chatbot_id,
        )
        print(f"✅ Proses kubectl selesai untuk '{name}'.\n")
        return node_port
