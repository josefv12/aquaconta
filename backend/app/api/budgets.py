from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException,status
from pydantic import BaseModel,Field,model_validator
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.api.deps import AuthContext,get_auth_context
from app.db.session import get_db

router=APIRouter(prefix="/budgets",tags=["Presupuestos"])
WRITE_ROLES={"OWNER","ADMIN","ACCOUNTANT"}

class BudgetCreate(BaseModel):
 name:str=Field(min_length=3,max_length=180)
 period_start:date
 period_end:date
 notes:str|None=Field(default=None,max_length=1000)
 @model_validator(mode="after")
 def valid_period(self):
  if self.period_end<self.period_start:raise ValueError("La fecha final no puede ser anterior a la inicial.")
  return self

class BudgetLineCreate(BaseModel):
 account_id:UUID
 production_cycle_id:UUID|None=None
 planned_amount:Decimal=Field(gt=0,max_digits=18,decimal_places=2)
 notes:str|None=Field(default=None,max_length=500)

class BudgetStatusUpdate(BaseModel):
 status:Literal["ACTIVE","CLOSED"]

def budget_variance(planned:Decimal,actual:Decimal,account_type:str)->Decimal:
 return actual-planned if account_type=="REVENUE" else planned-actual

def budget_periods_overlap(start_a:date,end_a:date,start_b:date,end_b:date)->bool:
 return start_a<=end_b and start_b<=end_a

def budget_scopes_overlap(cycle_a:UUID|None,cycle_b:UUID|None)->bool:
 return cycle_a is None or cycle_b is None or cycle_a==cycle_b

def find_active_budget_conflict(candidate_lines:list[dict],active_lines:list[dict],period_start:date,period_end:date)->dict|None:
 for candidate in candidate_lines:
  for active in active_lines:
   if candidate["account_id"]!=active["account_id"]:
    continue
   if not budget_scopes_overlap(candidate["production_cycle_id"],active["production_cycle_id"]):
    continue
   if budget_periods_overlap(period_start,period_end,active["period_start"],active["period_end"]):
    return active
 return None

def _write(ctx:AuthContext):
 if ctx.role not in WRITE_ROLES:raise HTTPException(status_code=403,detail="No tienes permisos para modificar presupuestos.")

def _budget(db:Session,business_id:UUID,budget_id:UUID,lock:bool=False):
 row=db.execute(text("SELECT * FROM financial_budgets WHERE id=:id AND business_id=:business_id"+(" FOR UPDATE" if lock else "")),{"id":str(budget_id),"business_id":str(business_id)}).mappings().first()
 if not row:raise HTTPException(status_code=404,detail="No se encontró el presupuesto.")
 return row

