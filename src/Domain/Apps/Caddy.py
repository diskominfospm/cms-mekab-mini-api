from kubernetes import client, config
import subprocess

def get_node_ip():
    config.load_kube_config()
    v1 = client.CoreV1Api()
    nodes = v1.list_node()

    for node in nodes.items:
        for addr in node.status.addresses:
            if addr.type == "ExternalIP":
                return addr.address
        for addr in node.status.addresses:
            if addr.type == "InternalIP":
                return addr.address
    raise Exception("❌ Node IP tidak ditemukan.")

def generate_caddy_config(nama_desa: str, caddyfile_path="/etc/caddy/Caddyfile"):
    config.load_kube_config()
    svc_name = f"desa-{nama_desa}"
    v1 = client.CoreV1Api()
    svc = v1.read_namespaced_service(name=svc_name, namespace="desa")
    node_port = svc.spec.ports[0].node_port

    node_ip = get_node_ip()
    domain = f"desa-{nama_desa}.muaraenimkab.go.id"
    entry = f"""
{domain} {{
    reverse_proxy {node_ip}:{node_port}
}}
"""

    with open(caddyfile_path, "a") as f:
        f.write(entry)
    print(f"✅ Domain '{domain}' diarahkan ke {node_ip}:{node_port} dan ditulis ke Caddyfile.")

    # Reload Caddy
    try:
        subprocess.run(["sudo", "systemctl", "reload", "caddy"], check=True)
        print("🔁 Caddy berhasil direload.")
    except subprocess.CalledProcessError as e:
        print(f"❌ Gagal reload Caddy: {e}")
