from src.Domain.Apps import github
from src.Domain.Apps import Docker

import os
from dotenv import load_dotenv
from src.Domain.Apps.envMaker import makeEnv

from fastapi import APIRouter, Request, Response
from src.Infra.Response.DefaultResponse import DefaultResponse
load_dotenv()
router = APIRouter(
    prefix="/api/v1/deploy",
    tags=[],
    responses={404: {"description": "Not found"}},
)
@router.post("")
async def deploy_github(request: Request) -> Response:
    """
    Endpoint untuk melakukan deployment dari GitHub.
    """
    try:
        data = await request.json()
        repo_url = data.get("repo_url")
        name= data.get("name")
        if not name:
            return DefaultResponse.response_error(
                message="name tidak boleh kosong",
                code=400,
                status_code=400
            )
        
        if not repo_url:
            return DefaultResponse.response_error(
                message="repo_url tidak boleh kosong",
                code=400,
                status_code=400
            )
        destination = "./deployments/"+name
        token =os.getenv("GITHUB_TOKEN", "")
        if not token:
            return DefaultResponse.response_error(
                message="GITHUB_TOKEN tidak ditemukan",
                code=500,
                status_code=500
            )
        # Panggil fungsi untuk melakukan deployment
        github.clone_repo(repo_url, destination, token)
        #env maker
        village_id = data.get("village_id")
        template = data.get("template")
        domain = data.get("domain")
        chatbot_id = data.get("chatbot_id")
       
        if not village_id or not template or not domain or not chatbot_id:
            return DefaultResponse.response_error(
                message="village_id, template, domain, dan chatbot_id tidak boleh kosong",
                code=400,
                status_code=400
            )
        makeEnv(village_id,template,domain,name,chatbot_id)
        #panggil docker build image
        Docker.build(destination+"/Dockerfile",name)
       
        # Jika berhasil, kembalikan response sukses
        result= {
            "repo_url": repo_url,
            "destination": destination
        }


        # hit API untuk mengupdate status deployment     
        from src.Domain.Apps.UpdateBE  import UpdateBE
        UpdateBE(village_id)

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
    