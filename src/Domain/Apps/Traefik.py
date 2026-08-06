import os
import subprocess
from dotenv import load_dotenv

load_dotenv()

NAMESPACE = os.getenv("KUBE_NAMESPACE", "desa")
TRAEFIK_ENTRYPOINTS = os.getenv("TRAEFIK_ENTRYPOINTS", "web,websecure")
TRAEFIK_TLS_SECRET = os.getenv("TRAEFIK_TLS_SECRET", "")

TEMPLATE_CONTAINER_PORT = {
    "react": 8080,
    "next_js": 3000,
}


def generate_ingress_yaml(name: str, domain: str, template: str) -> str:
    """
    Generate YAML Ingress Kubernetes untuk Traefik Ingress Controller di K3s.
    
    Args:
        name: Nama deployment/service (contoh: 'desa-air-asam')
        domain: Domain lengkap (contoh: 'desa-air-asam.muaraenimkab.go.id')
        template: Tipe template ('react' atau 'next_js')
        
    Returns:
        String YAML Ingress.
    """
    container_port = TEMPLATE_CONTAINER_PORT.get(template, 8080)
    
    tls_block = ""
    if TRAEFIK_TLS_SECRET:
        tls_block = f"""  tls:
    - hosts:
        - {domain}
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
spec:
{tls_block}  rules:
    - host: {domain}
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


def traefik_add_domain(name: str, domain: str, template: str) -> None:
    """
    Buat dan apply Traefik Ingress manifest ke Kubernetes K3s.
    
    Args:
        name: Nama deployment/service
        domain: Domain lengkap
        template: Tipe template
    """
    print(f"\n🌐 Memproses Traefik Ingress untuk domain '{domain}' (service: {name})...")
    
    ingress_yaml = generate_ingress_yaml(name, domain, template)
    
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
        
    print(f"✅ Traefik Ingress berhasil di-apply untuk domain '{domain}'.\n")
