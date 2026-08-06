from src.Domain.Apps import github
from src.Domain.Apps import Docker

import os
from dotenv import load_dotenv

from fastapi import APIRouter, Request, Response, BackgroundTasks

from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Infra.Monitoring.metrics import track_deploy_worker
from src.Domain.Apps.UpdateBE import UpdateBEWithTemplate
load_dotenv()
router = APIRouter(
    prefix="/api/v1/deploy",
    tags=[],
    responses={404: {"description": "Not found"}},
)
@router.post("")
async def deploy_github(request: Request, background_tasks: BackgroundTasks) -> Response:
    try:
        data = await request.json()

        # validasi data seperti biasa ...
        required = ["repo_url", "name", "village_id", "template", "domain", "chatbot_id"]
        for key in required:
            if not data.get(key):
                return DefaultResponse.response_error(
                    message=f"{key} tidak boleh kosong",
                    code=400,
                    status_code=400
                )

        # Langsung return response, tapi proses jalan di background
        background_tasks.add_task(run_deploy, data)

        return DefaultResponse.response_success(
            data={"status": "running"},
            message="Deployment dimulai",
            code=202,
            status_code=202
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500
        )
def run_deploy(data):
    import os
    from src.Domain.Apps import github, Docker
    from src.Domain.Apps.envMaker import makeEnv
    from src.Domain.Apps.UpdateBE import UpdateBE
    from src.Domain.Apps.DeploymentStore import deployment_store
    from src.Domain.Apps.Kubectl import kubectl_deploy
    from src.Domain.Apps.Caddy import caddy_add_domain

    name = data["name"]
    village_id = data["village_id"]
    destination = f"./deployments/{name}"
    token = os.getenv("GITHUB_TOKEN", "")

    deployment_store.save_deployment(village_id, {
        "village_id": data["village_id"],"name": data["name"],"template": data["template"],"domain": data["domain"],"chatbot_id": data["chatbot_id"],"repo_url": data["repo_url"],"status": "running","started_at": deployment_store._get_current_timestamp()
    })


    try:
        with track_deploy_worker():
            Docker.prune()  # Prune Docker before starting deployment
            print(f"\n✅ Starting deployment for: {name}")
            print("📦 Cloning repository...")
            github.clone_repo(data["repo_url"], destination, token)
            print("✅ Repository cloned.")
            print("🛠 Creating .env file...")
            makeEnv(data["village_id"], data["template"], data["domain"], name, data["chatbot_id"])
            print("✅ .env file created.")
            
            # Save deployment data to store
            deployment_store.save_deployment(village_id, {
                "village_id": data["village_id"],"name": data["name"],"template": data["template"],"domain": data["domain"],"chatbot_id": data["chatbot_id"],"repo_url": data["repo_url"],"status": "building_image",    # ← opsional, lebih detail
                "started_at": deployment_store._get_current_timestamp()
            })
            
            print("🐳 Building Docker image...")
            Docker.build(destination + "/Dockerfile", name)
            print(f"✅ Image 'kominfomuaraenim/fe:{name}' built successfully & pushed to Docker Hub.")

            # ☸️ Kubectl: cek & deploy/restart di Kubernetes
            print("☸️ Memproses kubectl deployment...")
            node_port = kubectl_deploy(name=name, template=data["template"])
            print("✅ Kubectl deployment selesai.")

            # 🌐 Reverse Proxy Driver: Caddy atau Traefik
            driver = os.getenv("REVERSE_PROXY_DRIVER", "caddy")
            if driver == "traefik":
                from src.Domain.Apps.Traefik import traefik_add_domain
                print("🌐 Driver Traefik terdeteksi, meng-apply Traefik Ingress...")
                traefik_add_domain(name=name, domain=data["domain"], template=data["template"])
                print("✅ Traefik Ingress selesai.")
            else:
                if node_port is not None:
                    print("🌐 Deployment baru terdeteksi, menambahkan entri Caddy...")
                    caddy_add_domain(domain=data["domain"], node_port=node_port)
                    print("✅ Entri Caddy selesai.")
                else:
                    print("ℹ️ Rollout restart / mode NodePort eksis, Caddyfile tidak diubah.")

            print(f"🚀 Triggering deployment update for village {data['village_id']}...")
            UpdateBE(data["village_id"])
            print(f"✅ Deployment update triggered for village {data['village_id']}.")
            deployment_store.save_deployment(village_id, {
                "village_id": data["village_id"],"name": data["name"],"template": data["template"],"domain": data["domain"],"chatbot_id": data["chatbot_id"],"repo_url": data["repo_url"],"status": "completed",
                "completed_at": deployment_store._get_current_timestamp()
            })
            print("🎉 Deployment complete.\n")

    except Exception as e:
        deployment_store.save_deployment(village_id, {
            "village_id": data["village_id"],"name": data["name"],"template": data["template"],"domain": data["domain"],"chatbot_id": data["chatbot_id"],"repo_url": data["repo_url"],"status": "failed",
            "error": str(e),
            "failed_at": deployment_store._get_current_timestamp()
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
    Endpoint untuk mengupdate template deployment
    """
    try:
        data = await request.json()
        
        # Validasi data yang diperlukan
        required = ["village_id", "template_id"]
        for key in required:
            if not data.get(key):
                return DefaultResponse.response_error(
                    message=f"{key} tidak boleh kosong",
                    code=400,
                    status_code=400
                )
        
        village_id = data["village_id"]
        new_template_id = data["template_id"]
        
        # Validasi template yang didukung
        supported_templates = ["react", "next_js"]
        if new_template_id not in supported_templates:
            return DefaultResponse.response_error(
                message=f"Template '{new_template_id}' tidak didukung. Template yang didukung: {supported_templates}",
                code=400,
                status_code=400
            )
        
        # Jalankan update template di background
        background_tasks.add_task(run_template_update, village_id, new_template_id)
        
        return DefaultResponse.response_success(
            data={
                "village_id": village_id,
                "new_template_id": new_template_id,
                "status": "updating"
            },
            message="Template update dimulai",
            code=202,
            status_code=202
        )
        
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500
        )

def run_template_update(village_id, new_template_id):
    """
    Fungsi untuk menjalankan update template di background
    """
    try:
        print(f"🔄 Starting template update for village {village_id} to template '{new_template_id}'")
        
        # Gunakan fungsi UpdateBEWithTemplate yang sudah dibuat
        success = UpdateBEWithTemplate(village_id, new_template_id)
        
        if success:
            print(f"✅ Template update completed successfully for village {village_id}")
        else:
            print(f"❌ Template update failed for village {village_id}")
            
    except Exception as e:
        print(f"❌ Template update error for village {village_id}: {e}")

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