@router.get("",summary="Listar presupuestos")
def list_budgets(ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 rows=db.execute(text("""
 SELECT b.id,b.name,b.period_start,b.period_end,b.status,b.notes,b.created_at,
 COUNT(l.id)::int AS line_count,COALESCE(SUM(l.planned_amount),0) AS planned_total
 FROM financial_budgets b LEFT JOIN financial_budget_lines l
 ON l.business_id=b.business_id AND l.budget_id=b.id
 WHERE b.business_id=:business_id GROUP BY b.id ORDER BY b.period_start DESC,b.created_at DESC
 """),{"business_id":str(ctx.business_id)}).mappings().all()
 return [{**dict(x),"id":str(x["id"]),"period_start":x["period_start"].isoformat(),"period_end":x["period_end"].isoformat(),"planned_total":str(x["planned_total"])} for x in rows]

@router.post("",status_code=status.HTTP_201_CREATED,summary="Crear presupuesto")
def create_budget(payload:BudgetCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _write(ctx)
 row=db.execute(text("""INSERT INTO financial_budgets(business_id,name,period_start,period_end,notes)
 VALUES(:business_id,:name,:start,:end,:notes) RETURNING id"""),
 {"business_id":str(ctx.business_id),"name":payload.name.strip(),"start":payload.period_start,"end":payload.period_end,"notes":payload.notes}).scalar_one()
 db.commit()
 return {"id":str(row),"status":"DRAFT","message":"Presupuesto creado en borrador."}

@router.get("/{budget_id}",summary="Consultar presupuesto y ejecución real")
def get_budget(budget_id:UUID,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 b=_budget(db,ctx.business_id,budget_id)
 rows=db.execute(text("""
 SELECT l.id,l.account_id,a.code AS account_code,a.name AS account_name,a.account_type,
 l.production_cycle_id,c.cycle_code,l.planned_amount,l.notes,
 COALESCE((SELECT SUM(jl.debit-jl.credit)
  FROM journal_entry_lines jl JOIN journal_entries je ON je.business_id=jl.business_id AND je.id=jl.journal_entry_id
  JOIN accounting_vouchers v ON v.business_id=je.business_id AND v.id=je.voucher_id
  WHERE jl.business_id=l.business_id AND jl.account_id=l.account_id
   AND (l.production_cycle_id IS NULL OR jl.production_cycle_id=l.production_cycle_id)
   AND je.entry_date BETWEEN :start AND :end AND v.status IN ('POSTED','REVERSED')),0) AS actual_signed
 FROM financial_budget_lines l JOIN chart_of_accounts a ON a.business_id=l.business_id AND a.id=l.account_id
 LEFT JOIN production_cycles_mirror c ON c.business_id=l.business_id AND c.id=l.production_cycle_id
 WHERE l.business_id=:business_id AND l.budget_id=:budget_id ORDER BY a.code,c.cycle_code NULLS FIRST
 """),{"business_id":str(ctx.business_id),"budget_id":str(budget_id),"start":b["period_start"],"end":b["period_end"]}).mappings().all()
 items=[]
 for x in rows:
  # Expenses/costs use debit-positive; revenue uses credit-positive.
  actual=Decimal(x["actual_signed"])
  if x["account_type"] in {"REVENUE","LIABILITY","EQUITY"}:actual=-actual
  planned=Decimal(x["planned_amount"])
  items.append({"id":str(x["id"]),"account_id":str(x["account_id"]),"account_code":x["account_code"],"account_name":x["account_name"],"account_type":x["account_type"],"production_cycle_id":str(x["production_cycle_id"]) if x["production_cycle_id"] else None,"cycle_code":x["cycle_code"],"planned_amount":str(planned),"actual_amount":str(actual),"variance":str(budget_variance(planned,actual,x["account_type"])),"execution_percent":str((actual/planned*100).quantize(Decimal("0.01"))),"notes":x["notes"]})
 return {"budget":{"id":str(b["id"]),"name":b["name"],"period_start":b["period_start"].isoformat(),"period_end":b["period_end"].isoformat(),"status":b["status"],"notes":b["notes"]},"lines":items,"planned_total":str(sum((Decimal(x["planned_amount"]) for x in items),Decimal("0.00"))),"actual_total":str(sum((Decimal(x["actual_amount"]) for x in items),Decimal("0.00"))),"variance_total":str(sum((Decimal(x["variance"]) for x in items),Decimal("0.00")))}

@router.post("/{budget_id}/lines",status_code=status.HTTP_201_CREATED,summary="Agregar rubro a presupuesto")
def add_budget_line(budget_id:UUID,payload:BudgetLineCreate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _write(ctx);b=_budget(db,ctx.business_id,budget_id,lock=True)
 if b["status"]!="DRAFT":raise HTTPException(status_code=409,detail="Solo se pueden modificar presupuestos en borrador. Crea una nueva versión para ajustar un presupuesto activo o cerrado.")
 account=db.execute(text("""SELECT id,account_type FROM chart_of_accounts WHERE id=:id AND business_id=:business_id AND is_active=TRUE AND is_postable=TRUE"""),{"id":str(payload.account_id),"business_id":str(ctx.business_id)}).mappings().first()
 if not account or account["account_type"] not in {"REVENUE","EXPENSE","PRODUCTION_COST","COST_OF_SALES"}:raise HTTPException(status_code=422,detail="El rubro debe ser una cuenta activa de ingresos, gastos o costos.")
 overlap=db.execute(text("""SELECT id FROM financial_budget_lines
  WHERE business_id=:business_id AND budget_id=:budget_id AND account_id=:account_id
  AND (production_cycle_id IS NULL OR CAST(:cycle AS UUID) IS NULL OR production_cycle_id=CAST(:cycle AS UUID)) LIMIT 1"""),
  {"business_id":str(ctx.business_id),"budget_id":str(budget_id),"account_id":str(payload.account_id),
   "cycle":str(payload.production_cycle_id) if payload.production_cycle_id else None}).first()
 if overlap:raise HTTPException(status_code=409,detail="Ya existe un rubro para esa cuenta en el mismo alcance general o ciclo; evita duplicar la ejecución.")
 if payload.production_cycle_id:
  cycle=db.execute(text("SELECT id FROM production_cycles_mirror WHERE id=:id AND business_id=:business_id"),{"id":str(payload.production_cycle_id),"business_id":str(ctx.business_id)}).first()
  if not cycle:raise HTTPException(status_code=422,detail="El ciclo productivo no pertenece a esta empresa.")
 try:
  row=db.execute(text("""INSERT INTO financial_budget_lines(business_id,budget_id,account_id,production_cycle_id,planned_amount,notes)
  VALUES(:business_id,:budget_id,:account_id,:cycle,:amount,:notes) RETURNING id"""),
  {"business_id":str(ctx.business_id),"budget_id":str(budget_id),"account_id":str(payload.account_id),"cycle":str(payload.production_cycle_id) if payload.production_cycle_id else None,"amount":payload.planned_amount,"notes":payload.notes}).scalar_one()
  db.commit()
 except Exception as exc:
  db.rollback();raise HTTPException(status_code=409,detail="El rubro ya existe o incumple una restricción de integridad.") from exc
 return {"id":str(row),"message":"Rubro presupuestal agregado."}

@router.patch("/{budget_id}/status",summary="Activar o cerrar presupuesto")
def update_budget_status(budget_id:UUID,payload:BudgetStatusUpdate,ctx:AuthContext=Depends(get_auth_context),db:Session=Depends(get_db)):
 _write(ctx);b=_budget(db,ctx.business_id,budget_id,lock=True)
 if payload.status=="ACTIVE":
  count=db.execute(text("SELECT COUNT(*) FROM financial_budget_lines WHERE business_id=:business_id AND budget_id=:id"),{"business_id":str(ctx.business_id),"id":str(budget_id)}).scalar_one()
  if not count:raise HTTPException(status_code=409,detail="Agrega al menos un rubro antes de activar el presupuesto.")
  if b["status"]=="CLOSED":raise HTTPException(status_code=409,detail="Un presupuesto cerrado no se puede reactivar.")
  # Serialize activations per business so two concurrent requests cannot both
  # pass the overlap check and create active budgets for the same account/scope.
  db.execute(
   text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key,0))"),
   {"lock_key":f"aquaconta-budget-activation:{ctx.business_id}"},
  )
  candidate_lines=db.execute(text("""
   SELECT account_id,production_cycle_id FROM financial_budget_lines
   WHERE business_id=:business_id AND budget_id=:budget_id
  """),{"business_id":str(ctx.business_id),"budget_id":str(budget_id)}).mappings().all()
  active_lines=db.execute(text("""
   SELECT b.id AS budget_id,b.name,b.period_start,b.period_end,l.account_id,l.production_cycle_id
   FROM financial_budgets b
   JOIN financial_budget_lines l ON l.business_id=b.business_id AND l.budget_id=b.id
   WHERE b.business_id=:business_id AND b.status='ACTIVE' AND b.id<>:budget_id
  """),{"business_id":str(ctx.business_id),"budget_id":str(budget_id)}).mappings().all()
  conflict=find_active_budget_conflict(candidate_lines,active_lines,b["period_start"],b["period_end"])
  if conflict:
   raise HTTPException(
    status_code=409,
    detail=f"El presupuesto se cruza con el presupuesto activo '{conflict['name']}' para una cuenta y alcance que ya tienen cobertura en ese período.",
   )
 if payload.status=="CLOSED" and b["status"]!="ACTIVE":raise HTTPException(status_code=409,detail="Solo se pueden cerrar presupuestos activos.")
 db.execute(text("UPDATE financial_budgets SET status=:status WHERE id=:id AND business_id=:business_id"),{"status":payload.status,"id":str(budget_id),"business_id":str(ctx.business_id)})
 db.commit()
 return {"id":str(budget_id),"status":payload.status}
