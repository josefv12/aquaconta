from uuid import UUID
from sqlalchemy.orm import Session
from app.models.accounting import ChartOfAccount

# Catálogo inicial interno; puede ampliarse sin alterar cuentas que ya tengan movimientos.
PARENTS = [
    ("1", "Activos", "ASSET", "D"),
    ("2", "Pasivos", "LIABILITY", "C"),
    ("3", "Patrimonio", "EQUITY", "C"),
    ("4", "Ingresos", "REVENUE", "C"),
    ("5", "Gastos", "EXPENSE", "D"),
    ("6", "Costos de producción", "PRODUCTION_COST", "D"),
    ("7", "Costo de ventas", "COST_OF_SALES", "D"),
]
CHILDREN = [
    ("1101", "Caja", "ASSET", "D", "1"),
    ("1102", "Bancos", "ASSET", "D", "1"),
    ("1201", "Cuentas por cobrar a clientes", "ASSET", "D", "1"),
    ("1301", "Inventario de alimento", "ASSET", "D", "1"),
    ("1302", "Inventario de insumos Biofloc", "ASSET", "D", "1"),
    ("1303", "Inventario de alevinos", "ASSET", "D", "1"),
    ("1304", "Producción en proceso (WIP)", "ASSET", "D", "1"),
    ("1305", "Inventario de tilapia terminada", "ASSET", "D", "1"),
    ("1501", "Equipos e instalaciones", "ASSET", "D", "1"),
    ("1591", "Depreciación acumulada", "ASSET", "C", "1"),
    ("2101", "Cuentas por pagar a proveedores", "LIABILITY", "C", "2"),
    ("2102", "Servicios y gastos por pagar", "LIABILITY", "C", "2"),
    ("2201", "Obligaciones financieras", "LIABILITY", "C", "2"),
    ("2103", "Obligaciones financieras corrientes", "LIABILITY", "C", "2"),
    ("3101", "Aportes del propietario", "EQUITY", "C", "3"),
    ("3201", "Resultados acumulados", "EQUITY", "C", "3"),
    ("3301", "Resultado del ejercicio", "EQUITY", "C", "3"),
    ("3401", "Retiros del propietario", "EQUITY", "D", "3"),
    ("4101", "Ventas de tilapia", "REVENUE", "C", "4"),
    ("4201", "Otros ingresos", "REVENUE", "C", "4"),
    ("5101", "Gastos administrativos", "EXPENSE", "D", "5"),
    ("5201", "Gastos generales de operación", "EXPENSE", "D", "5"),
    ("5301", "Gastos financieros", "EXPENSE", "D", "5"),
    ("5401", "Depreciación administrativa", "EXPENSE", "D", "5"),
    ("6101", "Alimentación", "PRODUCTION_COST", "D", "6"),
    ("6102", "Alevinos", "PRODUCTION_COST", "D", "6"),
    ("6103", "Melaza", "PRODUCTION_COST", "D", "6"),
    ("6104", "Bicarbonato", "PRODUCTION_COST", "D", "6"),
    ("6105", "Probióticos", "PRODUCTION_COST", "D", "6"),
    ("6106", "Sal marina", "PRODUCTION_COST", "D", "6"),
    ("6107", "Mano de obra productiva", "PRODUCTION_COST", "D", "6"),
    ("6108", "Servicios de producción", "PRODUCTION_COST", "D", "6"),
    ("6109", "Mantenimiento productivo", "PRODUCTION_COST", "D", "6"),
    ("6110", "Depreciación productiva", "PRODUCTION_COST", "D", "6"),
    ("6199", "Otros costos de producción", "PRODUCTION_COST", "D", "6"),
    ("7101", "Costo de tilapia vendida", "COST_OF_SALES", "D", "7"),
    ("7102", "Transporte de ventas", "COST_OF_SALES", "D", "7"),
    ("7103", "Empaque y comercialización", "COST_OF_SALES", "D", "7"),
]

def seed_default_chart(db: Session, business_id: UUID) -> None:
    existing = db.query(ChartOfAccount.id).filter(ChartOfAccount.business_id == business_id).first()
    if existing:
        return
    parents: dict[str, ChartOfAccount] = {}
    for code, name, account_type, normal_balance in PARENTS:
        account = ChartOfAccount(business_id=business_id, code=code, name=name, account_type=account_type, normal_balance=normal_balance, cash_flow_activity=("FINANCING" if account_type == "EQUITY" else "OPERATING"), is_postable=False, is_active=True)
        db.add(account)
        parents[code] = account
    db.flush()
    for code, name, account_type, normal_balance, parent_code in CHILDREN:
        db.add(ChartOfAccount(business_id=business_id, code=code, name=name, account_type=account_type, normal_balance=normal_balance, parent_id=parents[parent_code].id, liquidity_classification=("CURRENT" if code[:2] in {"11", "12", "13", "14", "21"} else "NON_CURRENT") if account_type in {"ASSET", "LIABILITY"} else None, cash_flow_activity=("FINANCING" if account_type == "EQUITY" or code.startswith("22") or code == "2103" else ("INVESTING" if account_type == "ASSET" and code.startswith("15") else "OPERATING")), is_inventory=(account_type == "ASSET" and code.startswith("13")), is_postable=True, is_active=True))
    db.flush()
