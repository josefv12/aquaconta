from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(tags=["Sistema"])


@router.get("/health/live", summary="Disponibilidad del proceso API")
def liveness() -> dict[str, str]:
    return {"status": "ok", "service": "aquaconta-api"}


@router.get("/health", summary="Disponibilidad de API y base de datos")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1")).scalar_one()
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="La base de datos no está disponible.") from exc
    return {"status": "ok", "service": "aquaconta-api", "database": "ok", "version": "0.1.0"}
