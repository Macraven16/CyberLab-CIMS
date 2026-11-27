from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .config import settings
from .routers import audit, auth, cases, evidence, forensics


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_pool()
    yield
    db.close_pool()


app = FastAPI(title="CyberLab CIMS API", version="1.0-local", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition", "X-SHA256"])

for r in (auth.router, cases.router, evidence.router, forensics.router, audit.router):
    app.include_router(r)

# Strict production safeguard: role switcher, tamper simulator and reset exist ONLY in TEST_MODE.
if settings.TEST_MODE:
    app.include_router(auth.test_router)
    app.include_router(audit.test_router)


@app.get("/api/health")
def health():
    with db.tx() as cur:
        cur.execute("SELECT current_user AS db_user, now() AS db_time")
        row = cur.fetchone()
    return {"ok": True, "test_mode": settings.TEST_MODE, **row}
