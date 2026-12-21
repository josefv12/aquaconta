from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import settings
from app.db.session import engine
from app.main import app
from app.api import integrations_biofloc


def _scalar(sql):
    with engine.connect() as connection:
        return connection.execute(text(sql)).scalar_one()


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


def test_authenticated_accounting_workflows_end_to_end(monkeypatch):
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
        revenue_classification = client.patch(
            f"/api/v1/accounts/{accounts['4101']['id']}/classification",
            json={"cash_flow_activity": "OPERATING"},
            headers=headers,
        )
        assert revenue_classification.status_code == 200, revenue_classification.text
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
        customer_update = client.patch(
            f"/api/v1/third-parties/{customer_id}",
            json={"display_name": "Cliente E2E Actualizado", "email": "cliente@example.test"},
            headers=headers,
        )
        assert customer_update.status_code == 200, customer_update.text
        assert customer_update.json()["display_name"] == "Cliente E2E Actualizado"
        customer_deactivate = client.patch(f"/api/v1/third-parties/{customer_id}/deactivate", headers=headers)
        assert customer_deactivate.status_code == 200, customer_deactivate.text
        customer_reactivate = client.patch(
            f"/api/v1/third-parties/{customer_id}",
            json={"is_active": True},
            headers=headers,
        )
        assert customer_reactivate.status_code == 200, customer_reactivate.text
        assert customer_reactivate.json()["is_active"] is True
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
        linked_invoice_reversal = client.post(
            f"/api/v1/vouchers/{invoice}/reverse",
            json={"entry_date": today.isoformat(), "reason": "No revertir factura vinculada"},
            headers=headers,
        )
        assert linked_invoice_reversal.status_code == 409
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
        linked_receipt_reversal = client.post(
            f"/api/v1/vouchers/{receipt}/reverse",
            json={"entry_date": today.isoformat(), "reason": "No revertir recaudo aplicado"},
            headers=headers,
        )
        assert linked_receipt_reversal.status_code == 409
        documents = client.get("/api/v1/financial-documents?kind=RECEIVABLE", headers=headers)
        assert documents.status_code == 200
        assert documents.json()["items"][0]["outstanding_amount"] == "0.00"

        # Split one receipt across two invoices and enforce both document and
        # payment-voucher ceilings, including duplicate/over-application attempts.
        split_invoice_a = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1201", "300.00", "0", "Factura A"), ("4101", "0", "300.00", "Venta A")],
            "Factura dividida A E2E", "GENERAL", customer_id,
        )
        split_doc_a = client.post("/api/v1/financial-documents", json={
            "kind": "RECEIVABLE", "third_party_id": customer_id,
            "source_voucher_id": split_invoice_a, "document_number": "FAC-E2E-002",
            "issue_date": today.isoformat(), "due_date": (today + timedelta(days=30)).isoformat(),
            "original_amount": "300.00",
        }, headers=headers)
        assert split_doc_a.status_code == 201, split_doc_a.text
        split_invoice_b = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1201", "200.00", "0", "Factura B"), ("4101", "0", "200.00", "Venta B")],
            "Factura dividida B E2E", "GENERAL", customer_id,
        )
        split_doc_b = client.post("/api/v1/financial-documents", json={
            "kind": "RECEIVABLE", "third_party_id": customer_id,
            "source_voucher_id": split_invoice_b, "document_number": "FAC-E2E-003",
            "issue_date": today.isoformat(), "due_date": (today + timedelta(days=30)).isoformat(),
            "original_amount": "200.00",
        }, headers=headers)
        assert split_doc_b.status_code == 201, split_doc_b.text
        split_receipt = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1101", "400.00", "0", "Recaudo parcial"), ("1201", "0", "400.00", "Abono dividido")],
            "Recaudo dividido E2E", "RECEIPT", customer_id,
        )
        split_apply_a = client.post(
            f"/api/v1/financial-documents/{split_doc_a.json()['id']}/applications",
            json={"payment_voucher_id": split_receipt, "amount": "250.00", "memo": "Abono A"},
            headers=headers,
        )
        assert split_apply_a.status_code == 201, split_apply_a.text
        split_apply_b = client.post(
            f"/api/v1/financial-documents/{split_doc_b.json()['id']}/applications",
            json={"payment_voucher_id": split_receipt, "amount": "150.00", "memo": "Abono B"},
            headers=headers,
        )
        assert split_apply_b.status_code == 201, split_apply_b.text
        duplicate_split_application = client.post(
            f"/api/v1/financial-documents/{split_doc_a.json()['id']}/applications",
            json={"payment_voucher_id": split_receipt, "amount": "1.00", "memo": "Duplicado excedente"},
            headers=headers,
        )
        assert duplicate_split_application.status_code == 409
        split_documents = client.get("/api/v1/financial-documents?kind=RECEIVABLE", headers=headers)
        assert split_documents.status_code == 200, split_documents.text
        split_balances = {x["document_number"]: x["outstanding_amount"] for x in split_documents.json()["items"]}
        assert split_balances["FAC-E2E-002"] == "50.00"
        assert split_balances["FAC-E2E-003"] == "50.00"

        # Loan disbursement, amortization schedule, installment payment, and current portion.
        lender = client.post("/api/v1/third-parties", json={
            "party_type": "SUPPLIER", "display_name": "Prestamista E2E",
            "document_type": "NIT", "document_number": "800000000-2",
        }, headers=headers)
        assert lender.status_code == 201, lender.text
        lender_id = lender.json()["id"]
        purchase = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("5301", "300.00", "0", "Compra a crédito"),
             ("2101", "0", "300.00", "Cuenta por pagar")],
            "Compra a crédito E2E", "GENERAL", lender_id,
        )
        payable = client.post("/api/v1/financial-documents", json={
            "kind": "PAYABLE", "third_party_id": lender_id,
            "source_voucher_id": purchase, "document_number": "CC-E2E-001",
            "issue_date": today.isoformat(), "due_date": (today + timedelta(days=15)).isoformat(),
            "original_amount": "300.00",
        }, headers=headers)
        assert payable.status_code == 201, payable.text
        payable_id = payable.json()["id"]
        payable_payment_voucher = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("2101", "100.00", "0", "Abono proveedor"),
             ("1101", "0", "100.00", "Salida parcial de caja")],
            "Abono parcial proveedor E2E", "PAYMENT", lender_id,
        )
        payable_application = client.post(
            f"/api/v1/financial-documents/{payable_id}/applications",
            json={"payment_voucher_id": payable_payment_voucher, "amount": "100.00",
                  "memo": "Primer abono proveedor E2E"},
            headers=headers,
        )
        assert payable_application.status_code == 201, payable_application.text
        payables_partial = client.get("/api/v1/financial-documents?kind=PAYABLE", headers=headers)
        assert payables_partial.status_code == 200, payables_partial.text
        assert payables_partial.json()["items"][0]["outstanding_amount"] == "200.00"
        payable_final_voucher = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("2101", "200.00", "0", "Saldo proveedor"),
             ("1101", "0", "200.00", "Salida final de caja")],
            "Pago final proveedor E2E", "PAYMENT", lender_id,
        )
        payable_final_application = client.post(
            f"/api/v1/financial-documents/{payable_id}/applications",
            json={"payment_voucher_id": payable_final_voucher, "amount": "200.00",
                  "memo": "Pago final proveedor E2E"},
            headers=headers,
        )
        assert payable_final_application.status_code == 201, payable_final_application.text
        payables = client.get("/api/v1/financial-documents?kind=PAYABLE", headers=headers)
        assert payables.status_code == 200, payables.text
        assert payables.json()["items"][0]["outstanding_amount"] == "0.00"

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
        principal_partial = str((Decimal(principal) / Decimal("2")).quantize(Decimal("0.01")))
        interest_partial = str((Decimal(interest) / Decimal("2")).quantize(Decimal("0.01")))
        principal_remaining = str((Decimal(principal) - Decimal(principal_partial)).quantize(Decimal("0.01")))
        interest_remaining = str((Decimal(interest) - Decimal(interest_partial)).quantize(Decimal("0.01")))
        first_payment_total = str((Decimal(principal_partial) + Decimal(interest_partial)).quantize(Decimal("0.01")))
        second_payment_total = str((Decimal(principal_remaining) + Decimal(interest_remaining)).quantize(Decimal("0.01")))
        partial_total = first_payment_total
        partial_voucher = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("2201", principal_partial, "0", "Abono parcial capital"),
             ("5301", interest_partial, "0", "Abono parcial interés"),
             ("1102", "0", partial_total, "Pago parcial banco")],
            "Pago parcial primera cuota E2E", "PAYMENT", lender_id,
        )
        partial_payment = client.post(f"/api/v1/financial-loans/{loan_id}/payments", json={
            "installment_id": first["id"], "payment_voucher_id": partial_voucher,
            "principal_amount": principal_partial, "interest_amount": interest_partial,
            "memo": "Primer abono parcial E2E",
        }, headers=headers)
        assert partial_payment.status_code == 201, partial_payment.text
        payment_voucher = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("2201", principal_remaining, "0", "Saldo capital"),
             ("5301", interest_remaining, "0", "Saldo interés"),
             ("1102", "0", str((Decimal(principal_remaining) + Decimal(interest_remaining)).quantize(Decimal("0.01"))), "Pago banco")],
            "Pago saldo primera cuota E2E", "PAYMENT", lender_id,
        )
        loan_payment = client.post(f"/api/v1/financial-loans/{loan_id}/payments", json={
            "installment_id": first["id"], "payment_voucher_id": payment_voucher,
            "principal_amount": principal_remaining, "interest_amount": interest_remaining,
            "memo": "Liquidación primera cuota E2E",
        }, headers=headers)
        assert loan_payment.status_code == 201, loan_payment.text
        overpayment_voucher = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("1102", "0.01", "0", "Movimiento de prueba sin afectar obligación"),
             ("1101", "0", "0.01", "Contrapartida de prueba en caja")],
            "Intento sobrepago cuota E2E", "PAYMENT", lender_id,
        )
        overpayment = client.post(f"/api/v1/financial-loans/{loan_id}/payments", json={
            "installment_id": first["id"], "payment_voucher_id": overpayment_voucher,
            "principal_amount": "0.01", "interest_amount": "0.00",
            "memo": "No debe superar capital de cuota",
        }, headers=headers)
        assert overpayment.status_code == 409
        portion = client.get(f"/api/v1/financial-loans/current-portion?as_of_date={today.isoformat()}", headers=headers)
        assert portion.status_code == 200, portion.text
        assert portion.json()["ledger_reclassification_posted"] is False
        assert Decimal(portion.json()["pending_reclassification"]) > 0

        reclassification = client.post(
            f"/api/v1/financial-loans/current-portion/reclassify?as_of_date={today.isoformat()}",
            headers=headers,
        )
        assert reclassification.status_code == 201, reclassification.text
        assert reclassification.json()["status"] == "DRAFT_CREATED"
        assert reclassification.json()["debit_account"] == "2201"
        assert reclassification.json()["credit_account"] == "2103"
        reclassification_post = client.post(
            f"/api/v1/vouchers/{reclassification.json()['voucher_id']}/post",
            headers=headers,
        )
        assert reclassification_post.status_code == 200, reclassification_post.text
        portion_after_reclass = client.get(
            f"/api/v1/financial-loans/current-portion?as_of_date={today.isoformat()}",
            headers=headers,
        )
        assert portion_after_reclass.status_code == 200, portion_after_reclass.text
        assert portion_after_reclass.json()["ledger_reclassification_posted"] is True
        repeated_reclassification = client.post(
            f"/api/v1/financial-loans/current-portion/reclassify?as_of_date={today.isoformat()}",
            headers=headers,
        )
        assert repeated_reclassification.status_code == 201, repeated_reclassification.text
        assert repeated_reclassification.json()["status"] == "NO_CHANGE"

        # A payment after reclassification can debit the current liability account 2103.
        second = loan_detail.json()["installments"][1]
        second_principal = second["principal_due"]
        second_interest = second["interest_due"]
        second_total = str((Decimal(second_principal) + Decimal(second_interest)).quantize(Decimal("0.01")))
        second_payment_voucher = _posted_voucher(
            client, headers, period_id, today, accounts,
            [("2103", second_principal, "0", "Abono capital corriente"),
             ("5301", second_interest, "0", "Interés"),
             ("1101", "0", second_total, "Pago caja")],
            "Pago segunda cuota E2E", "PAYMENT", lender_id,
        )
        second_payment = client.post(f"/api/v1/financial-loans/{loan_id}/payments", json={
            "installment_id": second["id"], "payment_voucher_id": second_payment_voucher,
            "principal_amount": second_principal, "interest_amount": second_interest,
            "memo": "Segunda cuota E2E",
        }, headers=headers)
        assert second_payment.status_code == 201, second_payment.text
        portion_after_payment = client.get(
            f"/api/v1/financial-loans/current-portion?as_of_date={today.isoformat()}",
            headers=headers,
        )
        assert portion_after_payment.status_code == 200, portion_after_payment.text
        assert portion_after_payment.json()["ledger_reclassification_posted"] is True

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

        # Reject overlapping active budgets for the same account, including a
        # cycle-specific line overlapping an already-active general budget.
        overlap_budget = client.post("/api/v1/budgets", json={
            "name": "Presupuesto superpuesto E2E",
            "period_start": today.isoformat(),
            "period_end": (today + timedelta(days=180)).isoformat(),
            "notes": "Debe bloquearse por solapamiento",
        }, headers=headers)
        assert overlap_budget.status_code == 201, overlap_budget.text
        overlap_budget_id = overlap_budget.json()["id"]
        overlap_line = client.post(f"/api/v1/budgets/{overlap_budget_id}/lines", json={
            "account_id": accounts["5301"]["id"],
            "production_cycle_id": None,
            "planned_amount": "500.00",
        }, headers=headers)
        assert overlap_line.status_code == 201, overlap_line.text
        overlap_activation = client.patch(
            f"/api/v1/budgets/{overlap_budget_id}/status",
            json={"status": "ACTIVE"}, headers=headers,
        )
        assert overlap_activation.status_code == 409

        # Bank statement matching and reconciliation against the posted ledger.
        bank_account_id = accounts["1102"]["id"]
        reconciliation = client.post("/api/v1/cash-reconciliations", json={
            "account_id": bank_account_id,
            "period_start": today.isoformat(), "period_end": today.isoformat(),
            "opening_balance": "0.00",
            # The separate test voucher is already POSTED. Its 0.01 bank
            # debit remains a real ledger movement even though the loan
            # application endpoint rejects associating it with the installment.
            "closing_balance": str((Decimal("1200.00") - Decimal(total_payment) + Decimal("0.01")).quantize(Decimal("0.01"))),
            "notes": "Conciliación sintética E2E",
        }, headers=headers)
        assert reconciliation.status_code == 201, reconciliation.text
        reconciliation_id = reconciliation.json()["id"]
        detail = client.get(f"/api/v1/cash-reconciliations/{reconciliation_id}", headers=headers)
        assert detail.status_code == 200, detail.text
        # A bank statement may aggregate multiple posted voucher lines into one
        # statement movement. Reconcile each individual ledger movement against
        # its own statement line so the immutable voucher trail is preserved.
        statement_specs = [
            ("Desembolso", "E2E-DISB", "1200.00"),
            ("Abono parcial cuota 1", "E2E-PAY-1", f"-{first_payment_total}"),
            ("Abono saldo cuota 1", "E2E-PAY-2", f"-{second_payment_total}"),
            ("Movimiento contabilizado no aplicado a cuota", "E2E-OVERPAYMENT", "0.01"),
        ]
        for description, reference, amount in statement_specs:
            statement = client.post(f"/api/v1/cash-reconciliations/{reconciliation_id}/lines", json={
                "transaction_date": today.isoformat(), "description": description,
                "reference": reference, "amount": amount,
            }, headers=headers)
            assert statement.status_code == 201, statement.text
            detail = client.get(f"/api/v1/cash-reconciliations/{reconciliation_id}", headers=headers)
            assert detail.status_code == 200, detail.text
            book_movements = detail.json()["book_movements"]
            candidates = [
                row for row in book_movements
                if Decimal(row["amount"]) == Decimal(amount) and not row["matched"]
            ]
            assert candidates, (
                f"No se encontró movimiento contable para {description} ({amount}). "
                f"Resumen={detail.json()['summary']}; "
                f"Movimientos={[(row['entry_date'], row['voucher_number'], row['description'], row['debit'], row['credit'], row['amount']) for row in book_movements]}"
            )
            book_line = candidates[0]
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

        # An unmatched bank-statement line must prevent reconciliation closure.
        unmatched_reconciliation = client.post("/api/v1/cash-reconciliations", json={
            "account_id": accounts["1101"]["id"],
            "period_start": today.isoformat(), "period_end": today.isoformat(),
            "opening_balance": "0.00", "closing_balance": "1.00",
            "notes": "Control de movimiento sin conciliar E2E",
        }, headers=headers)
        assert unmatched_reconciliation.status_code == 201, unmatched_reconciliation.text
        unmatched_id = unmatched_reconciliation.json()["id"]
        unmatched_line = client.post(
            f"/api/v1/cash-reconciliations/{unmatched_id}/lines",
            json={
                "transaction_date": today.isoformat(),
                "description": "Movimiento sin soporte en mayor",
                "reference": "E2E-UNMATCHED",
                "amount": "1.00",
            },
            headers=headers,
        )
        assert unmatched_line.status_code == 201, unmatched_line.text
        blocked_completion = client.post(
            f"/api/v1/cash-reconciliations/{unmatched_id}/complete",
            headers=headers,
        )
        assert blocked_completion.status_code == 409


        income_statement = client.get(
            f"/api/v1/reports/income-statement?start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert income_statement.status_code == 200, income_statement.text
        assert income_statement.json()["revenue"] == "1000.00"
        assert income_statement.json()["net_result"] is not None

        balance_sheet = client.get(
            f"/api/v1/reports/balance-sheet?as_of_date={today.isoformat()}",
            headers=headers,
        )
        assert balance_sheet.status_code == 200, balance_sheet.text
        assert balance_sheet.json()["is_balanced"] is True, balance_sheet.json()
        assert balance_sheet.json()["accounting_equation_difference"] == "0.00"
        assert balance_sheet.json()["current_year_result"] == income_statement.json()["net_result"]

        general_ledger = client.get(
            f"/api/v1/reports/general-ledger?account_code=1101&start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert general_ledger.status_code == 200, general_ledger.text
        assert general_ledger.json()["movements"]

        indicators = client.get(
            f"/api/v1/reports/financial-indicators?as_of_date={today.isoformat()}&start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert indicators.status_code == 200, indicators.text
        assert indicators.json()["liquidity"]["working_capital"] is not None
        assert indicators.json()["profitability"]["net_result"] == income_statement.json()["net_result"]

        cash_flow = client.get(
            f"/api/v1/reports/cash-flow?start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert cash_flow.status_code == 200, cash_flow.text
        assert cash_flow.json()["is_reconciled"] is True
        assert cash_flow.json()["is_fully_classified"] is False
        assert cash_flow.json()["unclassified_entries"]

        # Historical cash-flow reporting must retain posted lines when an account
        # is later deactivated; otherwise the report no longer reconciles to cash.
        with engine.begin() as connection:
            connection.execute(text("""
                UPDATE chart_of_accounts SET is_active=FALSE
                WHERE code='4101' AND business_id=(SELECT id FROM businesses LIMIT 1)
            """))
        cash_flow_with_inactive_account = client.get(
            f"/api/v1/reports/cash-flow?start_date={today.isoformat()}&end_date={today.isoformat()}",
            headers=headers,
        )
        assert cash_flow_with_inactive_account.status_code == 200, cash_flow_with_inactive_account.text
        assert cash_flow_with_inactive_account.json()["is_reconciled"] is True
        assert cash_flow_with_inactive_account.json()["reconciliation_difference"] == "0.00"
        # Restore the account for the later annual-close scenario in this same E2E test.
        with engine.begin() as connection:
            connection.execute(text("""
                UPDATE chart_of_accounts SET is_active=TRUE
                WHERE code='4101' AND business_id=(SELECT id FROM businesses LIMIT 1)
            """))

        readiness = client.get(f"/api/v1/periods/annual-close-readiness/{today.year}", headers=headers)
        assert readiness.status_code == 200, readiness.text
        assert readiness.json()["ready"] is False
        assert readiness.json()["blockers"]  # Year is not closed; no synthetic annual close is posted.

        # Biofloc sync: complete snapshots, tombstones, reappearance and idempotency.
        lot = {
            "id": 501, "codigo": "LT-E2E-501", "estanque_id": 12,
            "estado": {"nombre": "ACTIVO"}, "fecha_siembra": today.isoformat(),
            "fecha_cierre": None, "cantidad_sembrada": 1000,
        }
        product = {
            "producto_id": 91, "codigo": "AL-001", "nombre": "Alimento",
            "unidad": "kg", "unidad_comercial": "kg", "stock_minimo": "10",
        }
        expense = {
            "id": 701, "lote_id": 501, "estanque_id": 12,
            "fecha": today.isoformat(), "valor": "150.00",
            "descripcion": "Alimento de prueba",
        }
        tank_expense = {
            "id": 702, "lote_id": None, "estanque_id": 12,
            "fecha": today.isoformat(), "valor": "100.00",
            "descripcion": "Mantenimiento del estanque 12",
        }
        general_expense = {
            "id": 703, "lote_id": None, "estanque_id": None,
            "fecha": today.isoformat(), "valor": "200.00",
            "descripcion": "Gasto general de la granja",
        }
        other_tank_expense = {
            "id": 704, "lote_id": None, "estanque_id": 13,
            "fecha": today.isoformat(), "valor": "80.00",
            "descripcion": "Mantenimiento del estanque 13",
        }
        source_lists = {
            "/api/v1/biometrias/": [],
            "/api/v1/mortalidades/": [],
            "/api/v1/compras/": [],
            "/api/v1/aplicaciones-biofloc/": [],
            "/api/v1/alimentaciones/": [],
            "/api/v1/movimientos-inventario/": [{
                "id": 901, "lote_id": 501, "tipo_movimiento_id": 2,
                "fecha": today.isoformat(), "cantidad": "10.00", "unidad": "kg",
                "costo_total": "25.00", "producto_id": 91,
            }],
            "/api/v1/categorias-gasto/": [],
            "/api/v1/gastos/": [expense, tank_expense, general_expense, other_tank_expense],
            "/api/v1/cosechas/": [],
            "/api/v1/ventas/": [],
        }
        monkeypatch.setattr(integrations_biofloc, "_login", lambda: "synthetic-source-token")

        def fake_source_request(path, token=None, body=None):
            if path == "/api/v1/lotes/":
                return [lot]
            if path == "/api/v1/productos/stock":
                return [product]
            if path == "/api/v1/acondicionamientos-biofloc-estanque/lote/501":
                return []
            if path == "/api/v1/lotes/501/costos":
                return {
                    "costo_directo_lote": "150.00", "alevinos": "0.00",
                    "alimento": "150.00", "biofloc_insumos": "0.00",
                    "otros_costos_directos": "0.00", "costos_estanque_no_asignados": "0.00",
                    "kg_cosechados": "0.00", "kg_vendidos": "0.00",
                    "costo_por_kg": None, "costo_ventas_estimado": "0.00",
                }
            return source_lists.get(path, [])

        monkeypatch.setattr(integrations_biofloc, "_request_json", fake_source_request)
        voucher_count_before = _scalar("SELECT COUNT(*) FROM accounting_vouchers")
        first_sync = client.post("/api/v1/integrations/biofloc/sync", headers=headers)
        assert first_sync.status_code == 200, first_sync.text
        assert first_sync.json()["status"] == "SUCCEEDED"
        first_count = _scalar("SELECT COUNT(*) FROM biofloc_source_records")
        assert first_count == 7
        assert _scalar("SELECT COUNT(*) FROM biofloc_cycle_cost_snapshots") == 1

        # Tank-level expenses may only be distributed to cycles from that tank.
        synced_status = client.get("/api/v1/integrations/biofloc/status", headers=headers)
        assert synced_status.status_code == 200, synced_status.text
        target_cycle_id = synced_status.json()["cycles"][0]["id"]
        synced_expenses = client.get("/api/v1/integrations/biofloc/expenses", headers=headers)
        assert synced_expenses.status_code == 200, synced_expenses.text
        tank_record = next(x for x in synced_expenses.json()["items"] if x["source_id"] == "702")
        general_record = next(x for x in synced_expenses.json()["items"] if x["source_id"] == "703")
        wrong_tank_record = next(x for x in synced_expenses.json()["items"] if x["source_id"] == "704")
        tank_allocation = client.post(
            f"/api/v1/integrations/biofloc/expenses/{tank_record['record_id']}/allocations",
            json={"target_cycle_id": target_cycle_id, "amount": "40.00", "notes": "Mantenimiento del estanque 12"},
            headers=headers,
        )
        assert tank_allocation.status_code == 200, tank_allocation.text
        wrong_tank_allocation = client.post(
            f"/api/v1/integrations/biofloc/expenses/{wrong_tank_record['record_id']}/allocations",
            json={"target_cycle_id": target_cycle_id, "amount": "20.00"},
            headers=headers,
        )
        assert wrong_tank_allocation.status_code == 409
        general_allocation = client.post(
            f"/api/v1/integrations/biofloc/expenses/{general_record['record_id']}/allocations",
            json={"target_cycle_id": target_cycle_id, "amount": "100.00", "notes": "Parte del gasto general"},
            headers=headers,
        )
        assert general_allocation.status_code == 200, general_allocation.text
        direct_allocation = client.post(
            f"/api/v1/integrations/biofloc/expenses/{next(x for x in synced_expenses.json()['items'] if x['source_id'] == '701')['record_id']}/allocations",
            json={"target_cycle_id": target_cycle_id, "amount": "20.00"},
            headers=headers,
        )
        assert direct_allocation.status_code == 409
        oversized_update = client.put(
            f"/api/v1/integrations/biofloc/expenses/{tank_record['record_id']}/allocations/{tank_allocation.json()['allocation']['id']}",
            json={"amount": "110.00", "notes": "No debe superar el gasto"},
            headers=headers,
        )
        assert oversized_update.status_code == 422
        valid_update = client.put(
            f"/api/v1/integrations/biofloc/expenses/{tank_record['record_id']}/allocations/{tank_allocation.json()['allocation']['id']}",
            json={"amount": "60.00", "notes": "Distribución actualizada"},
            headers=headers,
        )
        assert valid_update.status_code == 200, valid_update.text
        deleted_allocation = client.delete(
            f"/api/v1/integrations/biofloc/expenses/{tank_record['record_id']}/allocations/{tank_allocation.json()['allocation']['id']}",
            headers=headers,
        )
        assert deleted_allocation.status_code == 200, deleted_allocation.text

        # A complete second snapshot that omits a previously known source row
        # marks it missing without deleting its historical mirror.
        source_lists["/api/v1/gastos/"] = []
        second_sync = client.post("/api/v1/integrations/biofloc/sync", headers=headers)
        assert second_sync.status_code == 200, second_sync.text
        missing = _scalar("""
            SELECT source_missing_since FROM biofloc_source_records
            WHERE source_entity='gastos' AND source_id='701'
        """)
        assert missing is not None
        assert _scalar("SELECT COUNT(*) FROM biofloc_source_records") == first_count

        # Phase 3: accumulated, monthly and projected cycle financial views.
        integration_status = client.get("/api/v1/integrations/biofloc/status", headers=headers)
        assert integration_status.status_code == 200, integration_status.text
        cycle = integration_status.json()["cycles"][0]
        cycle_budget = client.post("/api/v1/budgets", json={
            "name": "Presupuesto ciclo LT-E2E-501",
            "period_start": today.isoformat(),
            "period_end": (today + timedelta(days=365)).isoformat(),
            "notes": "Presupuesto sintético de ciclo para prueba E2E",
        }, headers=headers)
        assert cycle_budget.status_code == 201, cycle_budget.text
        cycle_budget_id = cycle_budget.json()["id"]
        cycle_budget_line = client.post(f"/api/v1/budgets/{cycle_budget_id}/lines", json={
            "account_id": accounts["5201"]["id"],
            "production_cycle_id": cycle["id"],
            "planned_amount": "1000.00",
            "notes": "Presupuesto de costos del ciclo",
        }, headers=headers)
        assert cycle_budget_line.status_code == 201, cycle_budget_line.text
        cycle_budget_active = client.patch(
            f"/api/v1/budgets/{cycle_budget_id}/status",
            json={"status": "ACTIVE"},
            headers=headers,
        )
        assert cycle_budget_active.status_code == 200, cycle_budget_active.text
        cycle_financial = client.get(
            f"/api/v1/integrations/biofloc/cycles/501/financial?month={today.strftime('%Y-%m')}",
            headers=headers,
        )
        assert cycle_financial.status_code == 200, cycle_financial.text
        financial_data = cycle_financial.json()
        assert Decimal(str(financial_data["accumulated"]["biofloc_direct_cost"])) == Decimal("150.00")
        assert Decimal(str(financial_data["monthly"]["biofloc_inventory_consumption"])) == Decimal("25.00")
        assert financial_data["monthly"]["biofloc_issue_movements"] == 1
        assert Decimal(str(financial_data["monthly"]["biofloc_source_expenses"])) == Decimal("150.00")
        assert financial_data["monthly"]["biofloc_source_expense_movements"] == 1
        assert Decimal(str(financial_data["projected"]["active_cycle_budget_remaining"])) == Decimal("1000.00")
        assert financial_data["projected"]["complete_through_harvest"] is True
        assert Decimal(str(financial_data["projected"]["projected_total_cost_at_harvest"])) == Decimal("1000.00")
        assert Decimal(str(financial_data["accumulated"]["accounting_net_result"])) == Decimal("0.00")
        cycle_comparison = client.get("/api/v1/integrations/biofloc/cycles/comparison", headers=headers)
        assert cycle_comparison.status_code == 200, cycle_comparison.text
        assert len(cycle_comparison.json()["cycles"]) == 1
        assert cycle_comparison.json()["cycles"][0]["cycle_code"] == "LT-E2E-501"


        # Reappearance clears the tombstone and does not duplicate the source row.
        source_lists["/api/v1/gastos/"] = [expense, tank_expense, general_expense, other_tank_expense]
        third_sync = client.post("/api/v1/integrations/biofloc/sync", headers=headers)
        assert third_sync.status_code == 200, third_sync.text
        restored = _scalar("""
            SELECT source_missing_since FROM biofloc_source_records
            WHERE source_entity='gastos' AND source_id='701'
        """)
        assert restored is None
        assert _scalar("SELECT COUNT(*) FROM biofloc_source_records") == first_count
        assert _scalar("SELECT COUNT(*) FROM accounting_vouchers") == voucher_count_before

        production_view = client.get("/api/v1/integrations/biofloc/cycles/501/production", headers=headers)
        assert production_view.status_code == 200, production_view.text
        assert production_view.json()["stocked_fish"] == 1000
        assert production_view.json()["estimated_live_population"] == 1000
        assert production_view.json()["biomass_status"] == "NO_BIOMETRY"

        history_view = client.get("/api/v1/integrations/biofloc/cycles/501/history", headers=headers)
        assert history_view.status_code == 200, history_view.text
        assert history_view.json()["totals"]["biometry_records"] == 0

        cost_trace = client.get("/api/v1/integrations/biofloc/cycles/501/cost-trace", headers=headers)
        assert cost_trace.status_code == 200, cost_trace.text
        assert Decimal(str(cost_trace.json()["reconciliation"]["source_snapshot_direct_cost"])) == Decimal("150.00")
        assert Decimal(str(cost_trace.json()["reconciliation"]["traced_inventory_issue_cost"])) == Decimal("25.00")
        assert cost_trace.json()["reconciliation"]["cycle_trace_complete"] is False

        inventory_valuation = client.get("/api/v1/integrations/biofloc/inventory/valuation", headers=headers)
        assert inventory_valuation.status_code == 200, inventory_valuation.text
        assert inventory_valuation.json()["status"] == "REQUIRES_REVIEW"
        assert inventory_valuation.json()["issues"]

        inventory_kardex = client.get("/api/v1/integrations/biofloc/inventory/kardex?limit=100", headers=headers)
        assert inventory_kardex.status_code == 200, inventory_kardex.text
        assert inventory_kardex.json()["checks"]["movement_count"] == 1

        # Full annual close on a completed historical exercise (2025).
        historical_periods = {}
        for month in range(1, 13):
            created_period = client.post(
                "/api/v1/periods",
                json={"year": 2025, "month": month},
                headers=headers,
            )
            assert created_period.status_code == 201, created_period.text
            historical_periods[month] = created_period.json()["id"]

        historical_december = date(2025, 12, 15)
        _posted_voucher(
            client, headers, historical_periods[12], historical_december, accounts,
            [("1101", "1000.00", "0", "Aporte recibido"),
             ("4101", "0", "1000.00", "Ingreso del ejercicio")],
            "Ingreso histórico para cierre anual E2E", "RECEIPT",
        )
        for month in range(1, 12):
            closed = client.post(
                f"/api/v1/periods/{historical_periods[month]}/close",
                headers=headers,
            )
            assert closed.status_code == 200, closed.text
            assert closed.json()["status"] == "CLOSED"

        historical_readiness = client.get(
            "/api/v1/periods/annual-close-readiness/2025",
            headers=headers,
        )
        assert historical_readiness.status_code == 200, historical_readiness.text
        assert historical_readiness.json()["ready"] is True
        assert historical_readiness.json()["annual_result_before_close"] == "1000.00"

        annual_close = client.post("/api/v1/periods/annual-close/2025", headers=headers)
        assert annual_close.status_code == 201, annual_close.text
        assert annual_close.json()["status"] == "POSTED"
        assert annual_close.json()["annual_result"] == "1000.00"
        assert annual_close.json()["result_transferred_to_account"] == "3201"
        assert annual_close.json()["period_december_status"] == "CLOSED"

        repeated_annual_close = client.post("/api/v1/periods/annual-close/2025", headers=headers)
        assert repeated_annual_close.status_code == 409
        closed_balance_sheet = client.get(
            "/api/v1/reports/balance-sheet?as_of_date=2025-12-31",
            headers=headers,
        )
        assert closed_balance_sheet.status_code == 200, closed_balance_sheet.text
        assert closed_balance_sheet.json()["is_balanced"] is True
        assert closed_balance_sheet.json()["current_year_result"] == "0.00"
        assert closed_balance_sheet.json()["total_assets"] == "1000.00"
        assert closed_balance_sheet.json()["total_equity"] == "1000.00"

        closed_income_statement = client.get(
            "/api/v1/reports/income-statement?start_date=2025-01-01&end_date=2025-12-31",
            headers=headers,
        )
        assert closed_income_statement.status_code == 200, closed_income_statement.text
        assert closed_income_statement.json()["revenue"] == "1000.00"
        assert closed_income_statement.json()["net_result"] == "1000.00"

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
