from datetime import date, timedelta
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


def profit_loss_amount(account_type: str, debit: Decimal, credit: Decimal) -> Decimal:
    """Return P&L sign by economic class, including contra accounts."""
    return credit - debit if account_type == "REVENUE" else debit - credit


def balance_sheet_amount(account_type: str, debit: Decimal, credit: Decimal) -> Decimal:
    """Return presentation sign by balance-sheet class, including contra accounts."""
    return debit - credit if account_type == "ASSET" else credit - debit


def posted_lines_query(business_id: UUID):
    return (
        select(
            ChartOfAccount.id.label("account_id"),
            ChartOfAccount.code,
            ChartOfAccount.name,
            ChartOfAccount.account_type,
            ChartOfAccount.normal_balance,
            ChartOfAccount.liquidity_classification,
            ChartOfAccount.is_inventory,
            JournalEntry.entry_date,
            JournalEntryLine.debit,
            JournalEntryLine.credit,
        )
        .join(
            JournalEntryLine,
            and_(
                JournalEntryLine.account_id == ChartOfAccount.id,
                JournalEntryLine.business_id == business_id,
            ),
        )
        .join(
            JournalEntry,
            and_(
                JournalEntry.id == JournalEntryLine.journal_entry_id,
                JournalEntry.business_id == business_id,
            ),
        )
        .join(
            Voucher,
            and_(
                Voucher.id == JournalEntry.voucher_id,
                Voucher.business_id == business_id,
            ),
        )
        .where(
            ChartOfAccount.business_id == business_id,
            Voucher.status.in_(["POSTED", "REVERSED"]),
        )
    )


def income_statement_lines_query(business_id: UUID):
    """Exclude annual closing entries from period performance reports."""
    return posted_lines_query(business_id).where(Voucher.voucher_type != "CLOSING")


def cash_balance_query(business_id: UUID, as_of_date: date):
    """Cash and bank balance through a date, using posted 1101/1102 ledger lines."""
    return (
        select(func.coalesce(func.sum(JournalEntryLine.debit - JournalEntryLine.credit), 0))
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
        .join(
            ChartOfAccount,
            and_(
                ChartOfAccount.id == JournalEntryLine.account_id,
                ChartOfAccount.business_id == JournalEntryLine.business_id,
            ),
        )
        .where(
            JournalEntry.business_id == business_id,
            JournalEntry.entry_date <= as_of_date,
            Voucher.status.in_(["POSTED", "REVERSED"]),
            ChartOfAccount.code.in_({"1101", "1102"}),
        )
    )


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
            Voucher.status.in_(["POSTED", "REVERSED"]),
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
            # Incluir cuentas inactivas si tienen movimientos históricos contabilizados.
            # Las cuentas agrupadoras sin movimientos se excluyen del balance de prueba.
            (ChartOfAccount.is_postable.is_(True) | JournalEntryLine.id.is_not(None)),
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
            Voucher.status.in_(["POSTED", "REVERSED"]),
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


@router.get("/income-statement", summary="Estado de resultados por período")
def income_statement(
    start_date: date = Query(...),
    end_date: date = Query(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="La fecha final no puede ser anterior a la inicial.")

    rows = db.execute(
        income_statement_lines_query(ctx.business_id)
        .where(JournalEntry.entry_date >= start_date, JournalEntry.entry_date <= end_date)
        .order_by(ChartOfAccount.code, JournalEntry.entry_date)
    ).all()

    totals = {
        "REVENUE": Decimal("0.00"),
        "EXPENSE": Decimal("0.00"),
        "PRODUCTION_COST": Decimal("0.00"),
        "COST_OF_SALES": Decimal("0.00"),
    }
    accounts: dict[str, dict] = {}
    for row in rows:
        account_type = row.account_type
        if account_type not in totals:
            continue
        debit, credit = Decimal(row.debit), Decimal(row.credit)
        amount = profit_loss_amount(account_type, debit, credit)
        totals[account_type] += amount
        key = str(row.account_id)
        if key not in accounts:
            accounts[key] = {
                "account_id": key,
                "code": row.code,
                "name": row.name,
                "account_type": account_type,
                "amount": Decimal("0.00"),
            }
        accounts[key]["amount"] += amount

    revenue = totals["REVENUE"]
    operating_expenses = totals["EXPENSE"]
    production_costs = totals["PRODUCTION_COST"]
    cost_of_sales = totals["COST_OF_SALES"]
    total_costs = production_costs + cost_of_sales
    gross_result = revenue - total_costs
    net_result = gross_result - operating_expenses

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "currency": "COP",
        "revenue": money(revenue),
        "production_costs": money(production_costs),
        "cost_of_sales": money(cost_of_sales),
        "total_costs": money(total_costs),
        "gross_result": money(gross_result),
        "operating_expenses": money(operating_expenses),
        "net_result": money(net_result),
        "accounts": [
            {**item, "amount": money(item["amount"])}
            for item in sorted(accounts.values(), key=lambda value: value["code"])
        ],
    }


