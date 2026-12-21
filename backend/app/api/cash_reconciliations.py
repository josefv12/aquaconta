from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.db.session import get_db

router=APIRouter(prefix="/cash-reconciliations",tags=["Conciliación bancaria"])
WRITE_ROLES={"OWNER","ADMIN","ACCOUNTANT"}

class ReconciliationCreate(BaseModel):
 account_id:UUID
 period_start:date
 period_end:date
 opening_balance:Decimal=Field(max_digits=18,decimal_places=2)
 closing_balance:Decimal=Field(max_digits=18,decimal_places=2)
 notes:str|None=Field(default=None,max_length=1000)
 @model_validator(mode="after")
 def valid_period(self):
  if self.period_end<self.period_start: raise ValueError("La fecha final no puede ser anterior a la inicial.")
  if not self.opening_balance.is_finite() or not self.closing_balance.is_finite(): raise ValueError("Los saldos deben ser valores numéricos finitos.")
  return self

class StatementLineCreate(BaseModel):
 transaction_date:date
 description:str=Field(min_length=2,max_length=500)
 reference:str|None=Field(default=None,max_length=120)
 amount:Decimal=Field(max_digits=18,decimal_places=2)
 @model_validator(mode="after")
 def valid_amount(self):
  if not self.amount.is_finite() or self.amount==0: raise ValueError("El movimiento debe tener un importe distinto de cero.")
  if self.amount.as_tuple().exponent < -2: raise ValueError("El movimiento admite máximo dos decimales.")
  return self

class MatchLineCreate(BaseModel):
 journal_entry_line_id:UUID

def signed_amount(debit:Decimal,credit:Decimal)->Decimal:
 return Decimal(debit or 0)-Decimal(credit or 0)

def reconciliation_balances_match(
 opening_balance:Decimal,
 statement_movement:Decimal,
 statement_closing:Decimal,
 book_opening_balance:Decimal,
 book_closing_balance:Decimal,
)->bool:
 return (
  opening_balance==book_opening_balance
  and opening_balance+statement_movement==statement_closing
  and book_closing_balance==statement_closing
 )

def _require_write(ctx:AuthContext):
 if ctx.role not in WRITE_ROLES: raise HTTPException(status_code=403,detail="No tienes permisos para modificar conciliaciones.")

def _get_reconciliation(db:Session,business_id:UUID,reconciliation_id:UUID,lock:bool=False):
 query=text("""SELECT r.*,a.code AS account_code,a.name AS account_name
 FROM bank_reconciliations r JOIN chart_of_accounts a ON a.business_id=r.business_id AND a.id=r.account_id
 WHERE r.business_id=:business_id AND r.id=:id"""+(" FOR UPDATE OF r" if lock else ""))
 row=db.execute(query,{"business_id":str(business_id),"id":str(reconciliation_id)}).mappings().first()
 if not row: raise HTTPException(status_code=404,detail="No se encontró la conciliación.")
 return row

