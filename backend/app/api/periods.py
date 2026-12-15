from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import AccountingPeriod

router = APIRouter(prefix="/periods", tags=["Contabilidad"])

@router.get("", summary="Consultar periodos contables")
def list_periods(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[dict]:
    periods = db.scalars(select(AccountingPeriod).where(AccountingPeriod.business_id == ctx.business_id).order_by(AccountingPeriod.period_year.desc(), AccountingPeriod.period_month.desc())).all()
    return [{"id": str(p.id), "year": p.period_year, "month": p.period_month, "status": p.status} for p in periods]
