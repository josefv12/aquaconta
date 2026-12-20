from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from decimal import Decimal
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db
from app.models.accounting import Business, ChartOfAccount, JournalEntry, JournalEntryLine, Voucher
from app.models.financial_document import FinancialDocument, PaymentApplication
from app.models.third_party import ThirdParty
from app.schemas.financial_document import FinancialDocumentCreate, PaymentApplicationCreate

router = APIRouter(prefix="/financial-documents", tags=["Cartera y obligaciones"])
WRITE_ROLES = {"OWNER","ADMIN","ACCOUNTANT"}

def _net_balance(debit: Decimal, credit: Decimal, kind: str, for_payment: bool = False) -> Decimal:
    if kind == "RECEIVABLE":
        return credit - debit if for_payment else debit - credit
    return debit - credit if for_payment else credit - debit


def _business_today(db: Session, business_id: UUID) -> date:
    timezone_name = db.scalar(select(Business.timezone).where(Business.id == business_id)) or "America/Bogota"
    try:
        business_timezone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        business_timezone = ZoneInfo("America/Bogota")
    return datetime.now(business_timezone).date()


def _account_balance(db: Session, business_id: UUID, voucher_id: UUID, account_code: str, kind: str, for_payment: bool = False) -> Decimal:
    debit, credit = db.execute(
        select(
            func.coalesce(func.sum(JournalEntryLine.debit), 0),
            func.coalesce(func.sum(JournalEntryLine.credit), 0),
        )
        .join(JournalEntry, (JournalEntry.business_id == JournalEntryLine.business_id) & (JournalEntry.id == JournalEntryLine.journal_entry_id))
        .join(Voucher, (Voucher.business_id == JournalEntry.business_id) & (Voucher.id == JournalEntry.voucher_id))
        .join(ChartOfAccount, (ChartOfAccount.business_id == JournalEntryLine.business_id) & (ChartOfAccount.id == JournalEntryLine.account_id))
        .where(
            Voucher.business_id == business_id,
            Voucher.id == voucher_id,
            Voucher.status == "POSTED",
            ChartOfAccount.code == account_code,
        )
    ).one()
    return _net_balance(Decimal(debit or 0), Decimal(credit or 0), kind, for_payment)

def _applied_total(db: Session,business_id: UUID,document_id: UUID|None=None,voucher_id: UUID|None=None)->Decimal:
    q=select(func.coalesce(func.sum(PaymentApplication.amount),0)).where(PaymentApplication.business_id==business_id)
    if document_id: q=q.where(PaymentApplication.financial_document_id==document_id)
    if voucher_id: q=q.where(PaymentApplication.payment_voucher_id==voucher_id)
    return Decimal(db.scalar(q) or 0)

def _document_payload(db: Session,doc: FinancialDocument,today: date,applied_amount: Decimal|None=None)->dict:
    applied=applied_amount if applied_amount is not None else _applied_total(db,doc.business_id,document_id=doc.id)
    outstanding=max(Decimal("0.00"),Decimal(doc.original_amount)-applied)
    overdue=max(0,(today-doc.due_date).days) if outstanding>0 else 0
    return {"id":str(doc.id),"kind":doc.kind,"third_party_id":str(doc.third_party_id),"source_voucher_id":str(doc.source_voucher_id),"document_number":doc.document_number,"issue_date":doc.issue_date.isoformat(),"due_date":doc.due_date.isoformat(),"original_amount":str(doc.original_amount),"applied_amount":str(applied),"outstanding_amount":str(outstanding),"status":"SETTLED" if outstanding==0 else ("OVERDUE" if doc.due_date<today else "OPEN"),"overdue_days":overdue}

