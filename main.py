from fastapi import FastAPI
from fastapi.responses import Response
import uvicorn
import os
from dotenv import load_dotenv
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

import src.Route.Shared as Shared
import src.Route.Deploy as Deploy
import src.Route.Template as Template
import src.Route.Sync as Sync
from src.Domain.Apps.ClusterSync import start_sync_scheduler

load_dotenv()

# Metadata OpenAPI Swagger
TAGS_METADATA = [
    {
        "name": "Template Management (CMS Platform Level)",
        "description": "Endpoint orkestrasi template frontend. Digunakan oleh CMS saat aksi **CRUD / Update Template**. Mengelola proses clone, build generic image Docker, push ke Docker Hub, serta **Safe Batch Rollout Restart** otomatis untuk seluruh pod desa yang terhubung.",
    },
    {
        "name": "Site & Village Deployment (Fast Zero-Build)",
        "description": "Endpoint pendaftaran & manajemen website desa. Menggunakan arsitektur **Zero-Build Fast Deploy** (~1–2 detik) dengan **Safe Runtime Env Injection** langsung ke Pod Kubernetes.",
    },
    {
        "name": "Cluster Synchronization & Failover (Multi-Server)",
        "description": "Endpoint rekonsiliasi & sinkronisasi cluster antar server. Mendukung arsitektur **Pull-Based Sync** dari Server Backup (K3s Traefik) ke Server Utama (K8s Caddy) tanpa perlu IP Publik pada Server Backup.",
    },
    {
        "name": "Shared & Health Check",
        "description": "Endpoint health check, versioning, dan informasi status service mini API.",
    },
]

app = FastAPI(
    title="CMS MEKAB Mini Deploy & Orchestration API",
    description="""
## 🏛️ Arsitektur CMS MEKAB Template Multi-Tenancy & Multi-Server Failover

Service orkestrasi deployment & proxy management untuk **Website Desa Kabupaten Muara Enim**.

### 🌟 Fitur Utama:
1. **Template-Based Image Multi-Tenancy**:
   - Docker image di-build dan di-push per template frontend (`kominfomuaraenim/cms-mekab-user-fe:template-{id}`).
   - Pendaftaran desa baru **tidak lagi mem-build Docker**, sehingga proses deploy selesai dalam **1–2 detik** (*Zero-Build*).
2. **Safe Runtime Env Injection**:
   - Konfigurasi desa (`VILLAGE_ID`, `DOMAIN_URL`, `CHATBOT_ID`, `API_URL`, dll.) disuntikkan secara dinamis langsung ke spec `env:` Pod container Kubernetes saat runtime.
   - Mendukung format environment standar **Next.js (`NEXT_PUBLIC_*`)** pada port 3000 dan **React/Vite (`VITE_*`)** pada port 8080.
3. **Safe Batch Rollout Restart (Anti-Overload)**:
   - Saat template diupdate, sistem dapat me-restart ratusan pod desa secara bertahap (*batching*) per gelombang dengan jeda waktu untuk menjaga CPU & RAM server tetap stabil.
4. **Dual Reverse Proxy Support**:
   - Mendukung mode **Caddy (NodePort)** untuk Primary Server dan **Traefik Ingress (ClusterIP)** untuk Backup K3s Server.
5. **Pull-Based Cluster Sync (Disaster Recovery / Failover)**:
   - Server Backup (tanpa IP Publik) dapat menarik seluruh kondisi cluster Server Utama dan menyelaraskan Pod serta Ingress Traefik secara otomatis.

---
*Dokumentasi interaktif dapat diakses di `/docs` (Swagger UI) dan `/redoc` (ReDoc).*
    """,
    version="2.1.0",
    openapi_tags=TAGS_METADATA,
    docs_url="/docs",
    redoc_url="/redoc",
    contact={
        "name": "Tim IT Diskominfo Kabupaten Muara Enim",
        "url": "https://muaraenimkab.go.id",
    },
    license_info={
        "name": "MIT License",
    },
)


@app.on_event("startup")
async def on_startup():
    """Jalankan scheduler auto-sync saat aplikasi menyala jika diaktifkan."""
    start_sync_scheduler()


# Registrasi Router
app.include_router(Shared.router)
app.include_router(Deploy.router)
app.include_router(Template.router)
app.include_router(Sync.router)


@app.get("/metrics", include_in_schema=False)
def metrics_endpoint() -> Response:
    """Expose Prometheus metrics for scraping (Grafana via Prometheus)."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    host = os.getenv("UVICORN_HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 5000))

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=False,
        workers=1,
        log_level="info",
        proxy_headers=True,
    )
