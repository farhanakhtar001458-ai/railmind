"""Health & readiness endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.config import get_settings
from app.database.session import get_db
from app.schemas.api import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    db_ok = True
    dialect = "unknown"
    try:
        db.execute(text("SELECT 1"))
        bind = db.get_bind()
        dialect = bind.dialect.name if bind is not None else "unknown"
    except Exception:
        db_ok = False
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        version=__version__,
        database_ok=db_ok,
        database_dialect=dialect,
        dataset_version=settings.dataset_version,
        llm_mode=settings.llm_mode,
        disclaimer="Synthetic research simulator — not a live railway control system.",
    )
