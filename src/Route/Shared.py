from fastapi import APIRouter, Request, Response
from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Domain.Schema.ApiSchema import BaseApiResponse

router = APIRouter(
    prefix="/api/v1",
    tags=["Shared & Health Check"],
    responses={404: {"description": "Not found"}},
)


@router.get(
    "/health",
    summary="Cek Status Kesehatan API",
    description="Endpoint untuk memverifikasi bahwa service API sedang berjalan secara normal.",
    response_model=BaseApiResponse,
)
async def health_check() -> Response:
    return DefaultResponse.response_success(
        data={"status": "ok"},
        message="API is healthy",
        code=200,
        status_code=200,
    )


@router.get(
    "/version",
    summary="Cek Versi API",
    description="Endpoint untuk mendapatkan nomor versi service API yang sedang aktif.",
    response_model=BaseApiResponse,
)
async def version() -> Response:
    return DefaultResponse.response_success(
        data={"version": "2.0.0", "architecture": "Template Multi-Tenancy"},
        message="Versi API berhasil diambil",
        code=200,
        status_code=200,
    )


@router.get(
    "/info",
    summary="Informasi Service API",
    description="Endpoint untuk mendapatkan informasi umum mengenai deskripsi, author, dan lisensi service.",
    response_model=BaseApiResponse,
)
async def info() -> Response:
    info_data = {
        "name": "CMS MEKAB Mini Deploy & Orchestration API",
        "version": "2.0.0",
        "description": "API Orkestrasi Kubernetes & Template Multi-Tenancy untuk CMS Website Desa Muara Enim.",
        "author": "Diskominfo Muara Enim",
        "license": "MIT",
    }
    return DefaultResponse.response_success(
        data=info_data,
        message="Informasi API berhasil diambil",
        code=200,
        status_code=200,
    )
