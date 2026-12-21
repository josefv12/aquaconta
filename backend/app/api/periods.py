from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, func, select, text
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import (
    AccountingPeriod,
    ChartOfAccount,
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



from pydantic import BaseModel, Field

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


@router.get("/annual-close-readiness/{year}", summary="Validar requisitos previos del cierre anual")
def annual_close_readiness(
    year: int,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if year < 2000 or year > 2200:
        raise HTTPException(status_code=422, detail="El año debe estar entre 2000 y 2200.")
    periods = db.scalars(
        select(AccountingPeriod)
        .where(AccountingPeriod.business_id == ctx.business_id, AccountingPeriod.period_year == year)
        .order_by(AccountingPeriod.period_month)
    ).all()
    by_month = {period.period_month: period for period in periods}
    missing_months = [month for month in range(1, 13) if month not in by_month]
    non_closed_months = [month for month, period in by_month.items() if (month < 12 and period.status != "CLOSED") or (month == 12 and period.status not in {"OPEN", "REOPENED"})]
    draft_count = db.scalar(
        select(func.count(Voucher.id))
        .join(JournalEntry, and_(JournalEntry.voucher_id == Voucher.id, JournalEntry.business_id == Voucher.business_id))
        .join(AccountingPeriod, and_(AccountingPeriod.id == JournalEntry.accounting_period_id, AccountingPeriod.business_id == JournalEntry.business_id))
        .where(Voucher.business_id == ctx.business_id, AccountingPeriod.period_year == year, Voucher.status == "DRAFT")
    ) or 0
    accounts = db.execute(
        select(ChartOfAccount.id, ChartOfAccount.code, ChartOfAccount.name, ChartOfAccount.is_active, ChartOfAccount.is_postable, ChartOfAccount.account_type, ChartOfAccount.normal_balance)
        .where(ChartOfAccount.business_id == ctx.business_id, ChartOfAccount.code.in_(["3201", "3301"]))
    ).all()
    account_map = {row.code: row for row in accounts}
    missing_accounts = [code for code in ["3201", "3301"] if code not in account_map or not account_map[code].is_active or not account_map[code].is_postable]
    invalid_accounts = [
        code for code, row in account_map.items()
        if row.is_active and row.is_postable and (row.account_type != "EQUITY" or row.normal_balance != "C")
    ]
    current_result_balance = Decimal("0.00")
    if "3301" in account_map:
        current_result_totals = db.execute(
            select(
                func.coalesce(func.sum(JournalEntryLine.debit), 0),
                func.coalesce(func.sum(JournalEntryLine.credit), 0),
            )
            .join(JournalEntry, and_(JournalEntry.id == JournalEntryLine.journal_entry_id, JournalEntry.business_id == ctx.business_id))
            .join(Voucher, and_(Voucher.id == JournalEntry.voucher_id, Voucher.business_id == ctx.business_id))
            .where(
                JournalEntry.business_id == ctx.business_id,
                JournalEntry.entry_date <= date(year, 12, 31),
                JournalEntryLine.account_id == account_map["3301"].id,
                Voucher.status.in_(["POSTED", "REVERSED"]),
            )
        ).one()
        current_result_balance = Decimal(current_result_totals[1]) - Decimal(current_result_totals[0])
    existing_close = db.scalar(
        select(func.count(Voucher.id)).where(
            Voucher.business_id == ctx.business_id,
            Voucher.voucher_type == "CLOSING",
            Voucher.external_reference == f"CIERRE-ANUAL-{year}",
            Voucher.status != "VOID",
        )
    ) or 0
    result_rows = db.execute(
        select(
            ChartOfAccount.account_type,
            func.coalesce(func.sum(JournalEntryLine.debit), 0).label("debit_total"),
            func.coalesce(func.sum(JournalEntryLine.credit), 0).label("credit_total"),
        )
        .join(JournalEntryLine, and_(JournalEntryLine.account_id == ChartOfAccount.id, JournalEntryLine.business_id == ctx.business_id))
        .join(JournalEntry, and_(JournalEntry.id == JournalEntryLine.journal_entry_id, JournalEntry.business_id == ctx.business_id))
        .join(Voucher, and_(Voucher.id == JournalEntry.voucher_id, Voucher.business_id == ctx.business_id))
        .where(
            ChartOfAccount.business_id == ctx.business_id,
            JournalEntry.entry_date >= date(year, 1, 1),
            JournalEntry.entry_date <= date(year, 12, 31),
            Voucher.status.in_(["POSTED", "REVERSED"]),
            ChartOfAccount.account_type.in_(["REVENUE", "EXPENSE", "PRODUCTION_COST", "COST_OF_SALES"]),
        )
        .group_by(ChartOfAccount.account_type)
    ).all()
    annual_result = Decimal("0.00")
    for row in result_rows:
        debit, credit = Decimal(row.debit_total), Decimal(row.credit_total)
        annual_result += credit - debit
    blockers = []
    if missing_months:
        blockers.append("Faltan períodos mensuales: " + ", ".join(str(month) for month in missing_months) + ".")
    if non_closed_months:
        blockers.append("Hay períodos que no están cerrados: " + ", ".join(str(month) for month in sorted(non_closed_months)) + ".")
    if draft_count:
        blockers.append(f"Existen {draft_count} comprobantes en borrador.")
    if missing_accounts:
        blockers.append("Faltan cuentas patrimoniales activas e imputables: " + ", ".join(missing_accounts) + ".")
    if invalid_accounts:
        blockers.append("Las cuentas 3201/3301 deben ser patrimoniales de naturaleza crédito: " + ", ".join(invalid_accounts) + ".")
    if current_result_balance != 0:
        blockers.append("La cuenta 3301 tiene saldo previo que debe regularizarse antes del cierre.")
    if existing_close:
        blockers.append("Ya existe un comprobante de cierre anual para este ejercicio.")
    if datetime.now(ZoneInfo("America/Bogota")).date() <= date(year, 12, 31):
        blockers.append("El ejercicio todavía no ha terminado.")
    return {
        "year": year,
        "ready": not blockers,
        "periods_found": len(periods),
        "missing_months": missing_months,
        "non_closed_months": sorted(non_closed_months),
        "draft_vouchers": draft_count,
        "annual_result_before_close": str(annual_result.quantize(Decimal("0.01"))),
        "required_equity_accounts": {
            code: {"name": row.name, "active": row.is_active, "postable": row.is_postable, "account_type": row.account_type, "normal_balance": row.normal_balance}
            for code, row in account_map.items()
        },
        "existing_closing_voucher": bool(existing_close),
        "blockers": blockers,
        "note": "Esta validación es de solo lectura. No genera comprobantes ni cierra períodos.",
    }



def build_annual_closing_lines(rows: list[dict], retained_earnings_id: UUID, current_result_id: UUID, year: int) -> tuple[list[dict], Decimal]:
    lines: list[dict] = []
    annual_result = Decimal("0.00")
    for row in rows:
        debit = Decimal(row["debit_total"])
        credit = Decimal(row["credit_total"])
        normal_balance = row["normal_balance"]
        balance = debit - credit if normal_balance == "D" else credit - debit
        annual_result += credit - debit
        if balance == 0:
            continue
        close_debit = balance < 0 if normal_balance == "D" else balance > 0
        lines.append({
            "account_id": row["account_id"],
            "debit": abs(balance) if close_debit else Decimal("0.00"),
            "credit": Decimal("0.00") if close_debit else abs(balance),
            "memo": f"Cierre anual {year}: cancelación de {row['code']} - {row['name']}",
        })
    if annual_result > 0:
        lines.extend([
            {"account_id": current_result_id, "debit": Decimal("0.00"), "credit": annual_result, "memo": f"Traslado del resultado {year} a resultado del ejercicio"},
            {"account_id": current_result_id, "debit": annual_result, "credit": Decimal("0.00"), "memo": f"Cancelación de resultado del ejercicio {year}"},
            {"account_id": retained_earnings_id, "debit": Decimal("0.00"), "credit": annual_result, "memo": f"Traslado del resultado {year} a resultados acumulados"},
        ])
    elif annual_result < 0:
        loss = abs(annual_result)
        lines.extend([
            {"account_id": current_result_id, "debit": loss, "credit": Decimal("0.00"), "memo": f"Reconocimiento de pérdida del ejercicio {year}"},
            {"account_id": current_result_id, "debit": Decimal("0.00"), "credit": loss, "memo": f"Cancelación de resultado del ejercicio {year}"},
            {"account_id": retained_earnings_id, "debit": loss, "credit": Decimal("0.00"), "memo": f"Traslado de pérdida del ejercicio {year} a resultados acumulados"},
        ])
    debit_total = sum((line["debit"] for line in lines), Decimal("0.00"))
    credit_total = sum((line["credit"] for line in lines), Decimal("0.00"))
    if debit_total != credit_total:
        raise ValueError("El asiento de cierre anual no está balanceado.")
    return lines, annual_result


@router.post("/annual-close/{year}", status_code=201, summary="Cerrar ejercicio y trasladar resultado a resultados acumulados")
def close_annual_period(
    year: int,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if ctx.role not in {"OWNER", "ADMIN"}:
        raise HTTPException(status_code=403, detail="Solo el propietario o administrador puede ejecutar el cierre anual.")
    if year < 2000 or year > 2200:
        raise HTTPException(status_code=422, detail="El año debe estar entre 2000 y 2200.")
    if datetime.now(ZoneInfo("America/Bogota")).date() <= date(year, 12, 31):
        raise HTTPException(status_code=409, detail="El ejercicio solo puede cerrarse después del 31 de diciembre.")
    try:
        periods = db.scalars(
            select(AccountingPeriod)
            .where(AccountingPeriod.business_id == ctx.business_id, AccountingPeriod.period_year == year)
            .order_by(AccountingPeriod.period_month)
            .with_for_update()
        ).all()
        by_month = {period.period_month: period for period in periods}
        missing = [month for month in range(1, 13) if month not in by_month]
        if missing:
            raise HTTPException(status_code=409, detail="Faltan períodos mensuales: " + ", ".join(map(str, missing)) + ".")
        invalid = [month for month in range(1, 12) if by_month[month].status != "CLOSED"]
        if invalid:
            raise HTTPException(status_code=409, detail="Los períodos de enero a noviembre deben estar cerrados: " + ", ".join(map(str, invalid)) + ".")
        december = by_month[12]
        if december.status not in {"OPEN", "REOPENED"}:
            raise HTTPException(status_code=409, detail="Diciembre debe permanecer abierto para registrar el comprobante de cierre.")
        drafts = db.scalar(
            select(func.count(Voucher.id))
            .join(JournalEntry, and_(JournalEntry.voucher_id == Voucher.id, JournalEntry.business_id == Voucher.business_id))
            .where(Voucher.business_id == ctx.business_id, JournalEntry.accounting_period_id.in_([p.id for p in periods]), Voucher.status == "DRAFT")
        ) or 0
        if drafts:
            raise HTTPException(status_code=409, detail=f"Hay {drafts} comprobantes en borrador dentro del ejercicio.")
        existing = db.scalar(
            select(Voucher.id).where(
                Voucher.business_id == ctx.business_id,
                Voucher.voucher_type == "CLOSING",
                Voucher.external_reference == f"CIERRE-ANUAL-{year}",
                Voucher.status != "VOID",
            )
        )
        if existing:
            raise HTTPException(status_code=409, detail="Ya existe un comprobante de cierre para este ejercicio.")
        accounts = db.execute(
            select(ChartOfAccount).where(
                ChartOfAccount.business_id == ctx.business_id,
                ChartOfAccount.code.in_(["3201", "3301"]),
                ChartOfAccount.is_active.is_(True),
                ChartOfAccount.is_postable.is_(True),
            ).with_for_update()
        ).scalars().all()
        account_map = {account.code: account for account in accounts}
        if "3201" not in account_map or "3301" not in account_map:
            raise HTTPException(status_code=409, detail="Se requieren las cuentas 3201 y 3301 activas e imputables.")
        if any(account_map[code].account_type != "EQUITY" or account_map[code].normal_balance != "C" for code in ["3201", "3301"]):
            raise HTTPException(status_code=409, detail="Las cuentas 3201 y 3301 deben ser cuentas patrimoniales de naturaleza crédito.")
        current_result_balance = db.execute(
            select(
                func.coalesce(func.sum(JournalEntryLine.debit), 0),
                func.coalesce(func.sum(JournalEntryLine.credit), 0),
            )
            .join(JournalEntry, and_(JournalEntry.id == JournalEntryLine.journal_entry_id, JournalEntry.business_id == ctx.business_id))
            .join(Voucher, and_(Voucher.id == JournalEntry.voucher_id, Voucher.business_id == ctx.business_id))
            .where(
                JournalEntry.business_id == ctx.business_id,
                JournalEntry.entry_date <= date(year, 12, 31),
                JournalEntryLine.account_id == account_map["3301"].id,
                Voucher.status.in_(["POSTED", "REVERSED"]),
            )
        ).one()
        if Decimal(current_result_balance[0]) != Decimal(current_result_balance[1]):
            raise HTTPException(status_code=409, detail="La cuenta 3301 tiene un saldo previo; debe regularizarse antes del cierre anual.")
        result_rows = db.execute(
            select(
                ChartOfAccount.id.label("account_id"),
                ChartOfAccount.code,
                ChartOfAccount.name,
                ChartOfAccount.account_type,
                ChartOfAccount.normal_balance,
                func.coalesce(func.sum(JournalEntryLine.debit), 0).label("debit_total"),
                func.coalesce(func.sum(JournalEntryLine.credit), 0).label("credit_total"),
            )
            .join(JournalEntryLine, and_(JournalEntryLine.account_id == ChartOfAccount.id, JournalEntryLine.business_id == ctx.business_id))
            .join(JournalEntry, and_(JournalEntry.id == JournalEntryLine.journal_entry_id, JournalEntry.business_id == ctx.business_id))
            .join(Voucher, and_(Voucher.id == JournalEntry.voucher_id, Voucher.business_id == ctx.business_id))
            .where(
                ChartOfAccount.business_id == ctx.business_id,
                JournalEntry.entry_date >= date(year, 1, 1),
                JournalEntry.entry_date <= date(year, 12, 31),
                Voucher.status.in_(["POSTED", "REVERSED"]),
                ChartOfAccount.account_type.in_(["REVENUE", "EXPENSE", "PRODUCTION_COST", "COST_OF_SALES"]),
            )
            .group_by(ChartOfAccount.id, ChartOfAccount.code, ChartOfAccount.name, ChartOfAccount.account_type, ChartOfAccount.normal_balance)
            .order_by(ChartOfAccount.code)
        ).mappings().all()
        if not result_rows:
            raise HTTPException(status_code=409, detail="No hay movimientos de ingresos o gastos para cerrar en este ejercicio.")
        closing_lines, annual_result = build_annual_closing_lines(
            [dict(row) for row in result_rows],
            account_map["3201"].id,
            account_map["3301"].id,
            year,
        )
        if len(closing_lines) < 2:
            raise HTTPException(status_code=409, detail="No hay saldos de resultados que requieran cierre.")
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('aquaconta_voucher_number'), hashtext(:business_id))"), {"business_id": str(ctx.business_id)})
        last_number = db.scalar(select(func.max(Voucher.voucher_number)).where(Voucher.business_id == ctx.business_id)) or 0
        voucher = Voucher(
            business_id=ctx.business_id,
            voucher_number=last_number + 1,
            voucher_type="CLOSING",
            description=f"Cierre contable anual {year} y traslado a resultados acumulados",
            external_reference=f"CIERRE-ANUAL-{year}",
            status="DRAFT",
        )
        db.add(voucher)
        db.flush()
        entry = JournalEntry(
            business_id=ctx.business_id,
            voucher_id=voucher.id,
            accounting_period_id=december.id,
            entry_date=date(year, 12, 31),
            description=voucher.description,
        )
        db.add(entry)
        db.flush()
        db.add_all([
            JournalEntryLine(
                business_id=ctx.business_id,
                journal_entry_id=entry.id,
                line_number=index,
                account_id=line["account_id"],
                memo=line["memo"],
                debit=line["debit"],
                credit=line["credit"],
            )
            for index, line in enumerate(closing_lines, start=1)
        ])
        db.flush()
        voucher.status = "POSTED"
        voucher.posted_at = datetime.now(timezone.utc)
        # Flush the posting while December is still OPEN; the database guard
        # rejects posting into a period already marked CLOSED.
        db.flush()
        december.status = "CLOSED"
        december.closed_at = datetime.now(timezone.utc)
        db.commit()
        return {
            "year": year,
            "voucher_id": str(voucher.id),
            "voucher_number": voucher.voucher_number,
            "status": voucher.status,
            "annual_result": str(annual_result.quantize(Decimal("0.01"))),
            "result_transferred_to_account": "3201",
            "period_december_status": december.status,
            "message": "Ejercicio cerrado y resultado trasladado a resultados acumulados.",
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="No fue posible ejecutar el cierre anual; no se confirmaron cambios.") from exc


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
            Voucher.status.in_(["POSTED", "REVERSED"]),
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
    if period.period_month == 12:
        annual_close_exists = db.scalar(
            select(func.count(Voucher.id)).where(
                Voucher.business_id == ctx.business_id,
                Voucher.voucher_type == "CLOSING",
                Voucher.external_reference == f"CIERRE-ANUAL-{period.period_year}",
                Voucher.status != "VOID",
            )
        ) or 0
        if annual_close_exists:
            raise HTTPException(
                status_code=409,
                detail="Diciembre pertenece a un ejercicio con cierre anual contabilizado. Requiere un procedimiento de corrección del cierre, no una reapertura ordinaria.",
            )

    period.status = "REOPENED"
    period.closed_at = None
    db.commit()
    return {
        "id": str(period.id),
        "status": period.status,
        "message": "Período reabierto correctamente.",
    }
