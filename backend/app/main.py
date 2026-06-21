"""
Main FastAPI application entry point.

Startup sequence:
1. Load settings from .env
2. Create all database tables (idempotent — safe to run every boot)
3. Mount all API routers
4. Expose health-check endpoint
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, Base

# Import all models so SQLAlchemy registers them before create_all()
import app.models  # noqa: F401

from app.routers import auth, requests, deployments, approvals, ai, tfvars

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.
    On startup: create DB tables if they don't exist yet.
    """
    logger.info("Starting up — creating database tables if needed…")
    Base.metadata.create_all(bind=engine)
    logger.info("Database tables ready.")
    # ── Seed a dev user for Phase 2 (pre-auth) ───────────────────────────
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
    except Exception as e:
        logger.warning(f"Dev user seed skipped: {e}")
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
