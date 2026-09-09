import os
from dotenv import load_dotenv

from fastapi import APIRouter, Request, Response, BackgroundTasks, Path
from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Infra.Monitoring.metrics import track_deploy_worker
from src.Domain.Apps.UpdateBE import UpdateBE
from src.Domain.Schema.ApiSchema import (
    DeploySiteRequest,
    UpdateTemplateRequest,
    PullRepoRequest,
    BaseApiResponse,
)

load_dotenv()

router = APIRouter(
    prefix="/api/v1/deploy",
    tags=["Site & Village Deployment (Fast Zero-Build)"],
    responses={
        400: {"description": "Bad Request - Validasi input gagal"},
        404: {"description": "Not Found - Data deployment tidak ditemukan"},
        500: {"description": "Internal Server Error"},
    },
)


# ---------------------------------------------------------------------------
# Endpoint: Deploy Desa / Site Baru (Zero-Build Fast Deploy)
# ---------------------------------------------------------------------------

@router.post(
    "",
    summary="Deploy Site / Desa Baru (Fast Zero-Build)",
    description="""
**Endpoint untuk mendaftarkan dan men-deploy website desa baru secara instan (~1–2 detik).**

**Keunggulan Zero-Build:**
- Tidak memakan waktu untuk git clone maupun build Docker.
- Menarik image template generic dari Docker Hub (`kominfomuaraenim/cms-mekab-user-fe:template-{template_id}`).
- Menginjeksi konfigurasi desa (`VILLAGE_ID`, `DOMAIN_URL`, `CHATBOT_ID`, `API_URL`, dll.) secara aman (*Safe Runtime Env Injection*) langsung ke Pod Kubernetes.
- Mengalokasikan port / Ingress (Traefik / Caddy) secara otomatis.
    """,
    response_model=BaseApiResponse,
    status_code=202,
)
async def deploy_site(
    payload: DeploySiteRequest,
    background_tasks: BackgroundTasks,
) -> Response:
    try:
        data = payload.dict()
        background_tasks.add_task(run_deploy, data)

        return DefaultResponse.response_success(
            data={
                "status": "running",
                "name": data["name"],
                "village_id": str(data["village_id"]),
                "template_id": data["template_id"],
                "domain": data["domain"],
            },
            message="Deployment site desa dimulai di background",
            code=202,
            status_code=202,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


def run_deploy(data: dict):
    """
    Background worker: Zero-Build Fast Deploy.
    Langsung menggunakan image template dari registry berdasarkan template_id.
    Data desa diinjeksi ke Pod Kubernetes secara runtime (Safe Env Injection).
    """
    from src.Domain.Apps.DeploymentStore import deployment_store
    from src.Domain.Apps.Kubectl import kubectl_deploy
    from src.Domain.Apps.Caddy import caddy_add_domain
    from src.Domain.Apps.TemplateStore import template_store

    name = data["name"]
    village_id = str(data["village_id"])
    template_id = int(data["template_id"])
    domain = data["domain"]
    
    # Fallback chatbot_id jika tidak dikirim dari CMS / payload
    default_chatbot = os.getenv("DEFAULT_CHATBOT_ID", "57101eb8-d89c-4c6b-b6e2-4c299565e498")
    raw_chatbot = str(data.get("chatbot_id") or "").strip()
    chatbot_id = raw_chatbot if raw_chatbot and raw_chatbot.lower() != "none" else default_chatbot

    framework = template_store.get_framework(template_id)
    image = template_store.get_image_tag(template_id)

    deployment_store.save_deployment(village_id, {
        "village_id": village_id,
        "name": name,
        "template_id": template_id,
        "framework": framework,
        "domain": domain,
        "chatbot_id": chatbot_id,
        "status": "running",
        "started_at": deployment_store._get_current_timestamp(),
    })

    try:
        with track_deploy_worker():
            print(f"\n✅ [Zero-Build Deploy] Memulai deployment untuk: {name}")
            print(f"   📦 Image Template: {image} (template_id={template_id})")
            print(f"   🔧 Framework: {framework}")

            # ☸️ Kubectl: apply/restart deployment dengan Safe Env Injection
            print("☸️  Memproses kubectl deployment...")
            node_port = kubectl_deploy(
                name=name,
                template_id=template_id,
                village_id=village_id,
                domain=domain,
                chatbot_id=chatbot_id,
            )
            print("✅ Kubectl deployment selesai.")

            # 🌐 Reverse Proxy Driver: Caddy atau Traefik
            driver = os.getenv("REVERSE_PROXY_DRIVER", "caddy")
            if driver == "traefik":
                from src.Domain.Apps.Traefik import traefik_add_domain
                print("🌐 Driver Traefik terdeteksi, meng-apply Traefik Ingress...")
                traefik_add_domain(name=name, domain=domain, template=framework)
                print("✅ Traefik Ingress selesai.")
            else:
                if node_port is not None:
                    print("🌐 Deployment baru terdeteksi, menambahkan entri Caddy...")
                    caddy_add_domain(domain=domain, node_port=node_port)
                    print("✅ Entri Caddy selesai.")
                else:
                    print("ℹ️  Rollout restart / mode NodePort eksis, Caddyfile tidak diubah.")

            # 🔔 Callback webhook ke Backend CMS
            print(f"🚀 Triggering webhook UpdateBE untuk village {village_id}...")
            UpdateBE(village_id)
            print(f"✅ Webhook UpdateBE selesai untuk village {village_id}.")

            deployment_store.save_deployment(village_id, {
                "village_id": village_id,
                "name": name,
                "template_id": template_id,
                "framework": framework,
                "domain": domain,
                "chatbot_id": chatbot_id,
                "status": "completed",
                "completed_at": deployment_store._get_current_timestamp(),
            })
            print("🎉 Deployment complete.\n")

    except Exception as e:
        deployment_store.save_deployment(village_id, {
            "village_id": village_id,
            "name": name,
            "template_id": template_id,
            "domain": domain,
            "status": "failed",
            "error": str(e),
            "failed_at": deployment_store._get_current_timestamp(),
        })
        print(f"❌ Deployment failed: {e}")


# ---------------------------------------------------------------------------
# Endpoint: Ganti Template Satu Desa (Update Template)
# ---------------------------------------------------------------------------

@router.post(
    "/update-template",
    summary="Ganti Template Satu Desa / Site",
    description="""
**Endpoint untuk mengubah template tampilan pada satu website desa.**

**Proses Instan:**
1. Mengubah image Pod ke template baru (`template-{new_template_id}`).
2. Menyesuaikan env Pod ke framework template baru (`NEXT_PUBLIC_*` atau `VITE_*`).
3. Menjalankan rolling restart pod dalam 2–3 detik tanpa downtime.
    """,
    response_model=BaseApiResponse,
    status_code=202,
)
async def update_template(
    payload: UpdateTemplateRequest,
    background_tasks: BackgroundTasks,
) -> Response:
    try:
        data = payload.dict()
        village_id = str(data["village_id"])
        name = data["name"]
        new_template_id = int(data["template_id"])

        from src.Domain.Apps.TemplateStore import template_store
        if not template_store.get_template(new_template_id):
            return DefaultResponse.response_error(
                message=f"Template dengan id={new_template_id} belum di-build. Jalankan POST /api/v1/template/build terlebih dahulu.",
                code=400,
                status_code=400,
            )

        background_tasks.add_task(run_template_update, village_id, name, new_template_id, data)

        return DefaultResponse.response_success(
            data={
                "village_id": village_id,
                "name": name,
                "new_template_id": new_template_id,
                "status": "updating",
            },
            message="Template update dimulai",
            code=202,
            status_code=202,
        )

    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


def run_template_update(village_id: str, name: str, new_template_id: int, original_data: dict):
    from src.Domain.Apps.DeploymentStore import deployment_store
    from src.Domain.Apps.Kubectl import kubectl_deploy
    from src.Domain.Apps.TemplateStore import template_store

    domain = original_data.get("domain") or ""
    default_chatbot = os.getenv("DEFAULT_CHATBOT_ID", "57101eb8-d89c-4c6b-b6e2-4c299565e498")
    raw_chatbot = str(original_data.get("chatbot_id") or "").strip()
    chatbot_id = raw_chatbot if raw_chatbot and raw_chatbot.lower() != "none" else default_chatbot

    if not domain:
        saved = deployment_store.get_deployment(village_id)
        if saved:
            domain = saved.get("domain", "")
            if not raw_chatbot:
                chatbot_id = saved.get("chatbot_id", chatbot_id)

    try:
        framework = template_store.get_framework(new_template_id)
        image = template_store.get_image_tag(new_template_id)
        print(f"🔄 Update template desa '{name}' (village_id={village_id}) → template_id={new_template_id} ({framework}, {image})")

        kubectl_deploy(
            name=name,
            template_id=new_template_id,
            village_id=village_id,
            domain=domain,
            chatbot_id=chatbot_id,
        )

        deployment_store.update_template(village_id, str(new_template_id))
        UpdateBE(village_id)
        print(f"✅ Template update selesai untuk '{name}' (village_id={village_id}).")

    except Exception as e:
        print(f"❌ Template update error untuk '{name}' (village_id={village_id}): {e}")


# ---------------------------------------------------------------------------
# Query & Status Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/status/{village_id}",
    summary="Cek Status Deployment Desa",
    description="Mendapatkan status terakhir proses deployment desa ('running', 'completed', 'failed').",
    response_model=BaseApiResponse,
)
async def get_status(
    village_id: str = Path(..., example="30", description="ID desa dari CMS")
):
    from src.Domain.Apps.DeploymentStore import deployment_store
    data = deployment_store.get_deployment(village_id)
    if not data:
        return DefaultResponse.response_error(
            message=f"Data deployment untuk village_id={village_id} tidak ditemukan",
            code=404,
            status_code=404,
        )
    return DefaultResponse.response_success(
        data={"village_id": village_id, "status": data.get("status", "unknown")},
        message="Status deployment berhasil diambil",
        code=200,
        status_code=200,
    )


