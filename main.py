from fastapi import FastAPI
from fastapi.responses import Response
import uvicorn
import os
import src.Route.Shared as Shared
import src.Route.Deploy as Deploy
import src.Route.Template as Template
from dotenv import load_dotenv
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
load_dotenv()
app = FastAPI()


# (Opsional) contoh endpoint
app.include_router(Shared.router)
app.include_router(Deploy.router)
app.include_router(Template.router)


@app.get("/metrics", include_in_schema=False)
def metrics_endpoint() -> Response:
    """Expose Prometheus metrics for scraping (Grafana via Prometheus)."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

if __name__ == "__main__":
    # Bisa ambil dari environment variable juga
    host = os.getenv("UVICORN_HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 4500))

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=False,       # set True jika local dev
        workers=1,          # increase in production if needed
        log_level="info",
        proxy_headers=True
    )
