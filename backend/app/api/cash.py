from decimal import Decimal
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import ChartOfAccount, JournalEntry, JournalEntryLine, Voucher

router = APIRouter(prefix="/cash-accounts", tags=["Finanzas"])


@router.get("", summary="Consultar saldos y movimientos de caja y bancos")
def get_cash_accounts(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    accounts = list(db.scalars(
        select(ChartOfAccount)
        .where(
            ChartOfAccount.business_id == ctx.business_id,
            ChartOfAccount.code.in_(["1101", "1102"]),
            ChartOfAccount.account_type == "ASSET",
            ChartOfAccount.is_postable.is_(True),
            ChartOfAccount.is_active.is_(True),
        )
        .order_by(ChartOfAccount.code)
    ).all())

    account_ids = [account.id for account in accounts]
    if not account_ids:
        return {"currency": "COP", "accounts": [], "movements": [], "total_balance": "0.00"}

    rows = db.execute(
        select(JournalEntryLine, JournalEntry, Voucher, ChartOfAccount)
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .join(Voucher, Voucher.id == JournalEntry.voucher_id)
        .join(ChartOfAccount, ChartOfAccount.id == JournalEntryLine.account_id)
        .where(
            JournalEntryLine.business_id == ctx.business_id,
            JournalEntryLine.account_id.in_(account_ids),
            Voucher.business_id == ctx.business_id,
            Voucher.status.in_(["POSTED", "REVERSED"]),
        )
        .order_by(JournalEntry.entry_date.desc(), Voucher.voucher_number.desc(), JournalEntryLine.line_number)
        .limit(250)
    ).all()

    balances = {account.id: Decimal("0.00") for account in accounts}
    # Calculate lifetime balances from all posted entries, not only the recent 250 movements.
    totals = db.execute(
        select(
            JournalEntryLine.account_id,
            JournalEntryLine.debit,
            JournalEntryLine.credit,
        )
        .join(JournalEntry, JournalEntry.id == JournalEntryLine.journal_entry_id)
        .join(Voucher, Voucher.id == JournalEntry.voucher_id)
        .where(
            JournalEntryLine.business_id == ctx.business_id,
            JournalEntryLine.account_id.in_(account_ids),
            Voucher.business_id == ctx.business_id,
            Voucher.status.in_(["POSTED", "REVERSED"]),
        )
    ).all()
    for account_id, debit, credit in totals:
        balances[account_id] += (debit or Decimal("0.00")) - (credit or Decimal("0.00"))

    account_items = [
        {
            "id": str(account.id),
            "code": account.code,
            "name": account.name,
            "balance": str(balances[account.id]),
        }
        for account in accounts
    ]
    movements = [
        {
            "id": str(line.id),
            "date": entry.entry_date.isoformat(),
            "voucher_number": voucher.voucher_number,
            "voucher_type": voucher.voucher_type,
            "description": entry.description,
            "memo": line.memo,
            "account_code": account.code,
            "account_name": account.name,
            "debit": str(line.debit),
            "credit": str(line.credit),
            "amount": str((line.debit or Decimal("0.00")) - (line.credit or Decimal("0.00"))),
        }
        for line, entry, voucher, account in rows
    ]
    return {
        "currency": "COP",
        "accounts": account_items,
        "movements": movements,
        "total_balance": str(sum(balances.values(), Decimal("0.00"))),
    }
