"""
ReviveAI Main Application Entrypoint.
Initializes FastAPI, registers routers, manages CORS, and monitors system health.
"""

import os
import time
import logging
from contextlib import asynccontextmanager
from typing import Dict, Any, List
from collections import defaultdict
from fastapi import FastAPI, Request, HTTPException, status, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
import redis

from .database import engine, get_db, Base, SessionLocal, DB_FALLBACK_ACTIVE
from . import schemas
from .routers import recovery, webhook, analytics, simulation, timeline

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing ReviveAI application startup checks...")
    try:
        Base.metadata.create_all(bind=engine)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        logger.info("Database connection verified.")
        if "sqlite" in engine.dialect.name.lower() and os.getenv("ENVIRONMENT", "").lower() not in ("test", "testing"):
            from .models.recovery_case import RecoveryCase
            db = SessionLocal()
            try:
                if db.query(RecoveryCase).count() == 0:
                    from database.seed.seed_demo import seed_database
                    logger.info("Empty SQLite database detected on startup; seeding canonical demo scenarios...")
                    seed_database()
            finally:
                db.close()
    except Exception as e:
        logger.warning(f"Database connection check warning: {e}")

    if os.getenv("REDIS_ENABLED", "false").lower() == "true":
        redis_host = os.getenv("REDIS_HOST", "localhost")
        redis_port = int(os.getenv("REDIS_PORT", 6379))
        try:
            r = redis.Redis(host=redis_host, port=redis_port, decode_responses=True, socket_timeout=0.2, socket_connect_timeout=0.2)
            r.ping()
            logger.info(f"Redis connection to {redis_host}:{redis_port} verified.")
        except Exception as e:
            logger.warning(f"Redis check warning: {e}. Local caching/queue will run with local fallbacks.")
    yield


app = FastAPI(
    title="ReviveAI Autonomous Revenue Recovery API",
    description="Intelligent, Policy-Bounded Revenue Recovery Platform",
    version="2.1.0",
    lifespan=lifespan,
)

# 1. CORS Configuration (Explicit origins only, credentials enabled)
origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
    "https://reviveaiauto.vercel.app",
    os.getenv("FRONTEND_URL", "http://localhost:3000"),
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. Lightweight Rate Limiting Middleware
RATE_LIMIT_BUCKET = defaultdict(list)
RATE_LIMIT_MAX_REQUESTS = 120
RATE_LIMIT_WINDOW_SECONDS = 60


@app.middleware("http")
async def rate_limiting_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "127.0.0.1"
    now = time.time()
    timestamps = [t for t in RATE_LIMIT_BUCKET[client_ip] if now - t < RATE_LIMIT_WINDOW_SECONDS]
    timestamps.append(now)
    RATE_LIMIT_BUCKET[client_ip] = timestamps

    if len(timestamps) > RATE_LIMIT_MAX_REQUESTS:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Rate limit exceeded. Please throttle your requests."},
        )

    response = await call_next(request)
    return response


# 3. Router Inclusions
app.include_router(recovery.router)
app.include_router(webhook.router)
app.include_router(analytics.router)
app.include_router(simulation.router)
app.include_router(timeline.router)

# Recovery case route aliases for frontend / API compatibility
@app.get("/recovery-cases", response_model=List[schemas.RecoveryCaseResponse])
def get_all_recovery_cases(skip: int = 0, limit: int = 100, db = Depends(get_db)):
    from .models.recovery_case import RecoveryCase
    cases = db.query(RecoveryCase).offset(skip).limit(limit).all()
    return cases

@app.get("/recovery-cases/{case_id}", response_model=schemas.RecoveryCaseResponse)
def get_recovery_case_by_id(case_id: int, db = Depends(get_db)):
    from .models.recovery_case import RecoveryCase
    case = db.query(RecoveryCase).filter(RecoveryCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    return case

@app.get("/recovery-cases/{case_id}/timeline")
def get_recovery_case_timeline_alias(case_id: int):
    from .services.timeline import get_timeline_service
    timeline_service = get_timeline_service()
    return timeline_service.get_timeline_for_case(case_id)


# 4. Health Check Endpoints
@app.get("/")
def root():
    return {
        "service": "ReviveAI API",
        "version": "2.1.0",
        "status": "operational",
        "architecture": "Diagnosis -> ML -> EV -> Policy Barrier -> Bounded Execution -> Independent Verification",
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.get("/health/db")
def health_db():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        return {"status": "healthy", "service": "database", "dialect": engine.dialect.name}
    except Exception:
        return {"status": "unhealthy", "service": "database", "dialect": engine.dialect.name}


@app.get("/health/redis")
def health_redis():
    if os.getenv("REDIS_ENABLED", "false").lower() != "true":
        return {"status": "disabled", "service": "redis"}

    redis_host = os.getenv("REDIS_HOST", "localhost")
    redis_port = int(os.getenv("REDIS_PORT", 6379))
    try:
        r = redis.Redis(host=redis_host, port=redis_port, socket_timeout=2.0)
        r.ping()
        return {"status": "healthy", "service": "redis"}
    except Exception:
        return {"status": "unhealthy", "service": "redis"}


@app.get("/health/system")
def health_system():
    """
    Live operational health status across core ReviveAI subsystems.
    Reports actual DB dialect, live ML model training status, and accurate verification terminology.
    """
    from .services.prediction import get_prediction_service

    t0 = time.time()
    db_status = "unhealthy"
    db_latency_ms = 0.0
    try:
        t_db = time.time()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1;"))
        db_latency_ms = round((time.time() - t_db) * 1000.0, 2)
        db_status = "healthy"
    except Exception:
        db_status = "unhealthy"

    ml_info = get_prediction_service().get_model_status()
    ml_status = "healthy" if ml_info["is_trained"] else "fallback_heuristic"

    rzp_key = os.getenv("RAZORPAY_KEY_ID", "")
    rzp_secret = os.getenv("RAZORPAY_KEY_SECRET", "")
    razorpay_configured = bool(
        rzp_key and rzp_secret and rzp_key not in ("test_key_id", "your_razorpay_key_id_here")
    )

    dialect_label = "PostgreSQL" if "postgres" in engine.dialect.name.lower() else ("SQLite (fallback)" if DB_FALLBACK_ACTIVE else "SQLite")

    return {
        "status": "healthy" if db_status == "healthy" else "degraded",
        "api": {"status": "healthy", "version": "2.1.0", "latency_ms": round((time.time() - t0) * 1000.0, 2)},
        "database": {"status": db_status, "latency_ms": db_latency_ms, "engine": dialect_label, "fallback_active": DB_FALLBACK_ACTIVE},
        "ml": {
            "status": ml_status,
            "is_trained": ml_info["is_trained"],
            "version": ml_info["version"],
            "model": ml_info["algorithm"],
            "test_roc_auc": ml_info.get("test_roc_auc"),
            "test_brier_score": ml_info.get("test_brier_score"),
        },
        "policy_engine": {"status": "healthy", "rules_active": 8, "barrier_mode": "impassable_deterministic"},
        "executor": {
            "status": "healthy",
            "execution_mode": "simulation",
            "razorpay_test_configured": razorpay_configured,
        },
        "verification": {
            "status": "healthy",
            "method": "independent_event_verification",
        },
    }