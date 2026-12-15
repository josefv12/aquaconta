"""Catálogo contable: los endpoints se habilitarán tras incorporar autenticación y autorización por empresa."""
from fastapi import APIRouter

router = APIRouter(prefix="/accounts", tags=["Contabilidad"])

@router.get("/status")
def accounts_module_status() -> dict[str, str]:
    return {"module": "chart_of_accounts", "status": "foundation_ready", "message": "El catálogo requiere sesión autenticada y contexto de empresa para operar."}
