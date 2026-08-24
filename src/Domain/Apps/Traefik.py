from __future__ import annotations
import os
import subprocess
from typing import Union, Optional
from dotenv import load_dotenv

from src.Domain.Apps.TemplateStore import FRAMEWORK_PORTS

load_dotenv()

NAMESPACE = os.getenv("KUBE_NAMESPACE", "desa")
TRAEFIK_ENTRYPOINTS = os.getenv("TRAEFIK_ENTRYPOINTS", "web,websecure")
TRAEFIK_TLS_SECRET = os.getenv("TRAEFIK_TLS_SECRET", "")


def sanitize_domain(domain: str) -> str:
    """
    Membersihkan input domain dari protokol (http://, https://),
    trailing slash, path, port, dan whitespace.

    Contoh:
        'https://puskesmas-ujanmas.muaraenimkab.go.id/' -> 'puskesmas-ujanmas.muaraenimkab.go.id'
        'http://desa-air-asam.id/subpath' -> 'desa-air-asam.id'
        '  desa-muaralawai.muaraenimkab.go.id  ' -> 'desa-muaralawai.muaraenimkab.go.id'
    """
    if not domain:
        return ""
    clean = str(domain).strip()
    if clean.startswith("https://"):
        clean = clean[len("https://"):]
    elif clean.startswith("http://"):
        clean = clean[len("http://"):]
    # Ambil hostname saja (hapus trailing path atau port jika ada)
    clean = clean.split("/")[0].split(":")[0].strip()
    return clean


def generate_ingress_yaml(name: str, domain: str, template_or_framework: Union[str, int]) -> str:
    """
    Generate YAML Ingress Kubernetes yang sesuai standar Traefik Ingress Controller di K3s/K8s.

    Args:
        name: Nama deployment/service (contoh: 'puskesmas-ujanmas')
        domain: Domain (bisa dengan https:// atau tanpa)
        template_or_framework: String framework ('next_js', 'react') atau template_id integer

    Returns:
        String YAML Ingress.
    """
    clean_domain = sanitize_domain(domain)

    # Resolusi port backend
    if isinstance(template_or_framework, int):
        from src.Domain.Apps.TemplateStore import template_store
        container_port = template_store.get_container_port(template_or_framework)
    elif str(template_or_framework) in FRAMEWORK_PORTS:
        container_port = FRAMEWORK_PORTS[str(template_or_framework)]
    elif "next" in str(template_or_framework).lower():
        container_port = 3000
    else:
        container_port = 8080

    # Blok TLS opsional jika menggunakan Secret TLS spesifik
    tls_block = ""
    if TRAEFIK_TLS_SECRET:
        tls_block = f"""  tls:
    - hosts:
        - {clean_domain}
      secretName: {TRAEFIK_TLS_SECRET}
"""

    yaml_content = f"""apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: {name}-ingress
  namespace: {NAMESPACE}
  labels:
    app: {name}
  annotations:
    traefik.ingress.kubernetes.io/router.entrypoints: "{TRAEFIK_ENTRYPOINTS}"
    traefik.ingress.kubernetes.io/router.tls: "true"
spec:
  ingressClassName: traefik
{tls_block}  rules:
    - host: {clean_domain}
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: {name}
                port:
                  number: {container_port}
"""
    return yaml_content


def traefik_add_domain(name: str, domain: str, template: Union[str, int]) -> None:
    """
    Buat dan apply Traefik Ingress manifest ke Kubernetes cluster.

    Args:
        name: Nama deployment/service (contoh: 'puskesmas-ujanmas')
        domain: Domain website desa (dengan atau tanpa https://)
        template: Tipe template / framework ('next_js', 'react') atau template_id
    """
    clean_domain = sanitize_domain(domain)
    print(f"\n🌐 [Traefik Ingress] Memproses Ingress untuk host '{clean_domain}' (service: {name})...")

    ingress_yaml = generate_ingress_yaml(name, clean_domain, template)

    output_dir = f"./deployments/{name}"
    os.makedirs(output_dir, exist_ok=True)
    ingress_path = os.path.join(output_dir, f"{name}-ingress.yaml")

    with open(ingress_path, "w", encoding="utf-8") as f:
        f.write(ingress_yaml)

    print(f"💾 File Ingress disimpan di: {ingress_path}")

    # Apply ke Kubernetes
    cmd = ["kubectl", "apply", "-f", ingress_path]
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f"Gagal apply Traefik Ingress:\n{result.stderr}")

    print(f"✅ Traefik Ingress berhasil di-apply untuk host '{clean_domain}'.\n")


def traefik_delete_domain(name: str) -> None:
    """
    Hapus Ingress resource dari Kubernetes.

    Args:
        name: Nama deployment/service
    """
    print(f"🗑️  Menghapus Ingress '{name}-ingress'...")
    cmd = ["kubectl", "delete", "ingress", f"{name}-ingress", "-n", NAMESPACE, "--ignore-not-found"]
    subprocess.run(cmd, capture_output=True, text=True)
