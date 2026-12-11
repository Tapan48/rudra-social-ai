from fastapi import APIRouter
from sqlalchemy import text

from app.config import get_settings
from app.db import engine

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    db_status = "ok"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_status = "unavailable"
    s = get_settings()
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "db": db_status,
        "queue_backend": s.queue_backend,
        "ai_configured": bool(s.openai_api_key),
        "publisher": "mock",
    }
