from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import AccountingPeriod, ChartOfAccount, JournalEntry, JournalEntryLine, ProductionCycleMirror, Voucher
from app.models.third_party import ThirdParty
from app.schemas.voucher import VoucherCreate

router = APIRouter(prefix="/vouchers", tags=["Contabilidad"])
WRITE_ROLES = {"OWNER", "ADMIN", "ACCOUNTANT"}

def voucher_payload(voucher: Voucher, entry: JournalEntry, lines: list[JournalEntryLine]) -> dict:
    return {"id": str(voucher.id), "voucher_number": voucher.voucher_number, "voucher_type": voucher.voucher_type, "description": voucher.description, "third_party_id": str(voucher.third_party_id) if voucher.third_party_id else None, "external_reference": voucher.external_reference, "reversal_of_voucher_id": str(voucher.reversal_of_voucher_id) if voucher.reversal_of_voucher_id else None, "status": voucher.status, "entry_date": entry.entry_date.isoformat(), "accounting_period_id": str(entry.accounting_period_id), "debit_total": str(sum((line.debit for line in lines), Decimal("0.00"))), "credit_total": str(sum((line.credit for line in lines), Decimal("0.00"))), "posted_at": voucher.posted_at.isoformat() if voucher.posted_at else None, "lines": [{"id": str(line.id), "line_number": line.line_number, "account_id": str(line.account_id), "production_cycle_id": str(line.production_cycle_id) if line.production_cycle_id else None, "memo": line.memo, "debit": str(line.debit), "credit": str(line.credit)} for line in lines]}

@router.get("", summary="Listar comprobantes")
def list_vouchers(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(Voucher, JournalEntry).join(JournalEntry, (JournalEntry.business_id == Voucher.business_id) & (JournalEntry.voucher_id == Voucher.id)).where(Voucher.business_id == ctx.business_id).order_by(JournalEntry.entry_date.desc(), Voucher.voucher_number.desc()).limit(100)).all()
    result = []
    for voucher, entry in rows:
        lines = list(db.scalars(select(JournalEntryLine).where(JournalEntryLine.business_id == ctx.business_id, JournalEntryLine.journal_entry_id == entry.id).order_by(JournalEntryLine.line_number)).all())
        result.append(voucher_payload(voucher, entry, lines))
    return result