@router.get(
    "/deployment/{village_id}",
    summary="Detail Metadata Deployment Desa",
    description="Mendapatkan detail lengkap metadata deployment (nama pod, template_id, domain, timestamp, status).",
    response_model=BaseApiResponse,
)
async def get_deployment_info(
    village_id: str = Path(..., example="30", description="ID desa dari CMS")
) -> Response:
    try:
        from src.Domain.Apps.DeploymentStore import deployment_store
        deployment_data = deployment_store.get_deployment(village_id)

        if not deployment_data:
            return DefaultResponse.response_error(
                message=f"Data deployment untuk village {village_id} tidak ditemukan",
                code=404,
                status_code=404,
            )

        return DefaultResponse.response_success(
            data=deployment_data,
            message="Data deployment berhasil diambil",
            code=200,
            status_code=200,
        )

    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


@router.get(
    "/deployment/{village_id}/template",
    summary="Cek Template Aktif Desa",
    description="Mendapatkan informasi template_id yang sedang digunakan oleh desa.",
    response_model=BaseApiResponse,
)
async def get_current_template_endpoint(
    village_id: str = Path(..., example="30", description="ID desa dari CMS")
) -> Response:
    try:
        from src.Domain.Apps.DeploymentStore import deployment_store
        current_template = deployment_store.get_current_template(village_id)

        return DefaultResponse.response_success(
            data={
                "village_id": village_id,
                "current_template_id": current_template,
            },
            message="Template saat ini berhasil diambil",
            code=200,
            status_code=200,
        )

    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


# ---------------------------------------------------------------------------
# Utility Maintenance Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/prune",
    summary="Prune Docker Cache di Server",
    description="Menjalankan `docker system prune -af` untuk membersihkan container, network, dan image cache yang tidak terpakai di server.",
    response_model=BaseApiResponse,
)
async def prune_docker() -> Response:
    try:
        from src.Domain.Apps import Docker
        Docker.prune()
        return DefaultResponse.response_success(
            data={},
            message="Docker prune berhasil",
            code=200,
            status_code=200,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


@router.post(
    "/pull",
    summary="Pull Repo & Rebuild (Legacy / Maintenance)",
    description="Menarik update git commit terbaru pada repository lokal dan mem-build ulang image jika diperlukan.",
    response_model=BaseApiResponse,
)
async def pull_github(payload: PullRepoRequest) -> Response:
    try:
        from src.Domain.Apps import github, Docker
        name = payload.name
        destination = "./deployments/" + name
        github.pull_repo(destination)
        Docker.build(destination + "/Dockerfile", name)

        return DefaultResponse.response_success(
            data={"repo_url": destination, "destination": destination},
            message="Deployment pull berhasil",
            code=200,
            status_code=200,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )
