from calendar import monthrange
import logging
from datetime import date
from decimal import Decimal,ROUND_HALF_UP
from typing import Literal
from uuid import UUID, uuid4
from fastapi import APIRouter,Depends,HTTPException,status
from pydantic import BaseModel,Field,model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.api.deps import AuthContext,get_auth_context
from app.db.session import get_db

router=APIRouter(prefix="/financial-loans",tags=["Deuda y financiación"])
logger=logging.getLogger(__name__)
WRITE_ROLES={"OWNER","ADMIN","ACCOUNTANT"}
CENT=Decimal("0.01")

class LoanCreate(BaseModel):
 lender_third_party_id:UUID
 disbursement_voucher_id:UUID
 contract_reference:str=Field(min_length=1,max_length=120)
 disbursement_date:date
 first_due_date:date
 principal_amount:Decimal=Field(gt=0,max_digits=18,decimal_places=2)
 annual_interest_rate:Decimal=Field(ge=0,le=100,max_digits=7,decimal_places=4)
 term_months:int=Field(ge=1,le=360)
 notes:str|None=Field(default=None,max_length=1000)
 @model_validator(mode="after")
 def dates(self):
  if self.first_due_date<self.disbursement_date:raise ValueError("La primera cuota no puede vencer antes del desembolso.")
  return self

class LoanPaymentCreate(BaseModel):
 installment_id:UUID
 payment_voucher_id:UUID
 principal_amount:Decimal=Field(ge=0,max_digits=18,decimal_places=2)
 interest_amount:Decimal=Field(ge=0,max_digits=18,decimal_places=2)
 memo:str|None=Field(default=None,max_length=500)
 @model_validator(mode="after")
 def positive(self):
  if self.principal_amount+self.interest_amount<=0:raise ValueError("El pago debe aplicar capital o intereses.")
  return self

def _write(ctx:AuthContext):
 if ctx.role not in WRITE_ROLES:raise HTTPException(status_code=403,detail="No tienes permisos para modificar obligaciones.")

def _add_month(d:date,n:int)->date:
 index=d.month-1+n
 year=d.year+index//12
 month=index%12+1
 return date(year,month,min(d.day,monthrange(year,month)[1]))

def amortization_schedule(principal:Decimal,annual_rate:Decimal,months:int,first_due:date):
 monthly_rate=(Decimal("1")+annual_rate/Decimal("100"))**(Decimal("1")/Decimal("12"))-Decimal("1")
 if monthly_rate==0:payment=(principal/Decimal(months)).quantize(CENT,rounding=ROUND_HALF_UP)
 else:payment=(principal*monthly_rate/(Decimal(1)-(Decimal(1)+monthly_rate)**(-months))).quantize(CENT,rounding=ROUND_HALF_UP)
 balance=principal
 rows=[]
 for i in range(1,months+1):
  interest=(balance*monthly_rate).quantize(CENT,rounding=ROUND_HALF_UP)
  principal_due=balance if i==months else min(balance,(payment-interest).quantize(CENT,rounding=ROUND_HALF_UP))
  total=(principal_due+interest).quantize(CENT,rounding=ROUND_HALF_UP)
  rows.append({"installment_number":i,"due_date":_add_month(first_due,i-1),"opening_balance":balance,"principal_due":principal_due,"interest_due":interest,"total_due":total})
  balance=(balance-principal_due).quantize(CENT,rounding=ROUND_HALF_UP)
 return payment,rows

def _account_movement(debit:Decimal,credit:Decimal,side:str)->Decimal:
 if side=="DEBIT": return debit-credit
 if side=="CREDIT": return credit-debit
 raise ValueError("side debe ser DEBIT o CREDIT")

