from src.Domain.Apps import github
from src.Domain.Apps import Docker

import os
from dotenv import load_dotenv

from fastapi import APIRouter, Request, Response, BackgroundTasks

from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Infra.Monitoring.metrics import track_deploy_worker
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

    name = data["name"]
    destination = f"./deployments/{name}"
    token = os.getenv("GITHUB_TOKEN", "")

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
            print("🐳 Building Docker image...")
            Docker.build(destination + "/Dockerfile", name)
            print(f"✅ Image 'kominfomuaraenim/fe:{name}' built successfully.")
            print("📦 Pushing image to Docker Hub...")
            print("✅ Image pushed successfully.")

            print(f"🚀 Triggering deployment update for village {data['village_id']}...")
            UpdateBE(data["village_id"])
            print(f"✅ Deployment update triggered for village {data['village_id']}.")

            print("🎉 Deployment complete.\n")

    except Exception as e:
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
    
