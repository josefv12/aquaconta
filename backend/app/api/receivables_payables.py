from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import ChartOfAccount, JournalEntry, JournalEntryLine, Voucher
from app.models.third_party import ThirdParty

router = APIRouter(prefix="/balances", tags=["Cartera y obligaciones"])


@router.get("/third-parties", summary="Consultar saldos de cartera y obligaciones por tercero")
def third_party_balances(
    kind: Literal["RECEIVABLE", "PAYABLE"] = Query(default="RECEIVABLE"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    account_code = "1201" if kind == "RECEIVABLE" else "2101"
    rows = db.execute(
        select(
            ThirdParty.id.label("third_party_id"),
            ThirdParty.display_name,
            ThirdParty.party_type,
            ThirdParty.document_type,
            ThirdParty.document_number,
            func.coalesce(func.sum(JournalEntryLine.debit), 0).label("debit_total"),
            func.coalesce(func.sum(JournalEntryLine.credit), 0).label("credit_total"),
            func.max(JournalEntry.entry_date).label("last_activity"),
        )
        .join(Voucher, (Voucher.third_party_id == ThirdParty.id) & (Voucher.business_id == ThirdParty.business_id))
        .join(JournalEntry, (JournalEntry.voucher_id == Voucher.id) & (JournalEntry.business_id == Voucher.business_id))
        .join(JournalEntryLine, (JournalEntryLine.journal_entry_id == JournalEntry.id) & (JournalEntryLine.business_id == JournalEntry.business_id))
        .join(ChartOfAccount, (ChartOfAccount.id == JournalEntryLine.account_id) & (ChartOfAccount.business_id == JournalEntryLine.business_id))
        .where(
            ThirdParty.business_id == ctx.business_id,
            ChartOfAccount.code == account_code,
            Voucher.status.in_(["POSTED", "REVERSED"]),
        )
        .group_by(
            ThirdParty.id,
            ThirdParty.display_name,
            ThirdParty.party_type,
            ThirdParty.document_type,
            ThirdParty.document_number,
        )
        .order_by(ThirdParty.display_name)
    ).all()

    items = []
    total = Decimal("0.00")
    for row in rows:
        debit = Decimal(row.debit_total or 0)
        credit = Decimal(row.credit_total or 0)
        balance = debit - credit if kind == "RECEIVABLE" else credit - debit
        if balance == 0:
            continue
        total += balance
        items.append({
            "third_party_id": str(row.third_party_id),
            "display_name": row.display_name,
            "party_type": row.party_type,
            "document_type": row.document_type,
            "document_number": row.document_number,
            "debit_total": str(debit),
            "credit_total": str(credit),
            "balance": str(balance),
            "balance_nature": "NORMAL" if balance > 0 else "ANTICIPATED_OR_CREDIT",
            "last_activity": row.last_activity.isoformat() if row.last_activity else None,
        })

    return {
        "kind": kind,
        "account_code": account_code,
        "currency": "COP",
        "items": items,
        "count": len(items),
        "total_balance": str(total),
        "method": "Saldo neto por tercero en comprobantes contabilizados; no representa vencimientos ni aplicación factura a factura.",
    }
