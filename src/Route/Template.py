import os
import time
import subprocess
from fastapi import APIRouter, Request, Response, BackgroundTasks, Body, Path
from dotenv import load_dotenv

from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Domain.Apps.TemplateStore import (
    template_store,
    FRAMEWORK_TYPE_MAP,
    resolve_framework,
)
from src.Domain.Schema.ApiSchema import (
    TemplateBuildRequest,
    TemplateRestartAllRequest,
    BaseApiResponse,
)

load_dotenv()

router = APIRouter(
    prefix="/api/v1/template",
    tags=["Template Management (CMS Platform Level)"],
    responses={
        400: {"description": "Bad Request - Validasi payload gagal"},
        404: {"description": "Not Found - Template tidak ditemukan"},
        500: {"description": "Internal Server Error"},
    },
)

DOCKER_TEMPLATE_REPO = os.getenv("DOCKER_TEMPLATE_REPO", "kominfomuaraenim/cms-mekab-user-fe")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")


# ---------------------------------------------------------------------------
# Endpoint: Build / Update Template
# ---------------------------------------------------------------------------

@router.post(
    "/build",
    summary="Build & Push Image Template (CRUD Template Hook)",
    description="""
**Endpoint untuk di-hit oleh CMS saat ada penambahan atau update data template.**

**Alur Kerja:**
1. Clone / Pull repository frontend template dari `github_url`.
2. Deteksi framework (`template_next` → Next.js port 3000 / `template_react` → React Vite port 8080).
3. Jalankan `docker build` untuk membuat image generik template: `kominfomuaraenim/cms-mekab-user-fe:template-{id}`.
4. Push image ke Docker Hub (tag latest & tag versi).
5. Simpan metadata template ke registry lokal.
6. *(Opsional)* Jika `auto_restart_sites: true`, jalankan **Safe Batch Rollout Restart** otomatis untuk seluruh Pod desa yang menggunakan template ini tanpa downtime.
    """,
    response_model=BaseApiResponse,
    status_code=202,
)
async def build_template(
    payload: TemplateBuildRequest,
    background_tasks: BackgroundTasks,
) -> Response:
    try:
        data = payload.dict()
        template_id = int(data["id"])
        auto_restart = data.get("auto_restart_sites", False)

        background_tasks.add_task(run_build_template, data, template_id, auto_restart)

        return DefaultResponse.response_success(
            data={
                "template_id": template_id,
                "name": data.get("name"),
                "status": "building",
                "image_target": f"{DOCKER_TEMPLATE_REPO}:template-{template_id}",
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

@router.post(
    "/{template_id}/restart-all",
    summary="Manual Safe Batch Rollout Restart untuk Template",
    description="""
**Trigger manual Safe Batch Rollout Restart untuk seluruh site yang menggunakan template_id tertentu.**

Dapat digunakan saat ingin me-refresh Pod desa tanpa perlu mem-build ulang image.
Restart dilakukan secara **bertahap (batching)** dengan jeda waktu untuk menjaga CPU & RAM server tetap stabil.
    """,
    response_model=BaseApiResponse,
    status_code=202,
)
async def restart_all_by_template(
    template_id: int = Path(..., example=6, description="ID template dari CMS"),
    payload: TemplateRestartAllRequest = Body(TemplateRestartAllRequest()),
    background_tasks: BackgroundTasks = BackgroundTasks(),
) -> Response:
    try:
        batch_size = payload.batch_size
        delay_seconds = payload.delay_seconds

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
                "template_name": tmpl.get("name"),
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

@router.get(
    "",
    summary="Daftar Template Terdaftar",
    description="Mengambil seluruh daftar template yang sudah selesai di-build dan siap digunakan oleh site/desa.",
    response_model=BaseApiResponse,
)
async def list_templates() -> Response:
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


@router.get(
    "/{template_id}",
    summary="Detail Informasi Template",
    description="Mengambil informasi metadata detail satu template berdasarkan template_id.",
    response_model=BaseApiResponse,
)
async def get_template(
    template_id: int = Path(..., example=6, description="ID template dari CMS")
) -> Response:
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

    clone_dir = f"./templates/template-{template_id}"
    framework = resolve_framework(template_type, package_json_path=f"{clone_dir}/package.json")

    image_tag = f"{DOCKER_TEMPLATE_REPO}:template-{template_id}"
    image_tag_versioned = f"{DOCKER_TEMPLATE_REPO}:template-{template_id}-v{version}"

    try:
        print(f"\n🔄 [Template Build] Memulai build template-{template_id}: '{name}'")
        print(f"   📂 Clone repo ke {clone_dir}...")
        github.clone_repo(github_url, clone_dir, GITHUB_TOKEN)
        print(f"   ✅ Repo berhasil di-clone.")

        framework = resolve_framework(
            template_type, package_json_path=f"{clone_dir}/package.json"
        )
        print(f"   🔧 Framework terdeteksi: {framework}")

        print(f"   🐳 Building Docker image: {image_tag}...")
        _docker_build(clone_dir, image_tag)
        print(f"   ✅ Image '{image_tag}' berhasil di-build.")

        print(f"   📤 Pushing image ke Docker Hub...")
        _docker_push(image_tag)
        _docker_tag_and_push(image_tag, image_tag_versioned)
        print(f"   ✅ Push selesai: {image_tag} & {image_tag_versioned}")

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
    from src.Domain.Apps.Kubectl import batch_rollout_restart_by_template
    print(f"\n🔁 [Manual Restart] Memulai batch rollout restart template-{template_id}...")
    result = batch_rollout_restart_by_template(template_id, batch_size, delay_seconds)
    print(f"✅ [Manual Restart] Selesai: {result}\n")


def _docker_build(context_dir: str, image_tag: str):
    dockerfile_path = os.path.join(context_dir, "Dockerfile")
    result = subprocess.run(
        ["docker", "build", "-t", image_tag, "-f", dockerfile_path, context_dir],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker build gagal:\n{result.stderr}")


def _docker_push(image_tag: str):
    result = subprocess.run(
        ["docker", "push", image_tag],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker push gagal:\n{result.stderr}")


def _docker_tag_and_push(source_tag: str, new_tag: str):
    subprocess.run(["docker", "tag", source_tag, new_tag], check=True)
    _docker_push(new_tag)
