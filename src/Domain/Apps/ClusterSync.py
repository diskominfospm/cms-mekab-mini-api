import os
import json
import time
import threading
import requests
from typing import Dict, Any, Optional

from dotenv import load_dotenv

load_dotenv()

SYNC_HISTORY_FILE = "./deployments/sync_history.json"
SERVER_ROLE = os.getenv("SERVER_ROLE", "primary").lower()
PRIMARY_API_URL = os.getenv("PRIMARY_API_URL", "https://desa-api.muaraenimkab.go.id").rstrip("/")
SYNC_SECRET_TOKEN = os.getenv("SYNC_SECRET_TOKEN", "")
SYNC_AUTO_ENABLED = os.getenv("SYNC_AUTO_ENABLED", "false").lower() in ("true", "1", "yes")
SYNC_INTERVAL_MINUTES = int(os.getenv("SYNC_INTERVAL_MINUTES", "5"))
SYNC_START_PODS = os.getenv("SYNC_START_PODS", "true").lower() in ("true", "1", "yes")


def export_cluster_state() -> Dict[str, Any]:
    """
    Kumpulkan seluruh metadata template dan deployment di server ini
    menjadi satu snapshot JSON state yang siap dikirim ke peer/backup server.

    Returns:
        Dict berisi timestamp, templates registry, dan deployments list.
    """
    from src.Domain.Apps.TemplateStore import template_store
    from src.Domain.Apps.DeploymentStore import deployment_store

    templates = template_store.get_all_templates()
    deployments = deployment_store._load_data()

    return {
        "timestamp": deployment_store._get_current_timestamp(),
        "server_role": SERVER_ROLE,
        "total_templates": len(templates),
        "total_deployments": len(deployments),
        "templates": templates,
        "deployments": deployments,
    }


