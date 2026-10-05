from typing import Optional, Any, Dict, List
from pydantic import BaseModel, Field


class BaseApiResponse(BaseModel):
    data: Optional[Any] = Field(None, description="Data payload response")
    message: str = Field("Success", description="Pesan status response")
    code: int = Field(200, description="Status code internal")


# ---------------------------------------------------------------------------
# Template Schemas
# ---------------------------------------------------------------------------

class TemplateBuildRequest(BaseModel):
    id: int = Field(..., example=6, description="ID unik template dari database CMS")
    name: str = Field(..., example="White and Gray Template", description="Nama template")
    type: str = Field(
        ...,
        example="template_next",
        description="Tipe template dari CMS: 'template_next' (Next.js) atau 'template_react' (React/Vite)"
    )
    version: str = Field("latest", example="2.15", description="Versi rilis template")
    github_url: str = Field(
        ...,
        example="https://github.com/muhammadbachtiar/user-desa-template-3.git",
        description="URL Git repository template frontend"
    )
    auto_restart_sites: bool = Field(
        False,
        example=True,
        description="Jika true, jalankan otomatis Safe Batch Rollout Restart ke seluruh Pod desa yang menggunakan template ini"
    )


class TemplateRestartAllRequest(BaseModel):
    batch_size: int = Field(
        10,
        example=10,
        description="Jumlah pod deployment yang di-restart per gelombang"
    )
    delay_seconds: int = Field(
        4,
        example=4,
        description="Jeda waktu (dalam detik) antar gelombang restart untuk menjaga stabilitas CPU/RAM"
    )


# ---------------------------------------------------------------------------
# Site / Village Deployment Schemas
# ---------------------------------------------------------------------------

class DeploySiteRequest(BaseModel):
    id: Optional[int] = Field(None, example=30, description="ID site/desa dari CMS (opsional)")
    village_id: Any = Field(..., example="30", description="ID desa/site pengenal unik")
    template_id: int = Field(..., example=6, description="ID template yang dipilih untuk desa ini")
    name: str = Field(..., example="puskesmas-ujanmas", description="Nama identifier unik desa / deployment name di Kubernetes")
    domain: str = Field(..., example="puskesmas-ujanmas.muaraenimkab.go.id", description="Domain publik website desa")
    chatbot_id: Optional[str] = Field(
        "",
        example="57101eb8-d89c-4c6b-b6e2-4c299565e498",
        description="UUID chatbot AI Aruna untuk desa (opsional)"
    )


class UpdateTemplateRequest(BaseModel):
    village_id: Any = Field(..., example="30", description="ID desa yang ingin diubah templatenya")
    name: str = Field(..., example="puskesmas-ujanmas", description="Nama deployment Kubernetes desa")
    template_id: int = Field(..., example=7, description="ID template baru yang ingin diterapkan")
    domain: Optional[str] = Field(None, example="puskesmas-ujanmas.muaraenimkab.go.id", description="Domain desa (opsional jika sudah tersimpan)")
    chatbot_id: Optional[str] = Field(None, example="57101eb8-d89c-4c6b-b6e2-4c299565e498", description="ID Chatbot (opsional)")


class PullRepoRequest(BaseModel):
    name: str = Field(..., example="desa-air-asam", description="Nama direktori deployment / template untuk ditarik git pull")


# ---------------------------------------------------------------------------
# Cluster Synchronization & Failover Schemas
# ---------------------------------------------------------------------------

class PullSyncRequest(BaseModel):
    primary_url: Optional[str] = Field(
        None,
        example="https://deploy-api.muaraenimkab.go.id",
        description="URL API Server Utama (opsional, jika tidak diisi menggunakan default dari PRIMARY_API_URL di .env)"
    )
    sync_token: Optional[str] = Field(
        None,
        example="mekab-sync-secret-token-2026",
        description="Token autentikasi sinkronisasi (opsional, jika tidak diisi menggunakan SYNC_SECRET_TOKEN di .env)"
    )
    batch_size: int = Field(
        10,
        example=10,
        description="Jumlah pod desa yang di-apply per gelombang untuk mencegah lonjakan CPU/RAM"
    )
    delay_between_batches: int = Field(
        3,
        example=3,
        description="Jeda waktu (dalam detik) antar gelombang rekonsiliasi"
    )
