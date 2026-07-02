"""
Main FastAPI application entry point.

Startup sequence:
1. Load settings from .env
2. Start health-check endpoint immediately (non-blocking)
3. Create all database tables in background thread (idempotent)
4. Mount all API routers
"""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, Base

# Import all models so SQLAlchemy registers them before create_all()
import app.models  # noqa: F401

from app.routers import auth, requests, deployments, approvals, ai, tfvars
from app.routers import optimization

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Track DB readiness
_db_ready = False


def _init_db_background():
    """Run DB migrations in a background thread so startup doesn't block."""
    global _db_ready
    import time
    for attempt in range(10):
        try:
            logger.info(f"DB init attempt {attempt + 1}/10…")
            Base.metadata.create_all(bind=engine)
            logger.info("Database tables created/verified.")

            # Seed dev user
            try:
                from app.database import SessionLocal
                from app.models.user import User
                db = SessionLocal()
                if not db.query(User).filter(User.id == "dev-user-001").first():
                    dev_user = User(
                        id="dev-user-001",
                        azure_oid="dev-oid-001",
                        email="dev@infraplatform.local",
                        display_name="Dev User",
                        role="user",
                    )
                    db.add(dev_user)
                    db.commit()
                    logger.info("Seeded dev user (dev-user-001)")
                db.close()
            except Exception as seed_err:
                logger.warning(f"Dev user seed skipped: {seed_err}")

            _db_ready = True
            return
        except Exception as e:
            logger.warning(f"DB init attempt {attempt + 1} failed: {e}")
            time.sleep(10)  # Wait 10s between retries

    logger.error("DB init failed after 10 attempts — app continues without DB migration.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.
    On startup: launch DB init in a background thread so the app can
    serve health-checks immediately while DB connection is being established.
    """
    logger.info("Starting up — launching DB init in background thread…")
    db_thread = threading.Thread(target=_init_db_background, daemon=True)
    db_thread.start()
    logger.info("App startup complete — health endpoint is live.")
    yield
    logger.info("Shutting down.")


app = FastAPI(
    title="Infra Platform API",
    description="Self-service Azure infrastructure provisioning platform",
    version="0.1.0",
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────
# During development the React dev server runs on localhost:3000.
# In production this is tightened to the actual frontend domain.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",  # infra-platform frontend (FinRAG conflict resolved)
        "http://localhost:5173",  # Vite default dev server
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(requests.router)
app.include_router(deployments.router)
app.include_router(approvals.router)
app.include_router(ai.router)
app.include_router(tfvars.router)
app.include_router(optimization.router)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health", tags=["health"])
async def health_check():
    """
    Liveness probe used by Azure Container Apps and docker-compose healthcheck.
    Returns 200 OK with basic app info.
    """
    return {
        "status": "healthy",
        "environment": settings.environment,
        "version": "0.1.0",
    }


@app.get("/", tags=["health"])
async def root():
    """Root endpoint — confirms the API is reachable."""
    return {"message": "Infra Platform API is running. Visit /docs for the API reference."}