@router.post("", status_code=status.HTTP_201_CREATED, summary="Crear comprobante en borrador")
def create_voucher(payload: VoucherCreate, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> dict:
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para crear comprobantes.")
    # Serialize voucher creation against period close and annual close.
    period = db.scalar(select(AccountingPeriod).where(AccountingPeriod.id == payload.accounting_period_id, AccountingPeriod.business_id == ctx.business_id).with_for_update())
    if period is None:
        raise HTTPException(status_code=404, detail="El periodo contable no existe.")
    if period.status not in {"OPEN", "REOPENED"}:
        raise HTTPException(status_code=409, detail="El periodo contable está cerrado o en revisión.")
    if (payload.entry_date.year, payload.entry_date.month) != (period.period_year, period.period_month):
        raise HTTPException(status_code=422, detail="La fecha del comprobante no corresponde al periodo seleccionado.")
    if payload.third_party_id:
        party = db.scalar(select(ThirdParty).where(
            ThirdParty.id == payload.third_party_id,
            ThirdParty.business_id == ctx.business_id,
            ThirdParty.is_active.is_(True),
        ))
        if party is None:
            raise HTTPException(status_code=422, detail="El tercero no existe, está inactivo o no pertenece a esta empresa.")
    account_ids = {line.account_id for line in payload.lines}
    accounts = list(db.scalars(select(ChartOfAccount).where(ChartOfAccount.business_id == ctx.business_id, ChartOfAccount.id.in_(account_ids))).all())
    account_map = {account.id: account for account in accounts}
    if len(account_map) != len(account_ids):
        raise HTTPException(status_code=422, detail="Una o más cuentas no pertenecen a esta empresa.")
    for account in accounts:
        if not account.is_active or not account.is_postable:
            raise HTTPException(status_code=422, detail=f"La cuenta {account.code} no está activa o no permite movimientos.")
    cycle_ids = {line.production_cycle_id for line in payload.lines if line.production_cycle_id}
    if cycle_ids:
        cycles = list(db.scalars(select(ProductionCycleMirror).where(ProductionCycleMirror.business_id == ctx.business_id, ProductionCycleMirror.id.in_(cycle_ids))).all())
        if len(cycles) != len(cycle_ids):
            raise HTTPException(status_code=422, detail="Un ciclo productivo no pertenece a esta empresa o no está sincronizado.")
    try:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('aquaconta_voucher_number'), hashtext(:business_id))"), {"business_id": str(ctx.business_id)})
        last_number = db.scalar(select(func.max(Voucher.voucher_number)).where(Voucher.business_id == ctx.business_id)) or 0
        voucher = Voucher(business_id=ctx.business_id, voucher_number=last_number + 1, voucher_type=payload.voucher_type, description=payload.description.strip(), third_party_id=payload.third_party_id, external_reference=payload.external_reference.strip() if payload.external_reference else None, status="DRAFT")
        db.add(voucher); db.flush()
        entry = JournalEntry(business_id=ctx.business_id, voucher_id=voucher.id, accounting_period_id=period.id, entry_date=payload.entry_date, description=payload.description.strip())
        db.add(entry); db.flush()
        lines = [JournalEntryLine(business_id=ctx.business_id, journal_entry_id=entry.id, line_number=index, account_id=line.account_id, production_cycle_id=line.production_cycle_id, memo=line.memo, debit=line.debit, credit=line.credit) for index, line in enumerate(payload.lines, start=1)]
        db.add_all(lines); db.commit()
        db.refresh(voucher); db.refresh(entry)
        for line in lines: db.refresh(line)
        return voucher_payload(voucher, entry, lines)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No fue posible guardar el comprobante por una restricción contable.")

@router.post("/{voucher_id}/post", summary="Contabilizar comprobante")
def post_voucher(voucher_id: UUID, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> dict[str, str]:
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para contabilizar comprobantes.")
    voucher = db.scalar(select(Voucher).where(Voucher.id == voucher_id, Voucher.business_id == ctx.business_id).with_for_update())
    if voucher is None:
        raise HTTPException(status_code=404, detail="Comprobante no encontrado.")
    if voucher.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Solo se pueden contabilizar comprobantes en borrador.")
    # Lock the period before posting. This serializes posting against period
    # close/reopen and annual close, preventing a voucher from being posted
    # after a concurrent close has already validated the draft count.
    entry = db.scalar(
        select(JournalEntry).where(
            JournalEntry.business_id == ctx.business_id,
            JournalEntry.voucher_id == voucher.id,
        ).with_for_update()
    )
    if entry is None:
        raise HTTPException(status_code=409, detail="El comprobante no tiene un asiento contable.")
    period = db.scalar(
        select(AccountingPeriod).where(
            AccountingPeriod.business_id == ctx.business_id,
            AccountingPeriod.id == entry.accounting_period_id,
        ).with_for_update()
    )
    if period is None or period.status not in {"OPEN", "REOPENED"}:
        raise HTTPException(status_code=409, detail="El período contable está cerrado o no disponible.")
    if (entry.entry_date.year, entry.entry_date.month) != (period.period_year, period.period_month):
        raise HTTPException(status_code=422, detail="La fecha del asiento no corresponde al período contable.")
    voucher.status = "POSTED"
    voucher.posted_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No se pudo contabilizar el comprobante.")
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail="El comprobante no superó las validaciones contables.") from exc
    return {"id": str(voucher.id), "status": voucher.status, "message": "Comprobante contabilizado correctamente."}
