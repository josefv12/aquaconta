from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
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

router = APIRouter(prefix="/reports", tags=["Informes contables"])


def money(value: Decimal | None) -> str:
    return str(value or Decimal("0.00"))


@router.get("/trial-balance", summary="Balance de prueba por período")
def trial_balance(
    accounting_period_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    period = db.scalar(
        select(AccountingPeriod).where(
            AccountingPeriod.id == accounting_period_id,
            AccountingPeriod.business_id == ctx.business_id,
        )
    )
    if period is None:
        raise HTTPException(status_code=404, detail="El período contable no existe.")

    posted_entry_ids = (
        select(JournalEntry.id)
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
    ).subquery()

    rows = db.execute(
        select(
            ChartOfAccount.id,
            ChartOfAccount.code,
            ChartOfAccount.name,
            ChartOfAccount.account_type,
            ChartOfAccount.normal_balance,
            func.coalesce(func.sum(JournalEntryLine.debit), 0).label("debit_total"),
            func.coalesce(func.sum(JournalEntryLine.credit), 0).label("credit_total"),
        )
        .outerjoin(
            JournalEntryLine,
            and_(
                JournalEntryLine.account_id == ChartOfAccount.id,
                JournalEntryLine.business_id == ctx.business_id,
                JournalEntryLine.journal_entry_id.in_(select(posted_entry_ids.c.id)),
            ),
        )
        .where(
            ChartOfAccount.business_id == ctx.business_id,
            ChartOfAccount.is_active.is_(True),
            ChartOfAccount.is_postable.is_(True),
        )
        .group_by(
            ChartOfAccount.id,
            ChartOfAccount.code,
            ChartOfAccount.name,
            ChartOfAccount.account_type,
            ChartOfAccount.normal_balance,
        )
        .order_by(ChartOfAccount.code)
    ).all()

    accounts = []
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    for row in rows:
        debit = Decimal(row.debit_total)
        credit = Decimal(row.credit_total)
        balance = debit - credit if row.normal_balance == "D" else credit - debit
        total_debit += debit
        total_credit += credit
        accounts.append({
            "account_id": str(row.id),
            "code": row.code,
            "name": row.name,
            "account_type": row.account_type,
            "normal_balance": row.normal_balance,
            "debit": money(debit),
            "credit": money(credit),
            "balance": money(balance),
            "balance_side": "DEBIT" if balance > 0 and row.normal_balance == "D" else
                            "CREDIT" if balance > 0 else
                            "CREDIT" if balance < 0 and row.normal_balance == "D" else
                            "DEBIT" if balance < 0 else "ZERO",
        })

    return {
        "accounting_period_id": str(period.id),
        "year": period.period_year,
        "month": period.period_month,
        "accounts": accounts,
        "total_debit": money(total_debit),
        "total_credit": money(total_credit),
        "difference": money(total_debit - total_credit),
        "is_balanced": total_debit == total_credit,
    }


@router.get("/general-ledger", summary="Libro mayor de una cuenta")
def general_ledger(
    account_id: UUID | None = Query(None, description="UUID de la cuenta contable"),
    account_code: str | None = Query(None, description="Código de la cuenta, por ejemplo 1101"),
    start_date: date = Query(...),
    end_date: date = Query(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="La fecha final no puede ser anterior a la inicial.")
    if (account_id is None) == (account_code is None):
        raise HTTPException(
            status_code=422,
            detail="Indica exactamente uno de estos parámetros: account_id o account_code.",
        )

    account_filter = (
        ChartOfAccount.id == account_id
        if account_id is not None
        else ChartOfAccount.code == account_code.strip()
    )
    account = db.scalar(
        select(ChartOfAccount).where(
            account_filter,
            ChartOfAccount.business_id == ctx.business_id,
        )
    )
    if account is None:
        raise HTTPException(status_code=404, detail="La cuenta contable no existe en esta empresa.")

    base = (
        select(
            JournalEntry.id.label("entry_id"),
            JournalEntry.entry_date,
            JournalEntry.description.label("entry_description"),
            Voucher.voucher_number,
            Voucher.voucher_type,
            JournalEntryLine.line_number,
            JournalEntryLine.memo,
            JournalEntryLine.debit,
            JournalEntryLine.credit,
        )
        .join(
            JournalEntryLine,
            and_(
                JournalEntryLine.journal_entry_id == JournalEntry.id,
                JournalEntryLine.business_id == ctx.business_id,
            ),
        )
        .join(
            Voucher,
            and_(
                Voucher.id == JournalEntry.voucher_id,
                Voucher.business_id == ctx.business_id,
            ),
        )
        .where(
            JournalEntry.business_id == ctx.business_id,
            JournalEntryLine.account_id == account.id,
            Voucher.status == "POSTED",
        )
    )

    opening_rows = db.execute(
        base.where(JournalEntry.entry_date < start_date)
        .with_only_columns(
            func.coalesce(func.sum(JournalEntryLine.debit), 0),
            func.coalesce(func.sum(JournalEntryLine.credit), 0),
        )
    ).one()
    opening_debit = Decimal(opening_rows[0])
    opening_credit = Decimal(opening_rows[1])
    opening_balance = (
        opening_debit - opening_credit
        if account.normal_balance == "D"
        else opening_credit - opening_debit
    )

    rows = db.execute(
        base.where(JournalEntry.entry_date >= start_date, JournalEntry.entry_date <= end_date)
        .order_by(JournalEntry.entry_date, Voucher.voucher_number, JournalEntryLine.line_number)
    ).all()

    running = opening_balance
    movements = []
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    for row in rows:
        debit = Decimal(row.debit)
        credit = Decimal(row.credit)
        movement = debit - credit if account.normal_balance == "D" else credit - debit
        running += movement
        total_debit += debit
        total_credit += credit
        movements.append({
            "date": row.entry_date.isoformat(),
            "voucher_number": row.voucher_number,
            "voucher_type": row.voucher_type,
            "description": row.entry_description,
            "memo": row.memo,
            "debit": money(debit),
            "credit": money(credit),
            "running_balance": money(running),
        })

    return {
        "account": {
            "id": str(account.id),
            "code": account.code,
            "name": account.name,
            "normal_balance": account.normal_balance,
        },
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "opening_balance": money(opening_balance),
        "total_debit": money(total_debit),
        "total_credit": money(total_credit),
        "closing_balance": money(running),
        "movements": movements,
    }
