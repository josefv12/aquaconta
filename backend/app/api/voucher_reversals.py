from datetime import date,datetime,timezone
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,status
from pydantic import BaseModel,Field,model_validator
from sqlalchemy import func,select,text
from sqlalchemy.orm import Session
from app.api.deps import AuthContext,get_auth_context
from app.db.session import get_db
from app.models.accounting import AccountingPeriod,JournalEntry,JournalEntryLine,Voucher

router=APIRouter(prefix="/vouchers",tags=["Contabilidad"])
WRITE_ROLES={"OWNER","ADMIN","ACCOUNTANT"}

class VoucherReversalCreate(BaseModel):
 entry_date:date
 reason:str=Field(min_length=3,max_length=500)
 @model_validator(mode="after")
 def valid_reason(self):
  if len(self.reason.strip())<3:raise ValueError("El motivo debe tener al menos tres caracteres.")
  return self

def validate_reversal_date(original_date:date,reversal_date:date)->None:
 if reversal_date<original_date:raise ValueError("La fecha de reversión no puede ser anterior a la fecha del comprobante original.")

def _reversal_lines(lines:list[JournalEntryLine])->list[dict]:
 return [{"account_id":line.account_id,"production_cycle_id":line.production_cycle_id,"memo":line.memo,
          "debit":Decimal(line.credit),"credit":Decimal(line.debit)} for line in lines]

@router.post("/{voucher_id}/reverse",status_code=status.HTTP_201_CREATED,summary="Revertir comprobante contabilizado")
def reverse_voucher(voucher_id:UUID,payload:VoucherReversalCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 if ctx.role not in WRITE_ROLES:raise HTTPException(status_code=403,detail="No tienes permisos para revertir comprobantes.")
 original=db.scalar(select(Voucher).where(Voucher.id==voucher_id,Voucher.business_id==ctx.business_id).with_for_update())
 if original is None:raise HTTPException(status_code=404,detail="Comprobante no encontrado.")
 if original.status!="POSTED":raise HTTPException(status_code=409,detail="Solo se pueden revertir comprobantes contabilizados que no hayan sido revertidos.")
 if original.voucher_type in {"REVERSAL","CLOSING"}:raise HTTPException(status_code=409,detail="Los comprobantes de reversión o cierre no se pueden revertir desde este flujo.")
 linked=db.execute(text("""
 SELECT
  (SELECT COUNT(*) FROM financial_documents WHERE business_id=:business_id AND source_voucher_id=:voucher_id)
 +(SELECT COUNT(*) FROM payment_applications WHERE business_id=:business_id AND payment_voucher_id=:voucher_id)
 +(SELECT COUNT(*) FROM financial_loans WHERE business_id=:business_id AND disbursement_voucher_id=:voucher_id)
 +(SELECT COUNT(*) FROM loan_payment_applications WHERE business_id=:business_id AND payment_voucher_id=:voucher_id)
 +(SELECT COUNT(*) FROM bank_statement_lines s JOIN journal_entry_lines l ON l.id=s.matched_journal_line_id
   JOIN journal_entries e ON e.business_id=l.business_id AND e.id=l.journal_entry_id
   WHERE s.business_id=:business_id AND e.voucher_id=:voucher_id)
 """),{"business_id":str(ctx.business_id),"voucher_id":str(voucher_id)}).scalar_one()
 if linked:
  raise HTTPException(status_code=409,detail="El comprobante está vinculado a cartera, préstamos o conciliaciones. Desvincula o corrige primero el auxiliar correspondiente para conservar la trazabilidad.")
 entry=db.scalar(select(JournalEntry).where(JournalEntry.business_id==ctx.business_id,JournalEntry.voucher_id==voucher_id).with_for_update())
 if entry is None:raise HTTPException(status_code=409,detail="El comprobante no tiene asiento contable para revertir.")
 try:validate_reversal_date(entry.entry_date,payload.entry_date)
 except ValueError as exc:raise HTTPException(status_code=422,detail=str(exc)) from exc
 period=db.scalar(select(AccountingPeriod).where(AccountingPeriod.business_id==ctx.business_id,AccountingPeriod.period_year==payload.entry_date.year,AccountingPeriod.period_month==payload.entry_date.month).with_for_update())
 if period is None or period.status not in {"OPEN","REOPENED"}:raise HTTPException(status_code=409,detail="No existe un periodo abierto para la fecha de reversión.")
 lines=list(db.scalars(select(JournalEntryLine).where(JournalEntryLine.business_id==ctx.business_id,JournalEntryLine.journal_entry_id==entry.id).order_by(JournalEntryLine.line_number)).all())
 if len(lines)<2:raise HTTPException(status_code=409,detail="El asiento original no tiene líneas suficientes para revertirse.")
 try:
  db.execute(text("SELECT pg_advisory_xact_lock(hashtext('aquaconta_voucher_number'), hashtext(:business_id))"),{"business_id":str(ctx.business_id)})
  last_number=db.scalar(select(func.max(Voucher.voucher_number)).where(Voucher.business_id==ctx.business_id)) or 0
  reversal=Voucher(business_id=ctx.business_id,voucher_number=last_number+1,voucher_type="REVERSAL",
   description=f"Reversión del comprobante #{original.voucher_number}: {payload.reason.strip()}",
   status="DRAFT",third_party_id=original.third_party_id,
   external_reference=f"REV-{original.voucher_number}",reversal_of_voucher_id=original.id)
  db.add(reversal);db.flush()
  reversal_entry=JournalEntry(business_id=ctx.business_id,voucher_id=reversal.id,accounting_period_id=period.id,
   entry_date=payload.entry_date,description=reversal.description)
  db.add(reversal_entry);db.flush()
  reversal_lines=[JournalEntryLine(business_id=ctx.business_id,journal_entry_id=reversal_entry.id,line_number=i,
   account_id=line["account_id"],production_cycle_id=line["production_cycle_id"],
   memo=("Reversión: "+line["memo"]) if line["memo"] else "Reversión contable",
   debit=line["debit"],credit=line["credit"]) for i,line in enumerate(_reversal_lines(lines),start=1)]
  db.add_all(reversal_lines);db.flush()
  reversal.status="POSTED";reversal.posted_at=datetime.now(timezone.utc)
  original.status="REVERSED"
  db.commit()
 except Exception as exc:
  db.rollback()
  if isinstance(exc,HTTPException):raise
  raise HTTPException(status_code=409,detail="No fue posible crear la reversión; revisa periodo, integridad y referencias contables.") from exc
 return {"original_voucher_id":str(original.id),"original_status":"REVERSED","reversal_voucher_id":str(reversal.id),
  "reversal_voucher_number":reversal.voucher_number,"reversal_status":"POSTED","message":"Comprobante revertido con un nuevo asiento de signo contrario."}
