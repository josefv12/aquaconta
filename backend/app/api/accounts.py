from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import ChartOfAccount
from app.schemas.account import AccountCreate, AccountOut, AccountClassificationUpdate

router = APIRouter(prefix="/accounts", tags=["Contabilidad"])

@router.get("", response_model=list[AccountOut], summary="Consultar plan de cuentas")
def list_accounts(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> list[ChartOfAccount]:
    return list(db.scalars(select(ChartOfAccount).where(ChartOfAccount.business_id == ctx.business_id).order_by(ChartOfAccount.code)).all())

@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED, summary="Crear cuenta contable")
def create_account(payload: AccountCreate, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)) -> ChartOfAccount:
    if ctx.role not in {"OWNER", "ADMIN", "ACCOUNTANT"}:
        raise HTTPException(status_code=403, detail="No tienes permisos para modificar el plan de cuentas.")
    if payload.parent_id:
        parent = db.scalar(select(ChartOfAccount).where(ChartOfAccount.id == payload.parent_id, ChartOfAccount.business_id == ctx.business_id))
        if parent is None:
            raise HTTPException(status_code=404, detail="La cuenta padre no existe en esta empresa.")
        if parent.is_postable:
            raise HTTPException(status_code=422, detail="Una cuenta imputable no puede tener cuentas hijas.")
    account = ChartOfAccount(business_id=ctx.business_id, code=payload.code.strip(), name=payload.name.strip(), account_type=payload.account_type, normal_balance=payload.normal_balance, parent_id=payload.parent_id, liquidity_classification=payload.liquidity_classification, cash_flow_activity=payload.cash_flow_activity, is_inventory=payload.is_inventory, is_postable=payload.is_postable, is_active=True)
    db.add(account)
    try:
        db.commit()
        db.refresh(account)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese código o la jerarquía no es válida.")
    return account


@router.patch("/{account_id}/classification", response_model=AccountOut, summary="Actualizar clasificación de flujo de efectivo, liquidez e inventario")
def update_account_classification(
    account_id: UUID,
    payload: AccountClassificationUpdate,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> ChartOfAccount:
    if ctx.role not in {"OWNER", "ADMIN", "ACCOUNTANT"}:
        raise HTTPException(status_code=403, detail="No tienes permisos para modificar el plan de cuentas.")
    account = db.scalar(select(ChartOfAccount).where(
        ChartOfAccount.id == account_id,
        ChartOfAccount.business_id == ctx.business_id,
    ))
    if account is None:
        raise HTTPException(status_code=404, detail="La cuenta contable no existe en esta empresa.")
    changes = payload.model_dump(exclude_unset=True)
    if account.account_type in {"ASSET", "LIABILITY"}:
        new_inventory = changes.get("is_inventory", account.is_inventory)
        if new_inventory and account.account_type != "ASSET":
            raise HTTPException(status_code=422, detail="Solo una cuenta de activo puede marcarse como inventario.")
        new_classification = changes.get("liquidity_classification", account.liquidity_classification)
        if new_classification is None:
            raise HTTPException(status_code=422, detail="La cuenta debe tener clasificación corriente o no corriente.")
    elif "liquidity_classification" in changes or "is_inventory" in changes:
        raise HTTPException(status_code=422, detail="La liquidez y el inventario solo aplican a activos y pasivos.")
    for field, value in changes.items():
        setattr(account, field, value)
    try:
        db.commit()
        db.refresh(account)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=422, detail="La clasificación indicada no es válida.")
    return account

@router.get("/status", summary="Estado del módulo contable")
def accounts_module_status() -> dict[str, str]:
    return {"module": "chart_of_accounts", "status": "api_ready", "message": "Plan de cuentas disponible con sesión autenticada."}