@router.get("/balance-sheet", summary="Balance general a una fecha")
def balance_sheet(
    as_of_date: date = Query(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    year_start = date(as_of_date.year, 1, 1)
    rows = db.execute(
        posted_lines_query(ctx.business_id)
        .where(JournalEntry.entry_date <= as_of_date)
        .order_by(ChartOfAccount.code)
    ).all()

    balances: dict[str, dict] = {}
    current_result = Decimal("0.00")
    for row in rows:
        debit, credit = Decimal(row.debit), Decimal(row.credit)
        signed = balance_sheet_amount(row.account_type, debit, credit)
        if row.account_type in {"REVENUE", "EXPENSE", "PRODUCTION_COST", "COST_OF_SALES"}:
            if row.entry_date >= year_start:
                # Net result is always revenue credits minus P&L debits.
                # Expense/cost debits must reduce, not increase, equity.
                current_result += credit - debit
            continue
        if row.code == "3301":
            continue
        key = str(row.account_id)
        if key not in balances:
            balances[key] = {
                "account_id": key,
                "code": row.code,
                "name": row.name,
                "account_type": row.account_type,
                "liquidity_classification": row.liquidity_classification,
                "is_inventory": row.is_inventory,
                "balance": Decimal("0.00"),
            }
        balances[key]["balance"] += signed

    assets = [item for item in balances.values() if item["account_type"] == "ASSET"]
    liabilities = [item for item in balances.values() if item["account_type"] == "LIABILITY"]
    equity = [item for item in balances.values() if item["account_type"] == "EQUITY"]
    total_assets = sum((item["balance"] for item in assets), Decimal("0.00"))
    total_liabilities = sum((item["balance"] for item in liabilities), Decimal("0.00"))
    total_equity_before_result = sum((item["balance"] for item in equity), Decimal("0.00"))
    total_equity = total_equity_before_result + current_result
    difference = total_assets - total_liabilities - total_equity

    def serialize(items: list[dict]) -> list[dict]:
        return [
            {**item, "balance": money(item["balance"])}
            for item in sorted(items, key=lambda value: value["code"])
        ]

    return {
        "as_of_date": as_of_date.isoformat(),
        "currency": "COP",
        "assets": serialize(assets),
        "total_assets": money(total_assets),
        "liabilities": serialize(liabilities),
        "total_liabilities": money(total_liabilities),
        "equity": serialize(equity),
        "current_year_result": money(current_result),
        "total_equity": money(total_equity),
        "total_liabilities_and_equity": money(total_liabilities + total_equity),
        "accounting_equation_difference": money(difference),
        "is_balanced": difference == Decimal("0.00"),
    }


@router.get("/cash-flow", summary="Estado de flujo de efectivo por período")
def cash_flow(
    start_date: date = Query(...),
    end_date: date = Query(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="La fecha final no puede ser anterior a la inicial.")

    rows = db.execute(
        select(
            JournalEntry.id.label("entry_id"),
            JournalEntry.entry_date,
            JournalEntry.description.label("entry_description"),
            Voucher.voucher_number,
            ChartOfAccount.code,
            ChartOfAccount.name,
            ChartOfAccount.account_type,
            ChartOfAccount.cash_flow_activity,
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
        .join(
            ChartOfAccount,
            and_(
                ChartOfAccount.id == JournalEntryLine.account_id,
                ChartOfAccount.business_id == ctx.business_id,
            ),
        )
        .where(
            JournalEntry.business_id == ctx.business_id,
            JournalEntry.entry_date >= start_date,
            JournalEntry.entry_date <= end_date,
            Voucher.status.in_(["POSTED", "REVERSED"]),
            ChartOfAccount.is_active.is_(True),
        )
        .order_by(JournalEntry.entry_date, Voucher.voucher_number, ChartOfAccount.code)
    ).all()

    entries: dict[str, list] = {}
    for row in rows:
        entries.setdefault(str(row.entry_id), []).append(row)

    sections = {
        "operating": Decimal("0.00"),
        "investing": Decimal("0.00"),
        "financing": Decimal("0.00"),
    }
    unclassified_cash_flow = Decimal("0.00")
    unclassified_entries = []
    details = []
    for entry_rows in entries.values():
        cash_net = sum(
            (Decimal(row.debit) - Decimal(row.credit))
            for row in entry_rows
            if row.code in {"1101", "1102"}
        )
        if cash_net == 0:
            continue

        counterpart_rows = [row for row in entry_rows if row.code not in {"1101", "1102"}]
        activities = {row.cash_flow_activity for row in counterpart_rows}
        # A voucher that mixes operating, investing or financing counterparts
        # cannot be allocated reliably from the double-entry lines alone.
        # Keep its cash movement visible but do not invent a proportional split.
        if not counterpart_rows or len(activities) != 1 or None in activities:
            unclassified_cash_flow += cash_net
            first = entry_rows[0]
            reason = "El comprobante no tiene contrapartida clasificable." if not counterpart_rows else "El comprobante mezcla actividades o contiene cuentas sin clasificación."
            unclassified_entries.append({
                "date": first.entry_date.isoformat(),
                "voucher_number": first.voucher_number,
                "description": first.entry_description,
                "cash_net": money(cash_net),
                "reason": reason,
            })
            details.append({
                "date": first.entry_date.isoformat(),
                "voucher_number": first.voucher_number,
                "description": first.entry_description,
                "cash_inflow": money(max(cash_net, Decimal("0.00"))),
                "cash_outflow": money(max(-cash_net, Decimal("0.00"))),
                "activity": None,
                "classification_status": "REQUIRES_REVIEW",
            })
            continue

        activity = next(iter(activities)).lower()
        sections[activity] += cash_net
        first = entry_rows[0]
        details.append({
            "date": first.entry_date.isoformat(),
            "voucher_number": first.voucher_number,
            "description": first.entry_description,
            "cash_inflow": money(max(cash_net, Decimal("0.00"))),
            "cash_outflow": money(max(-cash_net, Decimal("0.00"))),
            "activity": activity.upper(),
            "classification_status": "CLASSIFIED",
        })

    classified_net_change = sum(sections.values(), Decimal("0.00"))
    opening_cash_balance = Decimal(
        db.scalar(cash_balance_query(ctx.business_id, start_date - timedelta(days=1))) or 0
    )
    closing_cash_balance = Decimal(
        db.scalar(cash_balance_query(ctx.business_id, end_date)) or 0
    )
    # The actual net change comes from the posted cash/bank ledger. The
    # activity classification remains an approximation and its difference
    # is shown explicitly rather than hidden.
    net_change = closing_cash_balance - opening_cash_balance
    reconciliation_difference = net_change - classified_net_change - unclassified_cash_flow
    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "currency": "COP",
        "operating_cash_flow": money(sections["operating"]),
        "investing_cash_flow": money(sections["investing"]),
        "financing_cash_flow": money(sections["financing"]),
        "net_change_in_cash": money(net_change),
        "classified_net_change": money(classified_net_change),
        "unclassified_cash_flow": money(unclassified_cash_flow),
        "is_fully_classified": unclassified_cash_flow == 0,
        "classification_status": "COMPLETE" if unclassified_cash_flow == 0 else "REQUIRES_REVIEW",
        "unclassified_entries": unclassified_entries,
        "opening_cash_balance": money(opening_cash_balance),
        "closing_cash_balance": money(closing_cash_balance),
        "reconciliation_difference": money(reconciliation_difference),
        "is_reconciled": reconciliation_difference == 0,
        "method": "ACCOUNT_LEVEL_ACTIVITY_CLASSIFICATION_NO_AUTOMATIC_SPLIT_FOR_MIXED_ENTRIES",
        "movements": details,
        "note": "Las cuentas se clasifican explícitamente por actividad. Los comprobantes con contrapartidas de actividades distintas o cuentas sin clasificación se muestran como no clasificados; no se reparten proporcionalmente ni se ocultan. La variación neta se concilia contra caja y bancos (1101/1102).",
    }



@router.get("/financial-indicators", summary="Indicadores financieros de liquidez, endeudamiento y rentabilidad")
def financial_indicators(
    as_of_date: date = Query(..., description="Fecha de corte para indicadores de balance"),
    start_date: date = Query(..., description="Inicio del período de resultados"),
    end_date: date = Query(..., description="Fin del período de resultados"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="La fecha final no puede ser anterior a la inicial.")
    if end_date > as_of_date:
        raise HTTPException(status_code=422, detail="La fecha final del resultado no puede ser posterior a la fecha de corte.")

    # Saldos acumulados hasta la fecha de corte, únicamente de comprobantes contabilizados.
    balance_rows = db.execute(
        posted_lines_query(ctx.business_id)
        .where(JournalEntry.entry_date <= as_of_date)
        .order_by(ChartOfAccount.code)
    ).all()

    balances: dict[str, dict] = {}
    for row in balance_rows:
        debit, credit = Decimal(row.debit), Decimal(row.credit)
        balance = balance_sheet_amount(row.account_type, debit, credit)
        key = str(row.account_id)
        if key not in balances:
            balances[key] = {
                "code": row.code,
                "name": row.name,
                "account_type": row.account_type,
                "liquidity_classification": row.liquidity_classification,
                "is_inventory": row.is_inventory,
                "balance": Decimal("0.00"),
            }
        balances[key]["balance"] += balance

    assets = sum((v["balance"] for v in balances.values() if v["account_type"] == "ASSET"), Decimal("0.00"))
    liabilities = sum((v["balance"] for v in balances.values() if v["account_type"] == "LIABILITY"), Decimal("0.00"))
    equity_before_result = sum((v["balance"] for v in balances.values() if v["account_type"] == "EQUITY"), Decimal("0.00"))

    # El patrimonio total incorpora el resultado acumulado del año hasta la fecha de corte,
    # igual que el Balance General, sin depender del rango elegido para los márgenes.
    year_start = date(as_of_date.year, 1, 1)
    ytd_rows = db.execute(
        posted_lines_query(ctx.business_id)
        .where(JournalEntry.entry_date >= year_start, JournalEntry.entry_date <= as_of_date)
    ).all()
    ytd_result = Decimal("0.00")
    for row in ytd_rows:
        if row.account_type in {"REVENUE", "EXPENSE", "PRODUCTION_COST", "COST_OF_SALES"}:
            debit, credit = Decimal(row.debit), Decimal(row.credit)
            # Revenue credits increase equity; expense and cost debits reduce it.
            ytd_result += credit - debit
    equity = equity_before_result + ytd_result

    # La clasificación de liquidez se define en cada cuenta, no se infiere del código.
    current_assets = sum(
        (v["balance"] for v in balances.values()
         if v["account_type"] == "ASSET" and v["liquidity_classification"] == "CURRENT"),
        Decimal("0.00"),
    )
    inventories = sum(
        (v["balance"] for v in balances.values()
         if v["account_type"] == "ASSET" and v["is_inventory"]),
        Decimal("0.00"),
    )
    current_liabilities = sum(
        (v["balance"] for v in balances.values()
         if v["account_type"] == "LIABILITY" and v["liquidity_classification"] == "CURRENT"),
        Decimal("0.00"),
    )

    # Resultado del período: mismas reglas y categorías del Estado de Resultados.
    result_rows = db.execute(
        income_statement_lines_query(ctx.business_id)
        .where(JournalEntry.entry_date >= start_date, JournalEntry.entry_date <= end_date)
    ).all()
    result_totals = {
        "REVENUE": Decimal("0.00"),
        "EXPENSE": Decimal("0.00"),
        "PRODUCTION_COST": Decimal("0.00"),
        "COST_OF_SALES": Decimal("0.00"),
    }
    for row in result_rows:
        if row.account_type in result_totals:
            debit, credit = Decimal(row.debit), Decimal(row.credit)
            amount = profit_loss_amount(row.account_type, debit, credit)
            result_totals[row.account_type] += amount

    revenue = result_totals["REVENUE"]
    production_costs = result_totals["PRODUCTION_COST"]
    cost_of_sales = result_totals["COST_OF_SALES"]
    operating_expenses = result_totals["EXPENSE"]
    gross_result = revenue - production_costs - cost_of_sales
    operating_result = gross_result - operating_expenses
    net_result = operating_result

    def ratio(numerator: Decimal, denominator: Decimal) -> str | None:
        if denominator <= 0:
            return None
        return str((numerator / denominator).quantize(Decimal("0.0001")))

    def percent(numerator: Decimal, denominator: Decimal) -> str | None:
        if denominator <= 0:
            return None
        return str(((numerator / denominator) * Decimal("100")).quantize(Decimal("0.01")))

    def metric(value: Decimal | None, unit: str, reason: str | None = None) -> dict:
        return {
            "value": None if value is None else str(value),
            "unit": unit,
            "status": "INSUFFICIENT_DATA" if value is None else "AVAILABLE",
            "reason": reason if value is None else None,
        }

    return {
        "as_of_date": as_of_date.isoformat(),
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "currency": "COP",
        "liquidity": {
            "current_assets": money(current_assets),
            "current_liabilities": money(current_liabilities),
            "working_capital": money(current_assets - current_liabilities),
            "current_ratio": metric(
                Decimal(ratio(current_assets, current_liabilities)) if ratio(current_assets, current_liabilities) is not None else None,
                "times",
                "No hay pasivos corrientes positivos para calcular la razón corriente.",
            ),
            "quick_assets": money(current_assets - inventories),
            "quick_ratio": metric(
                Decimal(ratio(current_assets - inventories, current_liabilities)) if ratio(current_assets - inventories, current_liabilities) is not None else None,
                "times",
                "No hay pasivos corrientes positivos para calcular la prueba ácida.",
            ),
            "classification_note": "Activos y pasivos corrientes según la clasificación configurada en cada cuenta; inventarios según la marca de inventario de la cuenta.",
        },
        "leverage": {
            "total_assets": money(assets),
            "total_liabilities": money(liabilities),
            "total_equity": money(equity),
            "debt_to_assets_percent": metric(
                Decimal(percent(liabilities, assets)) if percent(liabilities, assets) is not None else None,
                "percent",
                "No hay activos totales positivos para calcular el endeudamiento.",
            ),
            "equity_to_assets_percent": metric(
                Decimal(percent(equity, assets)) if percent(equity, assets) is not None else None,
                "percent",
                "No hay activos totales positivos para calcular la participación patrimonial.",
            ),
        },
        "profitability": {
            "revenue": money(revenue),
            "gross_result": money(gross_result),
            "operating_result": money(operating_result),
            "net_result": money(net_result),
            "gross_margin_percent": metric(
                Decimal(percent(gross_result, revenue)) if percent(gross_result, revenue) is not None else None,
                "percent",
                "No hay ingresos positivos en el período.",
            ),
            "operating_margin_percent": metric(
                Decimal(percent(operating_result, revenue)) if percent(operating_result, revenue) is not None else None,
                "percent",
                "No hay ingresos positivos en el período.",
            ),
            "net_margin_percent": metric(
                Decimal(percent(net_result, revenue)) if percent(net_result, revenue) is not None else None,
                "percent",
                "No hay ingresos positivos en el período.",
            ),
        },
        "limitations": [
            "La clasificación de liquidez depende de los atributos configurados en cada cuenta; verifica esos atributos al crear o modificar el plan de cuentas.",
            "Rotación de cartera, rotación de proveedores y ciclo de conversión de efectivo requieren saldos promedio y datos auxiliares; no se estiman con la información actual.",
            "Los indicadores son contables y no sustituyen análisis de caja proyectada ni evaluación financiera especializada.",
        ],
    }
