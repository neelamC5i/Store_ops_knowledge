"""Liveness and readiness probes."""
from fastapi import APIRouter, Response, status

from app.core.config import settings
from app.models.api_schemas import HealthResponse
from app.storage.sqlite_db import get_connection

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health_check():
    return HealthResponse(status="ok", message="Service is running")


@router.get("/health/ready")
def readiness(response: Response):
    checks = {}
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["database"] = f"error: {exc.__class__.__name__}"
    try:
        from app.storage import vector_store
        vector_store.get_collection().count()
        checks["vector_store"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["vector_store"] = f"error: {exc.__class__.__name__}"
    checks["llm_provider"] = settings.llm_provider
    checks["llm_configured"] = "ok" if (settings.llm_provider == "ollama" or settings.groq_api_key) else "missing GROQ_API_KEY"
    ok = all(v == "ok" or k == "llm_provider" for k, v in checks.items() if k != "llm_configured")
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ready" if ok else "degraded", "checks": checks}
