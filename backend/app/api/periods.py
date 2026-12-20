from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import (
    AccountingPeriod,
    JournalEntry,
    JournalEntryLine,
    Voucher,
)

router = APIRouter(prefix="/periods", tags=["Contabilidad"])
WRITE_ROLES = {"OWNER", "ADMIN", "ACCOUNTANT"}
ADMIN_ROLES = {"OWNER", "ADMIN"}


@router.get("", summary="Consultar periodos contables")
def list_periods(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict]:
    periods = db.scalars(
        select(AccountingPeriod)
        .where(AccountingPeriod.business_id == ctx.business_id)
        .order_by(AccountingPeriod.period_year.desc(), AccountingPeriod.period_month.desc())
    ).all()
    return [
        {"id": str(p.id), "year": p.period_year, "month": p.period_month, "status": p.status}
        for p in periods
    ]



from pydantic import BaseModel, Field, model_validator

class AccountingPeriodCreate(BaseModel):
    year: int = Field(ge=2000, le=2200)
    month: int = Field(ge=1, le=12)


@router.post("", status_code=201, summary="Crear período contable")
def create_period(
    payload: AccountingPeriodCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para crear períodos.")
    existing = db.scalar(
        select(AccountingPeriod).where(
            AccountingPeriod.business_id == ctx.business_id,
            AccountingPeriod.period_year == payload.year,
            AccountingPeriod.period_month == payload.month,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="El período contable ya existe.")
    period = AccountingPeriod(
        business_id=ctx.business_id,
        period_year=payload.year,
        period_month=payload.month,
        status="OPEN",
    )
    db.add(period)
    try:
        db.commit()
        db.refresh(period)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="No fue posible crear el período; verifica si ya existe.") from exc
    return {
        "id": str(period.id),
        "year": period.period_year,
        "month": period.period_month,
        "status": period.status,
        "message": "Período contable creado correctamente.",
    }

@router.post("/{period_id}/close", summary="Cerrar período contable")
def close_period(
    period_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para cerrar períodos.")

    period = db.scalar(
        select(AccountingPeriod)
        .where(AccountingPeriod.id == period_id, AccountingPeriod.business_id == ctx.business_id)
        .with_for_update()
    )
    if period is None:
        raise HTTPException(status_code=404, detail="El período contable no existe.")
    if period.status == "CLOSED":
        raise HTTPException(status_code=409, detail="El período ya está cerrado.")
    if period.status not in {"OPEN", "REOPENED", "REVIEW"}:
        raise HTTPException(status_code=409, detail="El período no se puede cerrar desde su estado actual.")

    drafts = db.scalar(
        select(func.count(Voucher.id))
        .join(
            JournalEntry,
            and_(
                JournalEntry.voucher_id == Voucher.id,
                JournalEntry.business_id == Voucher.business_id,
            ),
        )
        .where(
            Voucher.business_id == ctx.business_id,
            Voucher.status == "DRAFT",
            JournalEntry.accounting_period_id == period.id,
        )
    ) or 0
    if drafts:
        raise HTTPException(
            status_code=409,
            detail=f"No se puede cerrar: existen {drafts} comprobantes en borrador.",
        )

    totals = db.execute(
        select(
            func.coalesce(func.sum(JournalEntryLine.debit), 0),
            func.coalesce(func.sum(JournalEntryLine.credit), 0),
        )
        .join(
            JournalEntry,
            and_(
                JournalEntry.id == JournalEntryLine.journal_entry_id,
                JournalEntry.business_id == JournalEntryLine.business_id,
            ),
        )
        .join(
            Voucher,
            and_(
                Voucher.id == JournalEntry.voucher_id,
                Voucher.business_id == JournalEntry.business_id,
            ),
        )
        .where(
            JournalEntry.business_id == ctx.business_id,
            JournalEntry.accounting_period_id == period.id,
            Voucher.status == "POSTED",
        )
    ).one()
    debit_total, credit_total = totals
    if debit_total != credit_total:
        raise HTTPException(status_code=409, detail="No se puede cerrar: el período tiene un descuadre contable.")

    period.status = "CLOSED"
    period.closed_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "id": str(period.id),
        "status": period.status,
        "debit_total": str(debit_total),
        "credit_total": str(credit_total),
        "message": "Período cerrado correctamente.",
    }


@router.post("/{period_id}/reopen", summary="Reabrir período contable")
def reopen_period(
    period_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if ctx.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Solo el propietario o administrador puede reabrir períodos.")

    period = db.scalar(
        select(AccountingPeriod)
        .where(AccountingPeriod.id == period_id, AccountingPeriod.business_id == ctx.business_id)
        .with_for_update()
    )
    if period is None:
        raise HTTPException(status_code=404, detail="El período contable no existe.")
    if period.status != "CLOSED":
        raise HTTPException(status_code=409, detail="Solo se pueden reabrir períodos cerrados.")

    period.status = "REOPENED"
    period.closed_at = None
    db.commit()
    return {
        "id": str(period.id),
        "status": period.status,
        "message": "Período reabierto correctamente.",
    }