def get_sync_history() -> Dict[str, Any]:
    """Baca log riwayat sinkronisasi lokal."""
    os.makedirs(os.path.dirname(SYNC_HISTORY_FILE), exist_ok=True)
    if not os.path.exists(SYNC_HISTORY_FILE):
        return {
            "last_sync": None,
            "status": "never_run",
            "history": [],
        }
    try:
        with open(SYNC_HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {"last_sync": None, "status": "error", "history": []}


def _record_sync_history(status: str, summary: Dict[str, Any], error: Optional[str] = None):
    """Simpan log riwayat sinkronisasi."""
    from src.Domain.Apps.DeploymentStore import deployment_store
    now = deployment_store._get_current_timestamp()

    history_data = get_sync_history()
    entry = {
        "timestamp": now,
        "status": status,
        "summary": summary,
        "error": error,
    }
    history_data["last_sync"] = now
    history_data["last_status"] = status
    history_data["last_summary"] = summary

    # Simpan maksimal 20 history terakhir
    history_list = history_data.get("history", [])
    history_list.insert(0, entry)
    history_data["history"] = history_list[:20]

    os.makedirs(os.path.dirname(SYNC_HISTORY_FILE), exist_ok=True)
    with open(SYNC_HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history_data, f, indent=2)


def pull_and_sync_from_primary(
    primary_url: Optional[str] = None,
    sync_token: Optional[str] = None,
    batch_size: int = 10,
    delay_between_batches: int = 3,
) -> Dict[str, Any]:
    """
    Tarik snapshot state dari Server Utama dan lakukan rekonsiliasi ke cluster lokal K3s/K8s.

    Langkah yang dilakukan:
    1. Ambil data snapshot state via GET /api/v1/cluster/export-state dari Primary API.
    2. Sinkronkan Templates Registry lokal.
    3. Bandingkan daftar deployment desa:
       - Desa baru / belum ada di K3s → Buat Pod & Service & Ingress Traefik (Safe Batching).
       - Desa yang template_id-nya berubah → Update template & restart pod.
    4. Catat riwayat sinkronisasi.

    Args:
        primary_url: URL API Server Utama (opsional, default dari env PRIMARY_API_URL)
        sync_token: Token otorisasi sinkronisasi (opsional, default dari env SYNC_SECRET_TOKEN)
        batch_size: Jumlah pod yang di-apply per gelombang (default: 10)
        delay_between_batches: Jeda waktu (detik) antar batch

    Returns:
        Dict berisi ringkasan hasil sinkronisasi.
    """
    from src.Domain.Apps.TemplateStore import template_store
    from src.Domain.Apps.DeploymentStore import deployment_store
    from src.Domain.Apps.Kubectl import kubectl_deploy, check_deployment_exists
    from src.Domain.Apps.Traefik import traefik_add_domain, sanitize_domain

    target_url = (primary_url or PRIMARY_API_URL).rstrip("/")
    token = sync_token or SYNC_SECRET_TOKEN

    endpoint = f"{target_url}/api/v1/cluster/export-state"
    headers = {"X-Sync-Token": token} if token else {}

    print(f"\n🔄 [Pull Sync] Menghubungi Server Utama: {endpoint}...")

    try:
        response = requests.get(endpoint, headers=headers, timeout=30)
        if response.status_code != 200:
            err_msg = f"HTTP Error {response.status_code} saat menghubungi Primary: {response.text}"
            print(f"❌ [Pull Sync] Gagal: {err_msg}")
            _record_sync_history("failed", {}, error=err_msg)
            return {"status": "failed", "error": err_msg}

        payload = response.json()
        remote_data = payload.get("data", payload)
        remote_templates = remote_data.get("templates", {})
        remote_deployments = remote_data.get("deployments", {})

        print(f"✅ [Pull Sync] Berhasil menerima data dari Primary:")
        print(f"   📋 Template ditemukan: {len(remote_templates)}")
        print(f"   🏘️  Desa ditemukan: {len(remote_deployments)}")

        # ── 1. Sinkronisasi Template Registry ──────────────────────────────
        templates_synced = 0
        for tmpl_id_str, tmpl_meta in remote_templates.items():
            try:
                tmpl_id = int(tmpl_id_str)
                template_store.save_template(tmpl_id, tmpl_meta)
                templates_synced += 1
            except Exception as e:
                print(f"⚠️  Gagal sinkronisasi template {tmpl_id_str}: {e}")

        # ── 2. Rekonsiliasi Deployment Desa ───────────────────────────────
        local_deployments = deployment_store._load_data()
        deployments_created = 0
        deployments_updated = 0
        deployments_skipped = 0
        failed_deployments = []

        deployment_items = list(remote_deployments.items())
        total_desas = len(deployment_items)

        driver = os.getenv("REVERSE_PROXY_DRIVER", "caddy").lower()

        for batch_idx, i in enumerate(range(0, total_desas, batch_size), start=1):
            batch = deployment_items[i:i + batch_size]
            batch_end = min(i + batch_size, total_desas)
            print(f"\n📦 [Pull Sync Batch {batch_idx}] Memproses desa {i + 1}–{batch_end} dari {total_desas}...")

            for village_id, remote_site in batch:
                site_name = remote_site.get("name")
                template_id = int(remote_site.get("template_id", remote_site.get("template", 6)))
                raw_domain = remote_site.get("domain", "")
                chatbot_id = remote_site.get("chatbot_id", "")
                clean_domain = sanitize_domain(raw_domain)

                if not site_name or not clean_domain:
                    continue

                local_site = local_deployments.get(village_id)
                exists_in_k8s = check_deployment_exists(site_name)

                try:
                    if not exists_in_k8s or not local_site:
                        # Desa belum ada di K3s lokal → deploy baru
                        print(f"🆕 [Pull Sync] Deploying site baru di K3s: '{site_name}' (template_id={template_id})...")
                        node_port = kubectl_deploy(
                            name=site_name,
                            template_id=template_id,
                            village_id=str(village_id),
                            domain=clean_domain,
                            chatbot_id=str(chatbot_id),
                        )

                        # Daftarkan Ingress Traefik (jika mode traefik)
                        if driver == "traefik":
                            traefik_add_domain(name=site_name, domain=clean_domain, template=template_id)
                        elif node_port is not None:
                            from src.Domain.Apps.Caddy import caddy_add_domain
                            caddy_add_domain(domain=clean_domain, node_port=node_port)

                        deployment_store.save_deployment(village_id, {
                            "village_id": village_id,
                            "name": site_name,
                            "template_id": template_id,
                            "framework": template_store.get_framework(template_id),
                            "domain": clean_domain,
                            "chatbot_id": chatbot_id,
                            "status": "completed",
                            "synced_from_primary_at": deployment_store._get_current_timestamp(),
                        })
                        deployments_created += 1

                    elif local_site.get("template_id") != template_id:
                        # Template desa berubah → update
                        print(f"🔄 [Pull Sync] Update template '{site_name}': {local_site.get('template_id')} → {template_id}...")
                        kubectl_deploy(
                            name=site_name,
                            template_id=template_id,
                            village_id=str(village_id),
                            domain=clean_domain,
                            chatbot_id=str(chatbot_id),
                        )
                        deployment_store.update_template(village_id, str(template_id))
                        deployments_updated += 1

                    else:
                        deployments_skipped += 1

                except Exception as e:
                    print(f"❌ [Pull Sync] Gagal sinkronisasi desa '{site_name}': {e}")
                    failed_deployments.append({"village_id": village_id, "name": site_name, "error": str(e)})

            # Jeda antar batch (kecuali batch terakhir)
            if batch_end < total_desas:
                print(f"⏳ Jeda {delay_between_batches}s antar batch...")
                time.sleep(delay_between_batches)

        summary = {
            "templates_synced": templates_synced,
            "deployments_created": deployments_created,
            "deployments_updated": deployments_updated,
            "deployments_skipped": deployments_skipped,
            "failed_count": len(failed_deployments),
            "failed_deployments": failed_deployments,
            "total_primary_deployments": total_desas,
        }

        print(f"\n🎉 [Pull Sync Selesai] Created: {deployments_created}, Updated: {deployments_updated}, Skipped: {deployments_skipped}, Failed: {len(failed_deployments)}")
        _record_sync_history("success", summary)

        return {
            "status": "success",
            "summary": summary,
        }

    except Exception as e:
        err_msg = f"Exception saat pull sync: {e}"
        print(f"❌ [Pull Sync] Error: {err_msg}")
        _record_sync_history("failed", {}, error=err_msg)
        return {"status": "failed", "error": err_msg}


# ---------------------------------------------------------------------------
# Background Auto-Sync Scheduler
# ---------------------------------------------------------------------------

_scheduler_running = False
_scheduler_thread = None


def start_sync_scheduler():
    """
    Jalankan background daemon scheduler untuk sinkronisasi berkala
    jika server berperan sebagai 'backup' dan SYNC_AUTO_ENABLED=true.
    """
    global _scheduler_running, _scheduler_thread

    if _scheduler_running:
        return

    if SERVER_ROLE != "backup" or not SYNC_AUTO_ENABLED:
        print(f"ℹ️  Sync Scheduler tidak aktif (SERVER_ROLE={SERVER_ROLE}, SYNC_AUTO_ENABLED={SYNC_AUTO_ENABLED}).")
        return

    def _worker():
        global _scheduler_running
        _scheduler_running = True
        print(f"⏰ [Sync Scheduler] Memulai auto-sync daemon (interval: {SYNC_INTERVAL_MINUTES} menit)...")

        # Jeda 10 detik setelah boot sebelum sync pertama
        time.sleep(10)

        while _scheduler_running:
            try:
                print(f"\n⏰ [Sync Scheduler] Menjalankan jadwal sinkronisasi otomatis...")
                pull_and_sync_from_primary()
            except Exception as e:
                print(f"⚠️  [Sync Scheduler] Error dalam siklus sync: {e}")

            time.sleep(SYNC_INTERVAL_MINUTES * 60)

    _scheduler_thread = threading.Thread(target=_worker, daemon=True, name="SyncSchedulerWorker")
    _scheduler_thread.start()
    print(f"✅ Sync Scheduler worker berhasil di-start.")
