import subprocess
import os
import json
import tempfile
import random
import string

from dotenv import load_dotenv
load_dotenv()

NAMESPACE = os.getenv("KUBE_NAMESPACE", "desa")
NODEPORT_START = int(os.getenv("KUBE_NODEPORT_START", "30000"))
NODEPORT_END = int(os.getenv("KUBE_NODEPORT_END", "32767"))

# Mapping template ke app-type label di Kubernetes
TEMPLATE_APP_TYPE = {
    "react": "react-nginx",
    "next_js": "nextjs",
}

# Mapping template ke container port
TEMPLATE_CONTAINER_PORT = {
    "react": 8080,
    "next_js": 3000,
}


def _run_kubectl(args: list, capture_output: bool = True) -> subprocess.CompletedProcess:
    """Jalankan perintah kubectl dan kembalikan hasilnya."""
    cmd = ["kubectl"] + args
    return subprocess.run(cmd, capture_output=capture_output, text=True)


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


def _random_suffix(length: int = 6) -> str:
    """Generate random suffix untuk nama container."""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))


def generate_deployment_yaml(name: str, template: str, image: str) -> str:
    """
    Generate YAML Deployment sesuai template type.
    
    Args:
        name: Nama deployment (contoh: 'desa-air-asam')
        template: Tipe template ('react' atau 'next_js')
        image: Docker image tag (contoh: 'kominfomuaraenim/fe:desa-air-asam')
    
    Returns:
        String YAML deployment.
    """
    app_type = TEMPLATE_APP_TYPE.get(template, "react-nginx")
    container_port = TEMPLATE_CONTAINER_PORT.get(template, 8080)

    if template == "react":
        # Template React dengan Nginx (hardened)
        yaml_content = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: {NAMESPACE}
  labels:
    app: {name}
    app-type: {app_type}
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
          env:
            - name: NGINX_PORT
              value: "{container_port}"
          resources:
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
    else:
        # Template Next.js
        container_name = f"container-{_random_suffix(6)}"
        yaml_content = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  namespace: {NAMESPACE}
  labels:
    app: {name}
    app-type: {app_type}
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
          resources:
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
      volumes:
        - name: tmp-storage
          emptyDir: {{}}
        - name: next-cache
          emptyDir: {{}}
"""
    return yaml_content


def generate_service_yaml(name: str, port: int, node_port: int) -> str:
    """
    Generate YAML Service (NodePort) untuk deployment.
    
    Args:
        name: Nama service (sama dengan nama deployment)
        port: Container port yang akan di-expose
        node_port: Port eksternal yang akan dipakai di Node (kosong yang tersedia)
    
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
z

def apply_from_yaml(yaml_content: str) -> None:
    """
    Apply YAML ke Kubernetes menggunakan kubectl apply.
    Menulis ke temporary file lalu menjalankan kubectl apply -f.
    
    Args:
        yaml_content: String konten YAML.
    
    Raises:
        RuntimeError: Jika kubectl apply gagal.
    """
    with tempfile.NamedTemporaryFile(
        mode='w',
        suffix='.yaml',
        delete=False,
        encoding='utf-8'
    ) as tmp_file:
        tmp_file.write(yaml_content)
        tmp_path = tmp_file.name

    try:
        result = _run_kubectl(["apply", "-f", tmp_path], capture_output=True)
        if result.returncode != 0:
            raise RuntimeError(f"kubectl apply gagal:\n{result.stderr}")
        print(f"✅ kubectl apply berhasil:\n{result.stdout.strip()}")
    finally:
        os.unlink(tmp_path)


def rollout_restart(name: str) -> None:
    """
    Lakukan rollout restart pada deployment yang sudah ada.
    
    Args:
        name: Nama deployment (contoh: 'desa-air-asam')
    
    Raises:
        RuntimeError: Jika rollout restart gagal.
    """
    print(f"🔄 Menjalankan rollout restart untuk deployment '{name}'...")
    result = _run_kubectl([
        "rollout", "restart", "deployment",
        "-n", NAMESPACE,
        "-l", f"app={name}"
    ])
    if result.returncode != 0:
        raise RuntimeError(f"Rollout restart gagal:\n{result.stderr}")
    print(f"✅ Rollout restart berhasil untuk '{name}'.")


def apply_deployment(name: str, template: str, image: str) -> None:
    """
    Orkestrasi pembuatan Deployment + Service baru di Kubernetes.
    1. Generate YAML Deployment
    2. Apply Deployment
    3. Cari port tersedia
    4. Generate YAML Service
    5. Apply Service
    
    Args:
        name: Nama deployment (contoh: 'desa-air-asam')
        template: Tipe template ('react' atau 'next_js')
        image: Docker image tag
    """
    container_port = TEMPLATE_CONTAINER_PORT.get(template, 8080)

    # 1. Apply Deployment
    print(f"📄 Membuat Deployment YAML untuk '{name}' (template: {template})...")
    deployment_yaml = generate_deployment_yaml(name, template, image)
    print(f"🚀 Applying Deployment '{name}'...")
    apply_from_yaml(deployment_yaml)
    print(f"✅ Deployment '{name}' berhasil dibuat.")

    # 2. Cari port tersedia & apply Service
    print(f"🔍 Mencari NodePort tersedia...")
    available_port = get_available_port()

    print(f"📄 Membuat Service YAML untuk '{name}' (port: {available_port} → {container_port})...")
    service_yaml = generate_service_yaml(name, container_port, available_port)
    print(f"🚀 Applying Service '{name}'...")
    apply_from_yaml(service_yaml)
    print(f"✅ Service '{name}' berhasil dibuat dengan NodePort {available_port}.")


def kubectl_deploy(name: str, template: str) -> None:
    """
    Entry point utama: periksa keberadaan deployment lalu rollout restart
    atau buat deployment baru beserta servicenya.
    
    Args:
        name: Nama deployment (dari data['name'], contoh: 'desa-air-asam')
        template: Tipe template ('react' atau 'next_js')
    """
    image = f"kominfomuaraenim/fe:{name}"
    print(f"\n☸️  Memproses kubectl deployment untuk '{name}' (image: {image})...")

    if check_deployment_exists(name):
        print(f"🔄 Deployment '{name}' sudah ada → melakukan rollout restart...")
        rollout_restart(name)
    else:
        print(f"🆕 Deployment '{name}' belum ada → membuat deployment dan service baru...")
        apply_deployment(name, template, image)

    print(f"✅ Proses kubectl selesai untuk '{name}'.\n")