@router.get("",summary="Listar documentos de cartera y obligaciones")
def list_financial_documents(kind: Literal["RECEIVABLE","PAYABLE"]=Query(default="RECEIVABLE"),ctx: AuthContext=Depends(get_auth_context),db: Session=Depends(get_db))->dict:
    docs=list(db.scalars(select(FinancialDocument).where(FinancialDocument.business_id==ctx.business_id,FinancialDocument.kind==kind).order_by(FinancialDocument.due_date,FinancialDocument.document_number).limit(500)).all())
    applied_rows=db.execute(
        select(PaymentApplication.financial_document_id,func.coalesce(func.sum(PaymentApplication.amount),0))
        .where(PaymentApplication.business_id==ctx.business_id,PaymentApplication.financial_document_id.in_([d.id for d in docs]))
        .group_by(PaymentApplication.financial_document_id)
    ).all() if docs else []
    applied_by_document={document_id:Decimal(amount or 0) for document_id,amount in applied_rows}
    today=_business_today(db,ctx.business_id)
    items=[_document_payload(db,d,today,applied_by_document.get(d.id,Decimal("0.00"))) for d in docs]
    return {"kind":kind,"items":items,"count":len(items),"original_total":str(sum((Decimal(x["original_amount"]) for x in items),Decimal("0.00"))),"applied_total":str(sum((Decimal(x["applied_amount"]) for x in items),Decimal("0.00"))),"outstanding_total":str(sum((Decimal(x["outstanding_amount"]) for x in items),Decimal("0.00"))),"overdue_count":sum(x["status"]=="OVERDUE" for x in items)}

@router.post("",status_code=status.HTTP_201_CREATED,summary="Registrar documento por cobrar o pagar")
def create_financial_document(payload: FinancialDocumentCreate,ctx: AuthContext=Depends(get_auth_context),db: Session=Depends(get_db))->dict:
    if ctx.role not in WRITE_ROLES: raise HTTPException(status_code=403,detail="No tienes permisos para registrar documentos.")
    party=db.scalar(select(ThirdParty).where(ThirdParty.id==payload.third_party_id,ThirdParty.business_id==ctx.business_id,ThirdParty.is_active.is_(True)))
    if party is None: raise HTTPException(status_code=404,detail="El tercero no existe, está inactivo o no pertenece a esta empresa.")
    voucher=db.scalar(select(Voucher).where(Voucher.id==payload.source_voucher_id,Voucher.business_id==ctx.business_id).with_for_update())
    if voucher is None or voucher.status!="POSTED": raise HTTPException(status_code=409,detail="El comprobante de origen debe existir y estar contabilizado.")
    if voucher.third_party_id!=payload.third_party_id: raise HTTPException(status_code=422,detail="El tercero del documento debe coincidir con el tercero del comprobante.")
    code="1201" if payload.kind=="RECEIVABLE" else "2101"
    net=_account_balance(db,ctx.business_id,voucher.id,code,payload.kind)
    if net<=0 or payload.original_amount>net: raise HTTPException(status_code=422,detail=f"El comprobante no tiene saldo suficiente en la cuenta {code} para respaldar este documento.")
    entry=db.scalar(select(JournalEntry).where(JournalEntry.business_id==ctx.business_id,JournalEntry.voucher_id==voucher.id))
    if entry is None or entry.entry_date!=payload.issue_date: raise HTTPException(status_code=422,detail="La fecha de emisión debe coincidir con la fecha del comprobante contabilizado.")
    doc=FinancialDocument(business_id=ctx.business_id,kind=payload.kind,third_party_id=payload.third_party_id,source_voucher_id=voucher.id,document_number=payload.document_number.strip(),issue_date=payload.issue_date,due_date=payload.due_date,original_amount=payload.original_amount)
    db.add(doc)
    try: db.commit();db.refresh(doc)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409,detail="El documento ya existe o incumple una restricción de integridad.") from exc
    return _document_payload(db,doc,_business_today(db,ctx.business_id))

