from fastapi import APIRouter, Request, Response
from src.Infra.Response.DefaultResponse import DefaultResponse
router = APIRouter(
    prefix="/api/v1",
    tags=["Shared"],
    responses={404: {"description": "Not found"}},
)
@router.get("/health")
async def health_check(request: Request) -> Response:
    """
    Endpoint untuk mengecek kesehatan API.
    """
    return DefaultResponse.response_success(
        data={"status": "ok"},
        message="API is healthy",
        code=200,
        status_code=200
    )
@router.get("/version")
async def version(request: Request) -> Response:
    """
    Endpoint untuk mendapatkan versi API.
    """
    return DefaultResponse.response_success(
        data={"version": "1.0.0"},
        message="Versi API berhasil diambil",
        code=200,
        status_code=200
    )
@router.get("/info")
async def info(request: Request) -> Response:
    """
    Endpoint untuk mendapatkan informasi tentang API.
    """
    info = {
        "name": "Deploy API",
        "version": "1.0.0",
        "description": "API untuk mengelola proses deployment.",
        "author": "Bryan Wahyu",
        "license": "MIT"
    }

    return DefaultResponse.response_success(
        data=info,
        message="Informasi API berhasil diambil",
        code=200,
        status_code=200
    ) 
@router.get("/docs")
async def docs(request: Request) -> Response:
    """
    Endpoint untuk mendapatkan dokumentasi API.
    """
    docs = {
        "endpoints": [
            {
                "path": "/api/health",
                "method": "GET",
                "description": "Cek kesehatan API"
            },
            {
                "path": "/api/version",
                "method": "GET",
                "description": "Dapatkan versi API"
            },
            {
                "path": "/api/info",
                "method": "GET",
                "description": "Dapatkan informasi tentang API"
            }
        ]
    }
    return DefaultResponse.response_success(
        data=docs,
        message="Dokumentasi API berhasil diambil",
        code=200,
        status_code=200
    )
