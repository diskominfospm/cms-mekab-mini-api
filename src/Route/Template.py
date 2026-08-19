import os
import time
import subprocess
from fastapi import APIRouter, Request, Response, BackgroundTasks
from dotenv import load_dotenv

from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Domain.Apps.TemplateStore import (
    template_store,
    FRAMEWORK_TYPE_MAP,
    resolve_framework,
)

load_dotenv()

router = APIRouter(
    prefix="/api/v1/template",
    tags=["Template"],
    responses={404: {"description": "Not found"}},
)

DOCKER_TEMPLATE_REPO = os.getenv("DOCKER_TEMPLATE_REPO", "kominfomuaraenim/cms-mekab-user-fe")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")


# ---------------------------------------------------------------------------
# Endpoint: Build / Update Template
# ---------------------------------------------------------------------------

@router.post("/build")
async def build_template(request: Request, background_tasks: BackgroundTasks) -> Response:
    """
    Endpoint untuk di-hit oleh CMS saat ada penambahan atau update data template.
    Melakukan clone repo template, build Docker image generic, push ke Docker Hub,
    lalu opsional melakukan Safe Batch Rollout Restart untuk semua site yang menggunakan template tersebut.

    Payload yang diharapkan dari CMS:
    {
        "id": 6,
        "name": "White and Gray Template",
        "type": "template_next",         # "template_next" | "template_react"
        "version": "2.15",
        "github_url": "https://github.com/muhammadbachtiar/user-desa-template-3.git",
        "auto_restart_sites": true       # opsional, default: false
    }
    """
    try:
        data = await request.json()

        required = ["id", "github_url"]
        for key in required:
            if not data.get(key):
                return DefaultResponse.response_error(
                    message=f"Field '{key}' tidak boleh kosong",
                    code=400,
                    status_code=400,
                )

        template_id = int(data["id"])
        auto_restart = data.get("auto_restart_sites", False)

        background_tasks.add_task(run_build_template, data, template_id, auto_restart)

        return DefaultResponse.response_success(
            data={
                "template_id": template_id,
                "status": "building",
                "auto_restart_sites": auto_restart,
            },
            message=f"Build template-{template_id} dimulai di background",
            code=202,
            status_code=202,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


# ---------------------------------------------------------------------------
# Endpoint: Restart Manual Semua Site Berdasarkan Template
# ---------------------------------------------------------------------------

@router.post("/{template_id}/restart-all")
async def restart_all_by_template(
    template_id: int, request: Request, background_tasks: BackgroundTasks
) -> Response:
    """
    Trigger manual Safe Batch Rollout Restart untuk semua site yang menggunakan template_id tertentu.
    Dapat digunakan tanpa harus rebuild image terlebih dahulu.

    Query parameter opsional:
        batch_size (int): Jumlah deployment per batch. Default: 10
        delay_seconds (int): Jeda antar batch dalam detik. Default: 4
    """
    try:
        body = {}
        try:
            body = await request.json()
        except Exception:
            pass

        batch_size = int(body.get("batch_size", 10))
        delay_seconds = int(body.get("delay_seconds", 4))

        # Validasi template terdaftar
        tmpl = template_store.get_template(template_id)
        if not tmpl:
            return DefaultResponse.response_error(
                message=f"Template dengan id={template_id} tidak ditemukan di registry.",
                code=404,
                status_code=404,
            )

        background_tasks.add_task(
            _run_batch_restart, template_id, batch_size, delay_seconds
        )

        return DefaultResponse.response_success(
            data={
                "template_id": template_id,
                "status": "restarting",
                "batch_size": batch_size,
                "delay_seconds": delay_seconds,
            },
            message=f"Batch rollout restart untuk template-{template_id} dimulai",
            code=202,
            status_code=202,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


# ---------------------------------------------------------------------------
# Endpoint: Daftar Template
# ---------------------------------------------------------------------------

@router.get("")
async def list_templates() -> Response:
    """
    Mengambil daftar seluruh template yang sudah di-build dan terdaftar di registry.
    """
    try:
        templates = template_store.get_all_templates()
        return DefaultResponse.response_success(
            data=templates,
            message="Daftar template berhasil diambil",
            code=200,
            status_code=200,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )


@router.get("/{template_id}")
async def get_template(template_id: int) -> Response:
    """
    Mengambil detail satu template berdasarkan template_id dari CMS.
    """
    try:
        tmpl = template_store.get_template(template_id)
        if not tmpl:
            return DefaultResponse.response_error(
                message=f"Template dengan id={template_id} tidak ditemukan",
                code=404,
                status_code=404,
            )
        return DefaultResponse.response_success(
            data=tmpl,
            message="Detail template berhasil diambil",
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
# Background Workers
# ---------------------------------------------------------------------------

def run_build_template(data: dict, template_id: int, auto_restart: bool):
    """
    Background task: clone repo template, build & push Docker image template,
    simpan registry, dan opsional jalankan Safe Batch Rollout Restart.
    """
    from src.Domain.Apps import github
    from src.Domain.Apps.Kubectl import batch_rollout_restart_by_template

    github_url = data["github_url"]
    template_type = data.get("type", "")
    version = data.get("version", "latest")
    name = data.get("name", f"Template {template_id}")

    # Resolve framework dari field 'type' CMS, atau deteksi otomatis dari package.json
    clone_dir = f"./templates/template-{template_id}"
    framework = resolve_framework(template_type, package_json_path=f"{clone_dir}/package.json")

    # Tag image Docker Hub
    image_tag = f"{DOCKER_TEMPLATE_REPO}:template-{template_id}"
    image_tag_versioned = f"{DOCKER_TEMPLATE_REPO}:template-{template_id}-v{version}"

    try:
        # 1. Clone / pull repo template
        print(f"\n🔄 [Template Build] Memulai build template-{template_id}: '{name}'")
        print(f"   📂 Clone repo ke {clone_dir}...")
        github.clone_repo(github_url, clone_dir, GITHUB_TOKEN)
        print(f"   ✅ Repo berhasil di-clone.")

        # Re-resolve framework setelah clone (untuk fallback deteksi package.json)
        framework = resolve_framework(
            template_type, package_json_path=f"{clone_dir}/package.json"
        )
        print(f"   🔧 Framework terdeteksi: {framework}")

        # 2. Build Docker image generic template
        print(f"   🐳 Building Docker image: {image_tag}...")
        _docker_build(clone_dir, image_tag)
        print(f"   ✅ Image '{image_tag}' berhasil di-build.")

        # 3. Push ke Docker Hub (dengan kedua tag: latest & versioned)
        print(f"   📤 Pushing image ke Docker Hub...")
        _docker_push(image_tag)
        _docker_tag_and_push(image_tag, image_tag_versioned)
        print(f"   ✅ Push selesai: {image_tag} & {image_tag_versioned}")

        # 4. Simpan metadata ke template registry
        template_store.save_template(template_id, {
            "id": template_id,
            "name": name,
            "type": template_type,
            "framework": framework,
            "version": version,
            "github_url": github_url,
            "image_tag": image_tag,
            "image_tag_versioned": image_tag_versioned,
        })
        print(f"   💾 Template registry diperbarui untuk template-{template_id}.")

        # 5. Safe Batch Rollout Restart (jika diminta)
        if auto_restart:
            print(f"   🔁 auto_restart_sites=true → Memulai Safe Batch Rollout Restart...")
            result = batch_rollout_restart_by_template(template_id)
            print(f"   ✅ Rollout selesai: {result}")
        else:
            print(f"   ℹ️  auto_restart_sites=false → Skip rollout restart.")

        print(f"\n🎉 Build template-{template_id} selesai!\n")

    except Exception as e:
        print(f"\n❌ [Template Build] Build template-{template_id} GAGAL: {e}\n")


def _run_batch_restart(template_id: int, batch_size: int, delay_seconds: int):
    """Background task wrapper untuk batch rollout restart."""
    from src.Domain.Apps.Kubectl import batch_rollout_restart_by_template
    print(f"\n🔁 [Manual Restart] Memulai batch rollout restart template-{template_id}...")
    result = batch_rollout_restart_by_template(template_id, batch_size, delay_seconds)
    print(f"✅ [Manual Restart] Selesai: {result}\n")


def _docker_build(context_dir: str, image_tag: str):
    """Jalankan docker build dari direktori template."""
    dockerfile_path = os.path.join(context_dir, "Dockerfile")
    result = subprocess.run(
        ["docker", "build", "-t", image_tag, "-f", dockerfile_path, context_dir],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker build gagal:\n{result.stderr}")


def _docker_push(image_tag: str):
    """Jalankan docker push."""
    result = subprocess.run(
        ["docker", "push", image_tag],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker push gagal:\n{result.stderr}")


def _docker_tag_and_push(source_tag: str, new_tag: str):
    """Tag ulang dan push image ke Docker Hub."""
    subprocess.run(["docker", "tag", source_tag, new_tag], check=True)
    _docker_push(new_tag)
