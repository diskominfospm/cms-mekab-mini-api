import os
from dotenv import load_dotenv

from fastapi import APIRouter, Request, Response, BackgroundTasks

from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Infra.Monitoring.metrics import track_deploy_worker
from src.Domain.Apps.UpdateBE import UpdateBE
load_dotenv()
router = APIRouter(
    prefix="/api/v1/deploy",
    tags=[],
    responses={404: {"description": "Not found"}},
)
@router.post("")
async def deploy_site(request: Request, background_tasks: BackgroundTasks) -> Response:
    """
    Endpoint deploy site / desa baru (Zero-Build Fast Deploy).
    Tidak melakukan git clone atau docker build.
    Langsung menggunakan image template yang sudah di-build via /api/v1/template/build.

    Payload dari CMS:
    {
        "id": 30,
        "name": "puskesmas-ujanmas",
        "village_id": "30",
        "template_id": 6,
        "domain": "puskesmas-ujanmas.muaraenimkab.go.id",
        "chatbot_id": "chatbot-uuid-optional"
    }
    """
    try:
        data = await request.json()

        required = ["name", "village_id", "template_id", "domain"]
        for key in required:
            if data.get(key) is None:
                return DefaultResponse.response_error(
                    message=f"Field '{key}' tidak boleh kosong",
                    code=400,
                    status_code=400,
                )

        background_tasks.add_task(run_deploy, data)

        return DefaultResponse.response_success(
            data={
                "status": "running",
                "name": data["name"],
                "template_id": data["template_id"],
            },
            message="Deployment dimulai",
            code=202,
            status_code=202,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )
def run_deploy(data):
    """
    Background worker: Zero-Build Fast Deploy.
    Tidak melakukan git clone maupun docker build.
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
    chatbot_id = str(data.get("chatbot_id", ""))

    # Ambil info framework dari template registry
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
        
@router.post("/pull")
async def pull_github(request: Request) -> Response:
    """
    Endpoint untuk melakukan deployment dari GitHub.
    """
    try:
        data = await request.json()
        name= data.get("name")
        if not name:
            return DefaultResponse.response_error(
                message="name tidak boleh kosong",
                code=400,
                status_code=400
            )
        destination = "./deployments/"+name
        github.pull_repo(destination)
        Docker.build(destination+"/Dockerfile",name)
        
        # Jika berhasil, kembalikan response sukses
        result= {
            "repo_url": destination,
            "destination": destination
        }


        return DefaultResponse.response_success(
            data=result,
            message="Deployment berhasil",
            code=200,
            status_code=200
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500
        )
@router.post("/prune")
async def prune_docker() -> Response:
    """
    Endpoint untuk melakukan prune docker.
    """
    try:
        Docker.prune()
        return DefaultResponse.response_success(
            data={},
            message="Prune berhasil",
            code=200,
            status_code=200
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500
        )

@router.post("/update-template")
async def update_template(request: Request, background_tasks: BackgroundTasks) -> Response:
    """
    Endpoint untuk mengubah template satu desa/site.
    Instan: hanya update image Pod ke template baru dan rollout restart.
    Tidak perlu build Docker.

    Payload dari CMS:
    {
        "village_id": "30",
        "name": "puskesmas-ujanmas",
        "template_id": 7
    }
    """
    try:
        data = await request.json()

        required = ["village_id", "name", "template_id"]
        for key in required:
            if data.get(key) is None:
                return DefaultResponse.response_error(
                    message=f"Field '{key}' tidak boleh kosong",
                    code=400,
                    status_code=400,
                )

        village_id = str(data["village_id"])
        name = data["name"]
        new_template_id = int(data["template_id"])

        # Validasi template terdaftar di registry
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
    """
    Background worker: Update template satu desa secara instan.
    Hanya mengganti image Pod ke template baru dan rollout restart.
    Tidak perlu clone repo atau build Docker.
    """
    from src.Domain.Apps.DeploymentStore import deployment_store
    from src.Domain.Apps.Kubectl import kubectl_deploy
    from src.Domain.Apps.TemplateStore import template_store

    domain = original_data.get("domain", "")
    chatbot_id = str(original_data.get("chatbot_id", ""))

    # Jika domain tidak di payload, ambil dari deployment store
    if not domain:
        saved = deployment_store.get_deployment(village_id)
        if saved:
            domain = saved.get("domain", "")
            chatbot_id = saved.get("chatbot_id", chatbot_id)

    try:
        framework = template_store.get_framework(new_template_id)
        image = template_store.get_image_tag(new_template_id)
        print(f"🔄 Update template desa '{name}' (village_id={village_id}) → template_id={new_template_id} ({framework}, {image})")

        # Rollout restart dengan image dan env baru
        kubectl_deploy(
            name=name,
            template_id=new_template_id,
            village_id=village_id,
            domain=domain,
            chatbot_id=chatbot_id,
        )

        # Update registry lokal
        deployment_store.update_template(village_id, str(new_template_id))

        # Callback webhook ke Backend CMS
        UpdateBE(village_id)
        print(f"✅ Template update selesai untuk '{name}' (village_id={village_id}).")

    except Exception as e:
        print(f"❌ Template update error untuk '{name}' (village_id={village_id}): {e}")

@router.get("/deployment/{village_id}")
async def get_deployment_info(village_id: str) -> Response:
    """
    Endpoint untuk mendapatkan informasi deployment village
    """
    try:
        from src.Domain.Apps.DeploymentStore import deployment_store
        
        deployment_data = deployment_store.get_deployment(village_id)
        
        if not deployment_data:
            return DefaultResponse.response_error(
                message=f"Data deployment untuk village {village_id} tidak ditemukan",
                code=404,
                status_code=404
            )
        
        return DefaultResponse.response_success(
            data=deployment_data,
            message="Data deployment berhasil diambil",
            code=200,
            status_code=200
        )
        
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500
        )

@router.get("/deployment/{village_id}/template")
async def get_current_template_endpoint(village_id: str) -> Response:
    """
    Endpoint untuk mendapatkan template saat ini untuk village
    """
    try:
        from src.Domain.Apps.UpdateBE import get_current_template
        
        current_template = get_current_template(village_id)
        
        return DefaultResponse.response_success(
            data={
                "village_id": village_id,
                "current_template": current_template
            },
            message="Template saat ini berhasil diambil",
            code=200,
            status_code=200
        )
        
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500
        )
    
# Tambahkan di router kamu
@router.get("/status/{village_id}")
async def get_status(village_id: str):
    from src.Domain.Apps.DeploymentStore import deployment_store
    data = deployment_store.get_deployment(village_id)
    if not data:
        return {"status": "not_found"}
    return {"status": data.get("status", "unknown")}
