import os
from fastapi import APIRouter, Request, Response, BackgroundTasks, Header, Body
from dotenv import load_dotenv

from src.Infra.Response.DefaultResponse import DefaultResponse
from src.Domain.Schema.ApiSchema import PullSyncRequest, BaseApiResponse
from src.Domain.Apps.ClusterSync import (
    export_cluster_state,
    pull_and_sync_from_primary,
    get_sync_history,
    SERVER_ROLE,
    SYNC_SECRET_TOKEN,
)

load_dotenv()

router = APIRouter(
    prefix="/api/v1",
    tags=["Cluster Synchronization & Failover (Multi-Server)"],
    responses={
        401: {"description": "Unauthorized - Token sinkronisasi tidak valid"},
        404: {"description": "Not Found"},
        500: {"description": "Internal Server Error"},
    },
)


# ---------------------------------------------------------------------------
# Endpoint: Export Cluster State (Dijalankan di Server Utama)
# ---------------------------------------------------------------------------

@router.get(
    "/cluster/export-state",
    summary="Export Snapshot State Cluster (Sisi Server Utama)",
    description="""
**Endpoint yang dipanggil oleh Server Backup untuk mengambil snapshot kondisi terkini Server Utama.**

Mengembalikan seluruh daftar template yang terdaftar beserta seluruh konfigurasi 281+ deployment desa aktif.
Dilindungi oleh header `X-Sync-Token` untuk keamanan.
    """,
    response_model=BaseApiResponse,
)
async def export_state(
    request: Request,
    x_sync_token: str = Header(None, alias="X-Sync-Token", description="Token otorisasi sinkronisasi"),
) -> Response:
    expected_token = os.getenv("SYNC_SECRET_TOKEN", "")

    # Validasi token jika token diset di .env
    if expected_token and x_sync_token != expected_token:
        return DefaultResponse.response_error(
            message="Otorisasi gagal: Token X-Sync-Token tidak valid atau tidak disertakan.",
            code=401,
            status_code=401,
        )

    state = export_cluster_state()
    return DefaultResponse.response_success(
        data=state,
        message="Cluster state snapshot berhasil di-export",
        code=200,
        status_code=200,
    )


# ---------------------------------------------------------------------------
# Endpoint: Pull & Sync from Primary (Dijalankan di Server Backup)
# ---------------------------------------------------------------------------

@router.post(
    "/sync/pull-from-primary",
    summary="Tarik & Sinkronkan Data dari Server Utama (Sisi Server Backup)",
    description="""
**Endpoint untuk memicu rekonsiliasi manual (Pull-Based Sync) pada Server Backup.**

**Langkah yang Dijalankan:**
1. Menghubungi endpoint `/api/v1/cluster/export-state` di Server Utama.
2. Memperbarui registry template lokal.
3. Membandingkan seluruh desa dan membuat Deployment + ClusterIP Service + Ingress Traefik di K3s lokal secara bertahap (*Safe Batching*).
4. Menjaga Server Backup selalu siap (*Active-Standby*) untuk failover DNS BIND9 sewaktu-waktu.
    """,
    response_model=BaseApiResponse,
    status_code=202,
)
async def trigger_pull_sync(
    background_tasks: BackgroundTasks,
    payload: PullSyncRequest = Body(PullSyncRequest()),
) -> Response:
    try:
        primary_url = payload.primary_url
        sync_token = payload.sync_token
        batch_size = payload.batch_size
        delay = payload.delay_between_batches

        background_tasks.add_task(
            pull_and_sync_from_primary,
            primary_url=primary_url,
            sync_token=sync_token,
            batch_size=batch_size,
            delay_between_batches=delay,
        )

        return DefaultResponse.response_success(
            data={
                "status": "sync_in_progress",
                "batch_size": batch_size,
                "delay_between_batches": delay,
            },
            message="Proses sinkronisasi dari Server Utama dimulai di background",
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
# Endpoint: Status Riwayat Sinkronisasi (Sisi Server Backup)
# ---------------------------------------------------------------------------

@router.get(
    "/sync/status",
    summary="Cek Status & Riwayat Sinkronisasi",
    description="Melihat status sinkronisasi terakhir, jumlah desa yang berhasil di-sync, dan riwayat rekonsiliasi cluster.",
    response_model=BaseApiResponse,
)
async def get_sync_status_endpoint() -> Response:
    try:
        history = get_sync_history()
        return DefaultResponse.response_success(
            data={
                "server_role": SERVER_ROLE,
                "sync_history": history,
            },
            message="Status sinkronisasi berhasil diambil",
            code=200,
            status_code=200,
        )
    except Exception as e:
        return DefaultResponse.response_error(
            message=str(e),
            code=500,
            status_code=500,
        )