def _voucher_balance(db:Session,business_id:UUID,voucher_id:UUID,code:str,side:str):
 row=db.execute(text("""SELECT COALESCE(SUM(l.debit),0) AS debit,COALESCE(SUM(l.credit),0) AS credit
 FROM journal_entry_lines l JOIN journal_entries e ON e.business_id=l.business_id AND e.id=l.journal_entry_id
 JOIN accounting_vouchers v ON v.business_id=e.business_id AND v.id=e.voucher_id
 JOIN chart_of_accounts a ON a.business_id=l.business_id AND a.id=l.account_id
 WHERE l.business_id=:business_id AND v.id=:voucher_id AND v.status='POSTED' AND a.code=:code"""),
 {"business_id":str(business_id),"voucher_id":str(voucher_id),"code":code}).mappings().one()
 return _account_movement(Decimal(row["debit"] or 0),Decimal(row["credit"] or 0),side)

@router.get("",summary="Listar obligaciones financieras")
def list_loans(ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 rows=db.execute(text("""
 SELECT l.id,l.contract_reference,l.lender_third_party_id,p.display_name AS lender_name,l.disbursement_date,
 l.first_due_date,l.principal_amount,l.annual_interest_rate,l.term_months,l.monthly_payment,l.status,
 COALESCE(paid.principal_paid,0) AS principal_paid,
 (SELECT MIN(i.due_date) FROM financial_loan_installments i
  WHERE i.business_id=l.business_id AND i.loan_id=l.id AND (i.principal_due>COALESCE((SELECT SUM(x.principal_amount) FROM loan_payment_applications x
    WHERE x.business_id=i.business_id AND x.installment_id=i.id),0)
   OR i.interest_due>COALESCE((SELECT SUM(x.interest_amount) FROM loan_payment_applications x WHERE x.business_id=i.business_id AND x.installment_id=i.id),0))) AS next_due_date
 FROM financial_loans l JOIN third_parties p ON p.business_id=l.business_id AND p.id=l.lender_third_party_id
 LEFT JOIN (SELECT business_id,loan_id,SUM(principal_amount) AS principal_paid
  FROM loan_payment_applications GROUP BY business_id,loan_id) paid
 ON paid.business_id=l.business_id AND paid.loan_id=l.id
 WHERE l.business_id=:business_id ORDER BY l.disbursement_date DESC
 """),{"business_id":str(ctx.business_id)}).mappings().all()
 return [{**dict(x),"id":str(x["id"]),"lender_third_party_id":str(x["lender_third_party_id"]),
 "disbursement_date":x["disbursement_date"].isoformat(),"first_due_date":x["first_due_date"].isoformat(),
 "principal_amount":str(x["principal_amount"]),"annual_interest_rate":str(x["annual_interest_rate"]),
 "monthly_payment":str(x["monthly_payment"]),"principal_paid":str(x["principal_paid"]),
 "principal_outstanding":str(max(Decimal("0"),Decimal(x["principal_amount"])-Decimal(x["principal_paid"]))),
 "next_due_date":x["next_due_date"].isoformat() if x["next_due_date"] else None} for x in rows]

@router.post("",status_code=status.HTTP_201_CREATED,summary="Registrar obligación y generar tabla de amortización")
def create_loan(payload:LoanCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _write(ctx)
 party=db.execute(text("SELECT id FROM third_parties WHERE id=:id AND business_id=:business_id AND is_active=TRUE"),{"id":str(payload.lender_third_party_id),"business_id":str(ctx.business_id)}).first()
 if not party:raise HTTPException(status_code=404,detail="El prestamista debe ser un tercero activo de esta empresa.")
 voucher=db.execute(text("SELECT id,third_party_id,status FROM accounting_vouchers WHERE id=:id AND business_id=:business_id FOR UPDATE"),{"id":str(payload.disbursement_voucher_id),"business_id":str(ctx.business_id)}).mappings().first()
 if not voucher or voucher["status"]!="POSTED":raise HTTPException(status_code=409,detail="El desembolso debe estar respaldado por un comprobante contabilizado.")
 if str(voucher["third_party_id"])!=str(payload.lender_third_party_id):raise HTTPException(status_code=422,detail="El tercero del desembolso debe coincidir con el prestamista.")
 liability=_voucher_balance(db,ctx.business_id,payload.disbursement_voucher_id,"2201","CREDIT")
 cash=_voucher_balance(db,ctx.business_id,payload.disbursement_voucher_id,"1102","DEBIT")+_voucher_balance(db,ctx.business_id,payload.disbursement_voucher_id,"1101","DEBIT")
 if liability!=payload.principal_amount or cash!=payload.principal_amount:raise HTTPException(status_code=422,detail="El comprobante debe reflejar exactamente el desembolso: débito a caja/bancos y crédito a obligaciones financieras por el principal.")
 entry=db.execute(text("SELECT entry_date FROM journal_entries WHERE business_id=:business_id AND voucher_id=:voucher_id"),{"business_id":str(ctx.business_id),"voucher_id":str(payload.disbursement_voucher_id)}).scalar_one()
 if entry!=payload.disbursement_date:raise HTTPException(status_code=422,detail="La fecha de desembolso debe coincidir con la fecha del comprobante.")
 payment,schedule=amortization_schedule(payload.principal_amount,payload.annual_interest_rate,payload.term_months,payload.first_due_date)
 try:
  loan_id=db.execute(text("""INSERT INTO financial_loans(business_id,lender_third_party_id,disbursement_voucher_id,contract_reference,
  disbursement_date,first_due_date,principal_amount,annual_interest_rate,term_months,monthly_payment,notes)
  VALUES(:business_id,:party,:voucher,:reference,:disbursement,:first_due,:principal,:rate,:months,:payment,:notes) RETURNING id"""),
  {"business_id":str(ctx.business_id),"party":str(payload.lender_third_party_id),"voucher":str(payload.disbursement_voucher_id),"reference":payload.contract_reference.strip(),"disbursement":payload.disbursement_date,"first_due":payload.first_due_date,"principal":payload.principal_amount,"rate":payload.annual_interest_rate,"months":payload.term_months,"payment":payment,"notes":payload.notes}).scalar_one()
  for row in schedule:
   db.execute(text("""INSERT INTO financial_loan_installments(business_id,loan_id,installment_number,due_date,opening_balance,principal_due,interest_due,total_due)
   VALUES(:business_id,:loan,:number,:due,:opening,:principal,:interest,:total)"""),
   {"business_id":str(ctx.business_id),"loan":str(loan_id),
    "number":row["installment_number"],"due":row["due_date"],
    "opening":row["opening_balance"],"principal":row["principal_due"],
    "interest":row["interest_due"],"total":row["total_due"]})
  db.commit()
 except Exception as exc:
  logger.exception("No fue posible registrar la obligación financiera", extra={"business_id":str(ctx.business_id)})
  db.rollback();raise HTTPException(status_code=409,detail="No fue posible registrar la obligación; verifica si el comprobante ya respalda otro préstamo.") from exc
 return {"id":str(loan_id),"monthly_payment":str(payment),"installments_created":len(schedule),"message":"Obligación registrada y tabla de amortización generada."}


def _year_later(value:date)->date:
 try:
  return value.replace(year=value.year+1)
 except ValueError:
  return value.replace(year=value.year+1,day=28)

def current_principal_portion(installments:list[dict],as_of_date:date)->Decimal:
 cutoff=_year_later(as_of_date)
 total=Decimal("0.00")
 for row in installments:
  due=row["due_date"]
  if due<=cutoff:
   pending=max(Decimal("0.00"),Decimal(row["principal_due"])-Decimal(row["principal_paid"]))
   total+=pending
 return total.quantize(CENT,rounding=ROUND_HALF_UP)

def _current_portion_total(db:Session,business_id:UUID,as_of_date:date)->Decimal:
 cutoff=_year_later(as_of_date)
 rows=db.execute(text("""
 SELECT i.principal_due,COALESCE(SUM(a.principal_amount),0) AS principal_paid
 FROM financial_loans l
 JOIN financial_loan_installments i ON i.business_id=l.business_id AND i.loan_id=l.id
 LEFT JOIN loan_payment_applications a ON a.business_id=i.business_id AND a.installment_id=i.id
 WHERE l.business_id=:business_id AND l.status='ACTIVE' AND i.due_date<=:cutoff
 GROUP BY i.id,i.principal_due
 """),{"business_id":str(business_id),"cutoff":cutoff}).mappings().all()
 return sum((max(Decimal("0.00"),Decimal(row["principal_due"])-Decimal(row["principal_paid"])) for row in rows),Decimal("0.00")).quantize(CENT,rounding=ROUND_HALF_UP)


def _reclassification_draft_blocks(existing_status:str|None)->bool:
 return existing_status=="DRAFT"


def _ledger_account_balance(db:Session,business_id:UUID,code:str,as_of_date:date)->Decimal:
 value=db.execute(text("""
 SELECT COALESCE(SUM(l.credit-l.debit),0)
 FROM journal_entry_lines l
 JOIN journal_entries e ON e.business_id=l.business_id AND e.id=l.journal_entry_id
 JOIN accounting_vouchers v ON v.business_id=e.business_id AND v.id=e.voucher_id
 JOIN chart_of_accounts a ON a.business_id=l.business_id AND a.id=l.account_id
 WHERE l.business_id=:business_id AND a.code=:code
   AND e.entry_date<=:as_of_date AND v.status IN ('POSTED','REVERSED')
 """),{"business_id":str(business_id),"code":code,"as_of_date":as_of_date}).scalar_one()
 return Decimal(value or 0).quantize(CENT,rounding=ROUND_HALF_UP)


@router.get("/current-portion",summary="Calcular y conciliar porción corriente de obligaciones financieras")
def current_portion(as_of_date:date,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 cutoff=_year_later(as_of_date)
 rows=db.execute(text("""
 SELECT l.id,l.contract_reference,l.status,l.principal_amount,
        i.id AS installment_id,i.installment_number,i.due_date,i.principal_due,
        COALESCE(SUM(a.principal_amount),0) AS principal_paid
 FROM financial_loans l
 JOIN financial_loan_installments i ON i.business_id=l.business_id AND i.loan_id=l.id
 LEFT JOIN loan_payment_applications a ON a.business_id=i.business_id AND a.installment_id=i.id
 WHERE l.business_id=:business_id AND l.status='ACTIVE' AND i.due_date<=:cutoff
 GROUP BY l.id,l.contract_reference,l.status,l.principal_amount,i.id,i.installment_number,i.due_date,i.principal_due
 ORDER BY l.contract_reference,i.due_date,i.installment_number
 """),{"business_id":str(ctx.business_id),"cutoff":cutoff}).mappings().all()
 loans={}
 total=Decimal("0.00")
 for row in rows:
  pending=max(Decimal("0.00"),Decimal(row["principal_due"])-Decimal(row["principal_paid"]))
  if pending==0: continue
  key=str(row["id"])
  item=loans.setdefault(key,{"loan_id":key,"contract_reference":row["contract_reference"],"installments":[],"current_principal":Decimal("0.00")})
  item["current_principal"]+=pending
  item["installments"].append({"installment_number":row["installment_number"],"due_date":row["due_date"].isoformat(),"principal_due":str(row["principal_due"]),"principal_paid":str(row["principal_paid"]),"principal_pending":str(pending)})
  total+=pending
 total=total.quantize(CENT,rounding=ROUND_HALF_UP)
 ledger_current=_ledger_account_balance(db,ctx.business_id,"2103",as_of_date)
 pending_reclassification=(total-ledger_current).quantize(CENT,rounding=ROUND_HALF_UP)
 return {"as_of_date":as_of_date.isoformat(),"window_end":cutoff.isoformat(),"currency":"COP","method":"UNPAID_PRINCIPAL_DUE_ON_OR_BEFORE_NEXT_12_MONTHS","current_principal_total":str(total),"ledger_current_portion":str(ledger_current),"pending_reclassification":str(pending_reclassification),"ledger_reclassification_posted":pending_reclassification==0,"loans":[{**item,"current_principal":str(item["current_principal"].quantize(CENT))} for item in loans.values()],"note":"La porción corriente se calcula sobre capital pendiente con vencimiento hasta los próximos 12 meses, incluidos vencimientos vencidos. El saldo contable se contrasta contra la cuenta 2103; el endpoint GET no crea movimientos."}


@router.post("/current-portion/reclassify",status_code=status.HTTP_201_CREATED,summary="Preparar comprobante borrador de reclasificación de deuda")
def prepare_current_portion_reclassification(as_of_date:date,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _write(ctx)
 if as_of_date>date.today():
  raise HTTPException(status_code=422,detail="La reclasificación no puede prepararse con fecha futura.")
 total=_current_portion_total(db,ctx.business_id,as_of_date)
 current_balance=_ledger_account_balance(db,ctx.business_id,"2103",as_of_date)
 delta=(total-current_balance).quantize(CENT,rounding=ROUND_HALF_UP)
 if delta==0:
  return {"status":"NO_CHANGE","current_principal_total":str(total),"ledger_current_portion":str(current_balance),"message":"La porción corriente ya coincide con el saldo contable de la cuenta 2103."}

 period=db.execute(text("""
 SELECT id,status FROM accounting_periods
 WHERE business_id=:business_id AND period_year=:year AND period_month=:month
 FOR UPDATE
 """),{"business_id":str(ctx.business_id),"year":as_of_date.year,"month":as_of_date.month}).mappings().first()
 if not period or period["status"] not in {"OPEN","REOPENED"}:
  raise HTTPException(status_code=409,detail="Se requiere un período contable abierto para preparar la reclasificación.")
 accounts=db.execute(text("""
 SELECT code,id FROM chart_of_accounts
 WHERE business_id=:business_id AND code IN ('2201','2103') AND is_active=TRUE AND is_postable=TRUE
 """),{"business_id":str(ctx.business_id)}).mappings().all()
 account_ids={row["code"]:row["id"] for row in accounts}
 if set(account_ids)!={"2201","2103"}:
  raise HTTPException(status_code=409,detail="Faltan las cuentas imputables 2201 y 2103 para reclasificar la deuda.")
 long_term_balance=_ledger_account_balance(db,ctx.business_id,"2201",as_of_date)
 if delta>0 and long_term_balance<delta:
  raise HTTPException(status_code=409,detail="La cuenta 2201 no tiene saldo suficiente para trasladar la porción corriente calculada.")
 if delta<0 and current_balance<abs(delta):
  raise HTTPException(status_code=409,detail="La cuenta 2103 no tiene saldo suficiente para revertir la reclasificación anterior.")

 event_id=f"CURRENT_PORTION:{ctx.business_id}:{as_of_date.isoformat()}:{delta}"
 db.execute(text("SELECT pg_advisory_xact_lock(hashtext('aquaconta_voucher_number'),hashtext(:business_id))"),{"business_id":str(ctx.business_id)})
 existing=db.execute(text("""
 SELECT id,voucher_number,status FROM accounting_vouchers
 WHERE business_id=:business_id AND source_system='AQUACONTA' AND source_event_id=:event_id
 """),{"business_id":str(ctx.business_id),"event_id":event_id}).mappings().first()
 if existing:
  return {"status":"EXISTS","voucher_id":str(existing["id"]),"voucher_number":existing["voucher_number"],"voucher_status":existing["status"],"amount":str(abs(delta)),"message":"Ya existe el comprobante de esta reclasificación; no se creó otro."}
 # A changed ledger balance can produce a different delta for the same date.
 # Never leave two competing drafts that an operator could both post.
 date_prefix=f"CURRENT_PORTION:{ctx.business_id}:{as_of_date.isoformat()}:"
 pending=db.execute(text("""
 SELECT id,voucher_number,status FROM accounting_vouchers
 WHERE business_id=:business_id AND source_system='AQUACONTA'
   AND source_event_id LIKE :event_prefix AND status='DRAFT'
 ORDER BY created_at DESC LIMIT 1
 """),{"business_id":str(ctx.business_id),"event_prefix":date_prefix+"%"}).mappings().first()
 if pending and _reclassification_draft_blocks(pending["status"]):
  return {"status":"PENDING_REVIEW","voucher_id":str(pending["id"]),
   "voucher_number":pending["voucher_number"],"voucher_status":"DRAFT",
   "message":"Ya existe una reclasificación borrador para esta fecha. Revísala o resuélvela antes de preparar otra."}

 last_number=db.execute(text("SELECT COALESCE(MAX(voucher_number),0) FROM accounting_vouchers WHERE business_id=:business_id"),{"business_id":str(ctx.business_id)}).scalar_one()
 voucher_id=uuid4()
 entry_id=uuid4()
 voucher_number=int(last_number)+1
 description=f"Reclasificación porción corriente de deuda al {as_of_date.isoformat()}"
 db.execute(text("""
 INSERT INTO accounting_vouchers
 (id,business_id,voucher_number,voucher_type,description,status,source_system,source_event_id)
 VALUES (:id,:business_id,:number,'ADJUSTMENT',:description,'DRAFT','AQUACONTA',:event_id)
 """),{"id":str(voucher_id),"business_id":str(ctx.business_id),"number":voucher_number,"description":description,"event_id":event_id})
 db.execute(text("""
 INSERT INTO journal_entries(business_id,id,voucher_id,accounting_period_id,entry_date,description)
 VALUES (:business_id,:id,:voucher_id,:period_id,:entry_date,:description)
 """),{"business_id":str(ctx.business_id),"id":str(entry_id),"voucher_id":str(voucher_id),"period_id":str(period["id"]),"entry_date":as_of_date,"description":description})
 if delta>0:
  debit_code,credit_code="2201","2103"
 else:
  debit_code,credit_code="2103","2201"
 amount=abs(delta)
 db.execute(text("""
 INSERT INTO journal_entry_lines(business_id,journal_entry_id,line_number,account_id,memo,debit,credit)
 VALUES (:business_id,:entry_id,1,:debit_account,:memo,:amount,0),
        (:business_id,:entry_id,2,:credit_account,:memo,0,:amount)
 """),{"business_id":str(ctx.business_id),"entry_id":str(entry_id),"debit_account":str(account_ids[debit_code]),"credit_account":str(account_ids[credit_code]),"memo":"Reclasificación de capital entre pasivo corriente y no corriente","amount":amount})
 db.commit()
 return {"status":"DRAFT_CREATED","voucher_id":str(voucher_id),"voucher_number":voucher_number,"voucher_status":"DRAFT","amount":str(amount),"debit_account":debit_code,"credit_account":credit_code,"message":"Comprobante borrador creado. Revísalo y contabilízalo desde Comprobantes para aplicar la reclasificación."}


@router.get("/{loan_id}",summary="Consultar saldo y tabla de amortización")
def get_loan(loan_id:UUID,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 loan=db.execute(text("""SELECT l.*,p.display_name AS lender_name FROM financial_loans l JOIN third_parties p
 ON p.business_id=l.business_id AND p.id=l.lender_third_party_id WHERE l.id=:id AND l.business_id=:business_id"""),
 {"id":str(loan_id),"business_id":str(ctx.business_id)}).mappings().first()
 if not loan:raise HTTPException(status_code=404,detail="No se encontró la obligación.")
 rows=db.execute(text("""SELECT i.id,i.installment_number,i.due_date,i.opening_balance,i.principal_due,i.interest_due,i.total_due,
 COALESCE(SUM(a.principal_amount),0) AS principal_paid,COALESCE(SUM(a.interest_amount),0) AS interest_paid
 FROM financial_loan_installments i LEFT JOIN loan_payment_applications a
 ON a.business_id=i.business_id AND a.installment_id=i.id
 WHERE i.business_id=:business_id AND i.loan_id=:loan_id
 GROUP BY i.id ORDER BY i.installment_number"""),{"business_id":str(ctx.business_id),"loan_id":str(loan_id)}).mappings().all()
 installments=[]
 for x in rows:
  pp=Decimal(x["principal_paid"]);ip=Decimal(x["interest_paid"]);pd=Decimal(x["principal_due"]);it=Decimal(x["interest_due"])
  installments.append({"id":str(x["id"]),"installment_number":x["installment_number"],"due_date":x["due_date"].isoformat(),"opening_balance":str(x["opening_balance"]),"principal_due":str(pd),"interest_due":str(it),"total_due":str(x["total_due"]),"principal_paid":str(pp),"interest_paid":str(ip),"principal_pending":str(max(Decimal("0"),pd-pp)),"interest_pending":str(max(Decimal("0"),it-ip)),"status":"PAID" if pp>=pd and ip>=it else "PENDING"})
 principal_paid=sum((Decimal(x["principal_paid"]) for x in installments),Decimal("0"))
 return {"loan":{"id":str(loan["id"]),"lender_name":loan["lender_name"],"lender_third_party_id":str(loan["lender_third_party_id"]),"contract_reference":loan["contract_reference"],"disbursement_date":loan["disbursement_date"].isoformat(),"principal_amount":str(loan["principal_amount"]),"annual_interest_rate":str(loan["annual_interest_rate"]),"term_months":loan["term_months"],"monthly_payment":str(loan["monthly_payment"]),"status":loan["status"]},"principal_paid":str(principal_paid),"principal_outstanding":str(max(Decimal("0"),Decimal(loan["principal_amount"])-principal_paid)),"installments":installments}

@router.post("/{loan_id}/payments",status_code=status.HTTP_201_CREATED,summary="Aplicar pago de capital e intereses")
def apply_loan_payment(loan_id:UUID,payload:LoanPaymentCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _write(ctx)
 loan=db.execute(text("SELECT * FROM financial_loans WHERE id=:id AND business_id=:business_id FOR UPDATE"),{"id":str(loan_id),"business_id":str(ctx.business_id)}).mappings().first()
 if not loan:raise HTTPException(status_code=404,detail="No se encontró la obligación.")
 if loan["status"]!="ACTIVE":raise HTTPException(status_code=409,detail="La obligación no está activa.")
 installment=db.execute(text("SELECT * FROM financial_loan_installments WHERE id=:id AND business_id=:business_id AND loan_id=:loan_id FOR UPDATE"),{"id":str(payload.installment_id),"business_id":str(ctx.business_id),"loan_id":str(loan_id)}).mappings().first()
 if not installment:raise HTTPException(status_code=404,detail="La cuota no pertenece a esta obligación.")
 voucher=db.execute(text("SELECT id,third_party_id,status,voucher_type FROM accounting_vouchers WHERE id=:id AND business_id=:business_id FOR UPDATE"),{"id":str(payload.payment_voucher_id),"business_id":str(ctx.business_id)}).mappings().first()
 if not voucher or voucher["status"]!="POSTED" or voucher["voucher_type"]!="PAYMENT":raise HTTPException(status_code=409,detail="El pago debe estar respaldado por un comprobante de egreso contabilizado.")
 if str(voucher["third_party_id"])!=str(loan["lender_third_party_id"]):raise HTTPException(status_code=422,detail="El tercero del pago debe coincidir con el prestamista.")
 already_applied=db.execute(text("SELECT 1 FROM loan_payment_applications WHERE business_id=:business_id AND payment_voucher_id=:voucher_id LIMIT 1"),{"business_id":str(ctx.business_id),"voucher_id":str(payload.payment_voucher_id)}).first()
 if already_applied:raise HTTPException(status_code=409,detail="El comprobante de egreso ya fue aplicado a una cuota y no puede reutilizarse.")
 sums=db.execute(text("""SELECT COALESCE(SUM(principal_amount),0),COALESCE(SUM(interest_amount),0) FROM loan_payment_applications
 WHERE business_id=:business_id AND installment_id=:installment_id"""),{"business_id":str(ctx.business_id),"installment_id":str(payload.installment_id)}).one()
 if payload.principal_amount>Decimal(installment["principal_due"])-Decimal(sums[0]):raise HTTPException(status_code=409,detail="El pago supera el capital pendiente de la cuota.")
 if payload.interest_amount>Decimal(installment["interest_due"])-Decimal(sums[1]):raise HTTPException(status_code=409,detail="El pago supera los intereses pendientes de la cuota.")
 if _voucher_balance(db,ctx.business_id,payload.payment_voucher_id,"2201","DEBIT")+_voucher_balance(db,ctx.business_id,payload.payment_voucher_id,"2103","DEBIT")!=payload.principal_amount:raise HTTPException(status_code=422,detail="El débito a obligaciones financieras corrientes y no corrientes (2103/2201) debe coincidir exactamente con el capital aplicado.")
 if _voucher_balance(db,ctx.business_id,payload.payment_voucher_id,"5301","DEBIT")!=payload.interest_amount:raise HTTPException(status_code=422,detail="El débito a gastos financieros (5301) debe coincidir exactamente con los intereses aplicados.")
 if _voucher_balance(db,ctx.business_id,payload.payment_voucher_id,"1102","CREDIT")+_voucher_balance(db,ctx.business_id,payload.payment_voucher_id,"1101","CREDIT")!=payload.principal_amount+payload.interest_amount:raise HTTPException(status_code=422,detail="La salida de caja/bancos debe coincidir exactamente con el capital más los intereses aplicados.")
 try:
  db.execute(text("""INSERT INTO loan_payment_applications(business_id,loan_id,installment_id,payment_voucher_id,principal_amount,interest_amount,memo)
  VALUES(:business_id,:loan,:installment,:voucher,:principal,:interest,:memo)"""),
  {"business_id":str(ctx.business_id),"loan":str(loan_id),"installment":str(payload.installment_id),"voucher":str(payload.payment_voucher_id),"principal":payload.principal_amount,"interest":payload.interest_amount,"memo":payload.memo})
  remaining=db.execute(text("""SELECT
  (SELECT COALESCE(SUM(principal_due),0) FROM financial_loan_installments WHERE business_id=:business_id AND loan_id=:loan_id)
  -(SELECT COALESCE(SUM(principal_amount),0) FROM loan_payment_applications WHERE business_id=:business_id AND loan_id=:loan_id)"""),
  {"business_id":str(ctx.business_id),"loan_id":str(loan_id)}).scalar_one()
  interest_remaining=db.execute(text("""SELECT
  (SELECT COALESCE(SUM(interest_due),0) FROM financial_loan_installments WHERE business_id=:business_id AND loan_id=:loan_id)
  -(SELECT COALESCE(SUM(interest_amount),0) FROM loan_payment_applications WHERE business_id=:business_id AND loan_id=:loan_id)"""),
  {"business_id":str(ctx.business_id),"loan_id":str(loan_id)}).scalar_one()
  if Decimal(remaining)<=0 and Decimal(interest_remaining)<=0:db.execute(text("UPDATE financial_loans SET status='PAID' WHERE id=:id AND business_id=:business_id"),{"id":str(loan_id),"business_id":str(ctx.business_id)})
  db.commit()
 except Exception as exc:
  db.rollback();raise HTTPException(status_code=409,detail="No fue posible aplicar el pago; revisa que el comprobante no esté usado en otra aplicación.") from exc
 return {"status":"APPLIED","message":"Pago aplicado a la cuota y vinculado al comprobante contable."}
