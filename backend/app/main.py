from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.health import router as health_router
from app.api.accounts import router as accounts_router
from app.api.auth import router as auth_router
from app.api.user_management import router as user_management_router
from app.api.vouchers import router as vouchers_router
from app.api.periods import router as periods_router
from app.api.reports import router as reports_router
from app.api.cash import router as cash_router
from app.api.cash_reconciliations import router as cash_reconciliations_router
from app.api.budgets import router as budgets_router
from app.api.financial_loans import router as financial_loans_router
from app.api.voucher_reversals import router as voucher_reversals_router
from app.api.receivables_payables import router as balances_router
from app.api.financial_documents import router as financial_documents_router
from app.api.third_parties import router as third_parties_router
from app.api.voucher_documents import router as voucher_documents_router
from app.api.integrations_biofloc import router as integrations_biofloc_router
from app.core.config import settings

app = FastAPI(title=settings.app_name, version="0.1.0", description="API financiera y contable de AquaConta")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["GET","POST","PUT","PATCH","DELETE"], allow_headers=["Authorization","Content-Type","X-Request-ID"])
app.include_router(health_router, prefix=settings.api_v1_prefix)
app.include_router(auth_router, prefix=settings.api_v1_prefix)
app.include_router(user_management_router, prefix=settings.api_v1_prefix)
app.include_router(vouchers_router, prefix=settings.api_v1_prefix)
app.include_router(periods_router, prefix=settings.api_v1_prefix)
app.include_router(accounts_router, prefix=settings.api_v1_prefix)
app.include_router(reports_router, prefix=settings.api_v1_prefix)
app.include_router(cash_router, prefix=settings.api_v1_prefix)
app.include_router(cash_reconciliations_router, prefix=settings.api_v1_prefix)
app.include_router(budgets_router, prefix=settings.api_v1_prefix)
app.include_router(financial_loans_router, prefix=settings.api_v1_prefix)
app.include_router(voucher_reversals_router, prefix=settings.api_v1_prefix)
app.include_router(balances_router, prefix=settings.api_v1_prefix)
app.include_router(financial_documents_router, prefix=settings.api_v1_prefix)
app.include_router(third_parties_router, prefix=settings.api_v1_prefix)
app.include_router(voucher_documents_router, prefix=settings.api_v1_prefix)
app.include_router(integrations_biofloc_router, prefix=settings.api_v1_prefix)

@app.get("/", tags=["Sistema"])
def root() -> dict[str,str]:
    return {"name":"AquaConta","docs":"/docs","health":f"{settings.api_v1_prefix}/health"}