@router.get("/{document_id}/applications",summary="Consultar historial de abonos de un documento")
def list_payment_applications(document_id: UUID,ctx: AuthContext=Depends(get_auth_context),db: Session=Depends(get_db))->list[dict]:
    doc=db.scalar(select(FinancialDocument.id).where(FinancialDocument.id==document_id,FinancialDocument.business_id==ctx.business_id))
    if doc is None:
        raise HTTPException(status_code=404,detail="Documento no encontrado.")
    rows=db.execute(
        select(PaymentApplication,Voucher,JournalEntry)
        .join(Voucher,(Voucher.business_id==PaymentApplication.business_id)&(Voucher.id==PaymentApplication.payment_voucher_id))
        .join(JournalEntry,(JournalEntry.business_id==Voucher.business_id)&(JournalEntry.voucher_id==Voucher.id))
        .where(PaymentApplication.business_id==ctx.business_id,PaymentApplication.financial_document_id==document_id,Voucher.status=="POSTED")
        .order_by(PaymentApplication.applied_at,PaymentApplication.id)
    ).all()
    return [{"id":str(app.id),"amount":str(app.amount),"memo":app.memo,"applied_at":app.applied_at.isoformat() if app.applied_at else None,"voucher_id":str(voucher.id),"voucher_number":voucher.voucher_number,"voucher_type":voucher.voucher_type,"description":voucher.description,"entry_date":entry.entry_date.isoformat()} for app,voucher,entry in rows]

@router.post("/{document_id}/applications",status_code=status.HTTP_201_CREATED,summary="Aplicar pago o abono a documento")
def apply_payment(document_id: UUID,payload: PaymentApplicationCreate,ctx: AuthContext=Depends(get_auth_context),db: Session=Depends(get_db))->dict:
    if ctx.role not in WRITE_ROLES: raise HTTPException(status_code=403,detail="No tienes permisos para aplicar pagos.")
    doc=db.scalar(select(FinancialDocument).where(FinancialDocument.id==document_id,FinancialDocument.business_id==ctx.business_id).with_for_update())
    if doc is None: raise HTTPException(status_code=404,detail="Documento no encontrado.")
    voucher=db.scalar(select(Voucher).where(Voucher.id==payload.payment_voucher_id,Voucher.business_id==ctx.business_id).with_for_update())
    if voucher is None or voucher.status!="POSTED": raise HTTPException(status_code=409,detail="El comprobante del pago debe existir y estar contabilizado.")
    expected="RECEIPT" if doc.kind=="RECEIVABLE" else "PAYMENT"
    if voucher.voucher_type!=expected: raise HTTPException(status_code=422,detail=f"El comprobante debe ser de tipo {expected}.")
    if voucher.third_party_id!=doc.third_party_id: raise HTTPException(status_code=422,detail="El tercero del pago no coincide con el tercero del documento.")
    code="1201" if doc.kind=="RECEIVABLE" else "2101"
    net=_account_balance(db,ctx.business_id,voucher.id,code,doc.kind,for_payment=True)
    if net<=0: raise HTTPException(status_code=422,detail="El comprobante no contiene movimiento válido en la cuenta de cartera correspondiente.")
    doc_applied=_applied_total(db,ctx.business_id,document_id=doc.id)
    voucher_applied=_applied_total(db,ctx.business_id,voucher_id=voucher.id)
    if payload.amount>Decimal(doc.original_amount)-doc_applied: raise HTTPException(status_code=409,detail="El abono supera el saldo pendiente del documento.")
    if payload.amount>net-voucher_applied: raise HTTPException(status_code=409,detail="El abono supera el importe disponible del comprobante de pago.")
    app=PaymentApplication(business_id=ctx.business_id,financial_document_id=doc.id,payment_voucher_id=voucher.id,amount=payload.amount,memo=payload.memo.strip() if payload.memo else None)
    db.add(app)
    try: db.commit();db.refresh(app)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409,detail="No fue posible aplicar el abono por una restricción de integridad.") from exc
    return {"id":str(app.id),"financial_document_id":str(doc.id),"payment_voucher_id":str(voucher.id),"amount":str(app.amount),"applied_at":app.applied_at.isoformat() if app.applied_at else None,"document_outstanding":str(Decimal(doc.original_amount)-_applied_total(db,ctx.business_id,document_id=doc.id))}
