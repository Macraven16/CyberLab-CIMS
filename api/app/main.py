from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .config import settings
from .routers import audit, auth, cases, court, evidence, forensics, media, reports, requests, team


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_pool()
    yield
    db.close_pool()


app = FastAPI(title="CyberLab CIMS API", version="1.0-local", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition", "X-SHA256"])

for r in (auth.router, cases.router, evidence.router, forensics.router, audit.router, reports.router, requests.router, court.router, media.router, team.router):
    app.include_router(r)

# Strict production safeguard: role switcher, tamper simulator and reset exist ONLY in TEST_MODE.
if settings.TEST_MODE:
    app.include_router(auth.test_router)
    app.include_router(audit.test_router)


@app.get("/api/branding")
def branding_info():
    from .branding import logo_path
    return {"org": settings.BRAND_ORG, "unit": settings.BRAND_UNIT, "short": settings.BRAND_SHORT,
            "classification": settings.BRAND_CLASSIFICATION, "has_logo": bool(logo_path())}


@app.get("/api/branding/logo")
def branding_logo():
    from fastapi.responses import FileResponse, Response
    from .branding import logo_path
    p = logo_path()
    return FileResponse(p) if p else Response(status_code=404)


@app.get("/api/health")
def health():
    with db.tx() as cur:
        cur.execute("SELECT current_user AS db_user, now() AS db_time")
        row = cur.fetchone()
    return {"ok": True, "test_mode": settings.TEST_MODE, **row}
