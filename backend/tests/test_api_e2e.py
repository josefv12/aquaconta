from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import settings
from app.db.session import engine
from app.main import app


def _today():
    return datetime.now(ZoneInfo("America/Bogota")).date()


def _posted_voucher(client, headers, period_id, entry_date, accounts, lines, description,
                    voucher_type="GENERAL", third_party_id=None):
    payload = {
        "voucher_type": voucher_type,
        "accounting_period_id": period_id,
        "entry_date": entry_date.isoformat(),
        "description": description,
        "third_party_id": third_party_id,
        "lines": [
            {
                "account_id": accounts[code]["id"],
                "debit": str(debit),
                "credit": str(credit),
                "memo": memo,
            }
            for code, debit, credit, memo in lines
        ],
    }
    created = client.post("/api/v1/vouchers", json=payload, headers=headers)
    assert created.status_code == 201, created.text
    voucher_id = created.json()["id"]
    posted = client.post(f"/api/v1/vouchers/{voucher_id}/post", headers=headers)
    assert posted.status_code == 200, posted.text
    return voucher_id


def test_authenticated_accounting_workflows_end_to_end():
    assert settings.bootstrap_secret and len(settings.bootstrap_secret) >= 32
    assert settings.jwt_secret_key and len(settings.jwt_secret_key) >= 32
    today = _today()
    with TestClient(app) as client:
        boot = client.post("/api/v1/auth/bootstrap", json={
            "bootstrap_secret": settings.bootstrap_secret,
            "business_name": "AquaConta E2E",
            "full_name": "Usuario de pruebas",
            "email": "owner-e2e@example.test",
            "password": "Clave-E2E-segura-2026",
        })
        assert boot.status_code == 201, boot.text
        token = boot.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        login = client.post("/api/v1/auth/login", json={
            "email": "owner-e2e@example.test",
            "password": "Clave-E2E-segura-2026",
        })
        assert login.status_code == 200, login.text
        assert client.get("/api/v1/accounts", headers=headers).status_code == 200

        accounts_response = client.get("/api/v1/accounts", headers=headers)
        accounts = {row["code"]: row for row in accounts_response.json()}
        periods = client.get("/api/v1/periods", headers=headers).json()
        period_id = next(p["id"] for p in periods if p["year"] == today.year and p["month"] == today.month)

        # Voucher posting, trial balance, and a full reversal.
        original = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1101", "1000.00", "0", "Aporte"), ("3101", "0", "1000.00", "Capital")],
            "Aporte inicial de prueba", "RECEIPT",
        )
        trial = client.get(f"/api/v1/reports/trial-balance?accounting_period_id={period_id}", headers=headers)
        assert trial.status_code == 200, trial.text
        assert trial.json()["is_balanced"] is True
        reversal = client.post(
            f"/api/v1/vouchers/{original}/reverse",
            json={"entry_date": today.isoformat(), "reason": "Prueba de reversión E2E"},
            headers=headers,
        )
        assert reversal.status_code == 201, reversal.text
        assert reversal.json()["reversal_status"] == "POSTED"
        # A reversed original remains in the immutable ledger with its counter-entry.
        trial_after_reversal = client.get(
            f"/api/v1/reports/trial-balance?accounting_period_id={period_id}", headers=headers
        )
        assert trial_after_reversal.status_code == 200, trial_after_reversal.text
        cash_line = next(x for x in trial_after_reversal.json()["accounts"] if x["code"] == "1101")
        assert cash_line["debit"] == "1000.00"
        assert cash_line["credit"] == "1000.00"
        assert cash_line["balance"] == "0.00"
        cash_after_reversal = client.get("/api/v1/cash-accounts", headers=headers)
        assert cash_after_reversal.status_code == 200, cash_after_reversal.text
        assert next(x for x in cash_after_reversal.json()["accounts"] if x["code"] == "1101")["balance"] == "0.00"

        # Third parties, accounts receivable, receipt application, and balances.
        customer = client.post("/api/v1/third-parties", json={
            "party_type": "CUSTOMER", "display_name": "Cliente E2E",
            "document_type": "NIT", "document_number": "900000000-1",
        }, headers=headers)
        assert customer.status_code == 201, customer.text
        customer_id = customer.json()["id"]
        invoice = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1201", "500.00", "0", "Cuenta por cobrar"), ("4101", "0", "500.00", "Venta")],
            "Venta a crédito E2E", "GENERAL", customer_id,
        )
        document = client.post("/api/v1/financial-documents", json={
            "kind": "RECEIVABLE", "third_party_id": customer_id,
            "source_voucher_id": invoice, "document_number": "FAC-E2E-001",
            "issue_date": today.isoformat(), "due_date": (today + timedelta(days=30)).isoformat(),
            "original_amount": "500.00",
        }, headers=headers)
        assert document.status_code == 201, document.text
        document_id = document.json()["id"]
        receipt = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1101", "500.00", "0", "Recaudo"), ("1201", "0", "500.00", "Abono cartera")],
            "Recaudo cliente E2E", "RECEIPT", customer_id,
        )
        application = client.post(
            f"/api/v1/financial-documents/{document_id}/applications",
            json={"payment_voucher_id": receipt, "amount": "500.00", "memo": "Pago total E2E"},
            headers=headers,
        )
        assert application.status_code == 201, application.text
        documents = client.get("/api/v1/financial-documents?kind=RECEIVABLE", headers=headers)
        assert documents.status_code == 200
        assert documents.json()["items"][0]["outstanding_amount"] == "0.00"

        # Loan disbursement, amortization schedule, installment payment, and current portion.
        lender = client.post("/api/v1/third-parties", json={
            "party_type": "SUPPLIER", "display_name": "Prestamista E2E",
            "document_type": "NIT", "document_number": "800000000-2",
        }, headers=headers)
        assert lender.status_code == 201, lender.text
        lender_id = lender.json()["id"]
        disbursement = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1102", "1200.00", "0", "Desembolso"), ("2201", "0", "1200.00", "Obligación")],
            "Desembolso préstamo E2E", "RECEIPT", lender_id,
        )
        loan = client.post("/api/v1/financial-loans", json={
            "lender_third_party_id": lender_id,
            "disbursement_voucher_id": disbursement,
            "contract_reference": "E2E-LOAN-001",
            "disbursement_date": today.isoformat(),
            "first_due_date": (today + timedelta(days=30)).isoformat(),
            "principal_amount": "1200.00",
            "annual_interest_rate": "12.0000",
            "term_months": 12,
        }, headers=headers)
        assert loan.status_code == 201, loan.text
        loan_id = loan.json()["id"]
        loan_detail = client.get(f"/api/v1/financial-loans/{loan_id}", headers=headers)
        assert loan_detail.status_code == 200, loan_detail.text
        first = loan_detail.json()["installments"][0]
        principal = first["principal_due"]
        interest = first["interest_due"]
        total_payment = str((Decimal(principal) + Decimal(interest)).quantize(Decimal("0.01")))
        payment_voucher = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("2201", principal, "0", "Abono capital"),
             ("5301", interest, "0", "Interés"),
             ("1102", "0", total_payment, "Pago banco")],
            "Pago primera cuota E2E", "PAYMENT", lender_id,
        )
        loan_payment = client.post(f"/api/v1/financial-loans/{loan_id}/payments", json={
            "installment_id": first["id"], "payment_voucher_id": payment_voucher,
            "principal_amount": principal, "interest_amount": interest,
            "memo": "Primera cuota E2E",
        }, headers=headers)
        assert loan_payment.status_code == 201, loan_payment.text
        portion = client.get(f"/api/v1/financial-loans/current-portion?as_of_date={today.isoformat()}", headers=headers)
        assert portion.status_code == 200, portion.text
        assert portion.json()["ledger_reclassification_posted"] is False

        # Budget creation, activation, and execution report.
        budget = client.post("/api/v1/budgets", json={
            "name": "Presupuesto E2E",
            "period_start": today.isoformat(),
            "period_end": (today + timedelta(days=365)).isoformat(),
            "notes": "Datos sintéticos de integración",
        }, headers=headers)
        assert budget.status_code == 201, budget.text
        budget_id = budget.json()["id"]
        line = client.post(f"/api/v1/budgets/{budget_id}/lines", json={
            "account_id": accounts["5301"]["id"],
            "planned_amount": "1000.00",
            "notes": "Intereses presupuestados",
        }, headers=headers)
        assert line.status_code == 201, line.text
        active = client.patch(f"/api/v1/budgets/{budget_id}/status", json={"status": "ACTIVE"}, headers=headers)
        assert active.status_code == 200, active.text
        budget_detail = client.get(f"/api/v1/budgets/{budget_id}", headers=headers)
        assert budget_detail.status_code == 200, budget_detail.text
        assert len(budget_detail.json()["lines"]) == 1

        # Bank statement matching and reconciliation against the posted ledger.
        bank_account_id = accounts["1102"]["id"]
        reconciliation = client.post("/api/v1/cash-reconciliations", json={
            "account_id": bank_account_id,
            "period_start": today.isoformat(), "period_end": today.isoformat(),
            "opening_balance": "0.00",
            "closing_balance": str((Decimal("1200.00") - Decimal(total_payment)).quantize(Decimal("0.01"))),
            "notes": "Conciliación sintética E2E",
        }, headers=headers)
        assert reconciliation.status_code == 201, reconciliation.text
        reconciliation_id = reconciliation.json()["id"]
        detail = client.get(f"/api/v1/cash-reconciliations/{reconciliation_id}", headers=headers)
        assert detail.status_code == 200, detail.text
        statement_specs = [
            ("Desembolso", "E2E-DISB", "1200.00"),
            ("Pago cuota", "E2E-PAY", f"-{total_payment}"),
        ]
        for description, reference, amount in statement_specs:
            statement = client.post(f"/api/v1/cash-reconciliations/{reconciliation_id}/lines", json={
                "transaction_date": today.isoformat(), "description": description,
                "reference": reference, "amount": amount,
            }, headers=headers)
            assert statement.status_code == 201, statement.text
            signed = float(amount)
            book_line = next(
                row for row in detail.json()["book_movements"]
                if abs(float(row["amount"]) - signed) < 0.01
            )
            matched = client.post(
                f"/api/v1/cash-reconciliations/{reconciliation_id}/lines/{statement.json()['id']}/match",
                json={"journal_entry_line_id": book_line["journal_entry_line_id"]},
                headers=headers,
            )
            assert matched.status_code == 200, matched.text
            detail = client.get(f"/api/v1/cash-reconciliations/{reconciliation_id}", headers=headers)
        completed = client.post(f"/api/v1/cash-reconciliations/{reconciliation_id}/complete", headers=headers)
        assert completed.status_code == 200, completed.text
        assert completed.json()["status"] == "RECONCILED"

        cash_flow = client.get(
            f"/api/v1/reports/cash-flow?start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert cash_flow.status_code == 200, cash_flow.text
        assert cash_flow.json()["is_reconciled"] is True

        readiness = client.get(f"/api/v1/periods/annual-close-readiness/{today.year}", headers=headers)
        assert readiness.status_code == 200, readiness.text
        assert readiness.json()["ready"] is False
        assert readiness.json()["blockers"]  # Year is not closed; no synthetic annual close is posted.

    # The CI database is disposable; leave it clean for any subsequent tests.
    with engine.begin() as connection:
        connection.execute(text("""
            TRUNCATE TABLE accounting_periods, accounting_vouchers, app_users,
              bank_reconciliations, bank_statement_lines, biofloc_cycle_cost_snapshots,
              biofloc_expense_allocations, biofloc_source_records, business_memberships,
              businesses, chart_of_accounts, financial_budget_lines, financial_budgets,
              financial_documents, financial_loan_installments, financial_loans,
              integration_sync_runs, journal_entries, journal_entry_lines,
              loan_payment_applications, payment_applications, production_cycles_mirror,
              third_parties, voucher_documents, auth_login_rate_limits
            RESTART IDENTITY CASCADE
        """))
