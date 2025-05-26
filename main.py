from fastapi import FastAPI
import uvicorn
import os
import src.Route.Shared as Shared
import src.Route.Deploy as Deploy
from dotenv import load_dotenv
load_dotenv()
app = FastAPI()


# (Opsional) contoh endpoint
app.include_router(Shared.router)
app.include_router(Deploy.router)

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