@router.get("",summary="Listar conciliaciones bancarias")
def list_reconciliations(ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 rows=db.execute(text("""
 SELECT r.id,r.account_id,a.code AS account_code,a.name AS account_name,r.period_start,r.period_end,
 r.opening_balance,r.closing_balance,r.status,r.notes,r.created_at,r.reconciled_at,
 COUNT(l.id)::int AS statement_lines,
 COUNT(l.id) FILTER(WHERE l.matched_journal_line_id IS NOT NULL)::int AS matched_lines
 FROM bank_reconciliations r JOIN chart_of_accounts a ON a.business_id=r.business_id AND a.id=r.account_id
 LEFT JOIN bank_statement_lines l ON l.business_id=r.business_id AND l.reconciliation_id=r.id
 WHERE r.business_id=:business_id
 GROUP BY r.id,a.code,a.name ORDER BY r.period_end DESC,r.created_at DESC
 """),{"business_id":str(ctx.business_id)}).mappings().all()
 return [dict(x) for x in rows]

@router.post("",status_code=status.HTTP_201_CREATED,summary="Crear conciliación bancaria")
def create_reconciliation(payload:ReconciliationCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _require_write(ctx)
 account=db.execute(text("""SELECT id,code,name FROM chart_of_accounts
 WHERE id=:account_id AND business_id=:business_id AND account_type='ASSET'
 AND code IN ('1101','1102') AND is_active=TRUE AND is_postable=TRUE FOR UPDATE"""),
 {"account_id":str(payload.account_id),"business_id":str(ctx.business_id)}).mappings().first()
 if not account: raise HTTPException(status_code=422,detail="Selecciona una cuenta activa de caja o bancos (1101/1102).")
 overlap=db.execute(text("""SELECT id FROM bank_reconciliations WHERE business_id=:business_id AND account_id=:account_id
 AND daterange(period_start,period_end,'[]') && daterange(:start,:end,'[]') LIMIT 1"""),
 {"business_id":str(ctx.business_id),"account_id":str(payload.account_id),"start":payload.period_start,"end":payload.period_end}).first()
 if overlap: raise HTTPException(status_code=409,detail="Ya existe una conciliación para esa cuenta con fechas que se cruzan.")
 row=db.execute(text("""INSERT INTO bank_reconciliations
 (business_id,account_id,period_start,period_end,opening_balance,closing_balance,notes)
 VALUES (:business_id,:account_id,:start,:end,:opening,:closing,:notes) RETURNING id"""),
 {"business_id":str(ctx.business_id),"account_id":str(payload.account_id),"start":payload.period_start,"end":payload.period_end,
 "opening":payload.opening_balance,"closing":payload.closing_balance,"notes":payload.notes}).scalar_one()
 db.commit()
 return {"id":str(row),"status":"OPEN","message":"Conciliación creada. Registra los movimientos del extracto y vincúlalos al mayor."}

@router.get("/{reconciliation_id}",summary="Consultar detalle y diferencias de conciliación")
def get_reconciliation(reconciliation_id:UUID,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 rec=_get_reconciliation(db,ctx.business_id,reconciliation_id)
 statement=db.execute(text("""SELECT id,transaction_date,description,reference,amount,matched_journal_line_id
 FROM bank_statement_lines WHERE business_id=:business_id AND reconciliation_id=:id
 ORDER BY transaction_date,id"""),{"business_id":str(ctx.business_id),"id":str(reconciliation_id)}).mappings().all()
 book=db.execute(text("""SELECT l.id AS journal_entry_line_id,e.entry_date,v.voucher_number,e.description,
 l.memo,l.debit,l.credit,(l.debit-l.credit) AS amount,
 EXISTS(SELECT 1 FROM bank_statement_lines s WHERE s.business_id=l.business_id AND s.matched_journal_line_id=l.id) AS matched
 FROM journal_entry_lines l JOIN journal_entries e ON e.business_id=l.business_id AND e.id=l.journal_entry_id
 JOIN accounting_vouchers v ON v.business_id=e.business_id AND v.id=e.voucher_id
 WHERE l.business_id=:business_id AND l.account_id=:account_id AND e.entry_date BETWEEN :start AND :end
 AND v.status IN ('POSTED','REVERSED') ORDER BY e.entry_date,v.voucher_number,l.line_number"""),
 {"business_id":str(ctx.business_id),"account_id":str(rec["account_id"]),"start":rec["period_start"],"end":rec["period_end"]}).mappings().all()
 statement_sum=sum((Decimal(x["amount"]) for x in statement),Decimal("0.00"))
 unmatched_statement=sum(1 for x in statement if x["matched_journal_line_id"] is None)
 unmatched_book=sum(1 for x in book if not x["matched"])
 book_opening_balance=db.execute(text("""SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_entry_lines l
 JOIN journal_entries e ON e.business_id=l.business_id AND e.id=l.journal_entry_id
 JOIN accounting_vouchers v ON v.business_id=e.business_id AND v.id=e.voucher_id
 WHERE l.business_id=:business_id AND l.account_id=:account_id AND e.entry_date<:start AND v.status IN ('POSTED','REVERSED')"""),
 {"business_id":str(ctx.business_id),"account_id":str(rec["account_id"]),"start":rec["period_start"]}).scalar_one()
 book_balance=db.execute(text("""SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_entry_lines l
 JOIN journal_entries e ON e.business_id=l.business_id AND e.id=l.journal_entry_id
 JOIN accounting_vouchers v ON v.business_id=e.business_id AND v.id=e.voucher_id
 WHERE l.business_id=:business_id AND l.account_id=:account_id AND e.entry_date<=:end AND v.status IN ('POSTED','REVERSED')"""),
 {"business_id":str(ctx.business_id),"account_id":str(rec["account_id"]),"end":rec["period_end"]}).scalar_one()
 statement_calculated=Decimal(rec["opening_balance"])+statement_sum
 return {"reconciliation":{"id":str(rec["id"]),"account_id":str(rec["account_id"]),"account_code":rec["account_code"],
 "account_name":rec["account_name"],"period_start":rec["period_start"].isoformat(),"period_end":rec["period_end"].isoformat(),
 "opening_balance":str(rec["opening_balance"]),"closing_balance":str(rec["closing_balance"]),"status":rec["status"],
 "notes":rec["notes"]},"summary":{"statement_line_count":len(statement),"unmatched_statement_lines":unmatched_statement,
 "book_movement_count":len(book),"unmatched_book_movements":unmatched_book,"statement_calculated_closing":str(statement_calculated),
 "statement_difference":str(Decimal(rec["closing_balance"])-statement_calculated),"book_opening_balance":str(book_opening_balance),
 "opening_balance_difference":str(Decimal(rec["opening_balance"])-Decimal(book_opening_balance)),
 "book_closing_balance":str(book_balance),
 "book_difference":str(Decimal(rec["closing_balance"])-Decimal(book_balance)),
 "can_complete":unmatched_statement==0 and unmatched_book==0 and reconciliation_balances_match(
  Decimal(rec["opening_balance"]),statement_sum,Decimal(rec["closing_balance"]),
  Decimal(book_opening_balance),Decimal(book_balance)
 )},
 "statement_lines":[{**dict(x),"id":str(x["id"]),"transaction_date":x["transaction_date"].isoformat(),
 "matched_journal_line_id":str(x["matched_journal_line_id"]) if x["matched_journal_line_id"] else None,
 "amount":str(x["amount"])} for x in statement],
 "book_movements":[{**dict(x),"journal_entry_line_id":str(x["journal_entry_line_id"]),"entry_date":x["entry_date"].isoformat(),
 "debit":str(x["debit"]),"credit":str(x["credit"]),"amount":str(x["amount"])} for x in book]}

@router.post("/{reconciliation_id}/lines",status_code=status.HTTP_201_CREATED,summary="Registrar movimiento del extracto")
def add_statement_line(reconciliation_id:UUID,payload:StatementLineCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _require_write(ctx);rec=_get_reconciliation(db,ctx.business_id,reconciliation_id,lock=True)
 if rec["status"]!="OPEN": raise HTTPException(status_code=409,detail="La conciliación ya está cerrada.")
 if not rec["period_start"]<=payload.transaction_date<=rec["period_end"]: raise HTTPException(status_code=422,detail="La fecha del movimiento está fuera del rango de conciliación.")
 line_id=db.execute(text("""INSERT INTO bank_statement_lines
 (business_id,reconciliation_id,transaction_date,description,reference,amount)
 VALUES (:business_id,:rec,:date,:description,:reference,:amount) RETURNING id"""),
 {"business_id":str(ctx.business_id),"rec":str(reconciliation_id),"date":payload.transaction_date,
 "description":payload.description.strip(),"reference":payload.reference.strip() if payload.reference else None,"amount":payload.amount}).scalar_one()
 db.commit()
 return {"id":str(line_id),"message":"Movimiento del extracto registrado."}

@router.post("/{reconciliation_id}/lines/{statement_line_id}/match",summary="Conciliar movimiento del extracto con el mayor")
def match_statement_line(reconciliation_id:UUID,statement_line_id:UUID,payload:MatchLineCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _require_write(ctx);rec=_get_reconciliation(db,ctx.business_id,reconciliation_id,lock=True)
 if rec["status"]!="OPEN": raise HTTPException(status_code=409,detail="La conciliación ya está cerrada.")
 statement=db.execute(text("""SELECT * FROM bank_statement_lines WHERE id=:line AND business_id=:business_id AND reconciliation_id=:rec FOR UPDATE"""),
 {"line":str(statement_line_id),"business_id":str(ctx.business_id),"rec":str(reconciliation_id)}).mappings().first()
 if not statement: raise HTTPException(status_code=404,detail="Movimiento del extracto no encontrado.")
 book=db.execute(text("""SELECT l.id,l.debit,l.credit,e.entry_date FROM journal_entry_lines l
 JOIN journal_entries e ON e.business_id=l.business_id AND e.id=l.journal_entry_id
 JOIN accounting_vouchers v ON v.business_id=e.business_id AND v.id=e.voucher_id
 WHERE l.id=:line AND l.business_id=:business_id AND l.account_id=:account_id
 AND e.entry_date=:date AND v.status IN ('POSTED','REVERSED') FOR UPDATE OF l"""),
 {"line":str(payload.journal_entry_line_id),"business_id":str(ctx.business_id),"account_id":str(rec["account_id"]),"date":statement["transaction_date"]}).mappings().first()
 if not book: raise HTTPException(status_code=422,detail="El movimiento contable no corresponde a esa cuenta, fecha o comprobante contabilizado.")
 if signed_amount(book["debit"],book["credit"])!=Decimal(statement["amount"]): raise HTTPException(status_code=422,detail="El importe del movimiento contable no coincide con el extracto.")
 duplicate=db.execute(text("SELECT id FROM bank_statement_lines WHERE business_id=:business_id AND matched_journal_line_id=:line AND id<>:id"),
 {"business_id":str(ctx.business_id),"line":str(payload.journal_entry_line_id),"id":str(statement_line_id)}).first()
 if duplicate: raise HTTPException(status_code=409,detail="Ese movimiento contable ya está conciliado.")
 try:
  db.execute(text("UPDATE bank_statement_lines SET matched_journal_line_id=:book WHERE id=:id AND business_id=:business_id"),
  {"book":str(payload.journal_entry_line_id),"id":str(statement_line_id),"business_id":str(ctx.business_id)})
  db.commit()
 except IntegrityError as exc:
  db.rollback()
  raise HTTPException(status_code=409,detail="Ese movimiento contable ya fue conciliado en otro registro.") from exc
 return {"status":"MATCHED","statement_line_id":str(statement_line_id),"journal_entry_line_id":str(payload.journal_entry_line_id)}

@router.post("/{reconciliation_id}/complete",summary="Cerrar conciliación bancaria")
def complete_reconciliation(reconciliation_id:UUID,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _require_write(ctx);rec=_get_reconciliation(db,ctx.business_id,reconciliation_id,lock=True)
 if rec["status"]!="OPEN": raise HTTPException(status_code=409,detail="La conciliación ya está cerrada.")
 detail=get_reconciliation(reconciliation_id,ctx,db)
 if not detail["summary"]["can_complete"]:
  raise HTTPException(status_code=409,detail="No se puede cerrar: hay movimientos sin conciliar o los saldos del extracto y del mayor no coinciden.")
 db.execute(text("UPDATE bank_reconciliations SET status='RECONCILED',reconciled_at=now() WHERE id=:id AND business_id=:business_id"),
 {"id":str(reconciliation_id),"business_id":str(ctx.business_id)})
 db.commit()
 return {"status":"RECONCILED","message":"Conciliación bancaria cerrada y cuadrada."}
