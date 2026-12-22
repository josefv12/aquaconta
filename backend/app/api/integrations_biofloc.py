import calendar
import json
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_HALF_UP
from uuid import NAMESPACE_URL, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.config import settings
from app.db.session import get_db
from app.models.accounting import ProductionCycleMirror

router = APIRouter(prefix="/integrations/biofloc", tags=["Integración Biofloc"])
WRITE_ROLES = {"OWNER", "ADMIN", "ACCOUNTANT", "INTEGRATION_OPERATOR"}
ALLOCATION_ROLES = {"OWNER", "ADMIN", "ACCOUNTANT"}
AQUACONTA_TARGET_CYCLE_MONTHS = 6


def _require_write(ctx: AuthContext) -> None:
    if ctx.role not in WRITE_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para modificar la integración o distribuir gastos.")


def _require_allocation(ctx: AuthContext) -> None:
    if ctx.role not in ALLOCATION_ROLES:
        raise HTTPException(status_code=403, detail="No tienes permisos para distribuir gastos.")


def _request_json(path: str, token: str | None = None, body: dict | None = None) -> object:
    base = (settings.biofloc_base_url or "").rstrip("/")
    if not base:
        raise HTTPException(status_code=503, detail="BIOFLOC_BASE_URL no está configurada.")
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=settings.biofloc_timeout_seconds) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Do not persist or echo upstream response bodies: they may contain
        # operational data or implementation details from the source system.
        raise HTTPException(status_code=502, detail=f"Biofloc respondió HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=502, detail=f"No fue posible consultar Biofloc: {type(exc).__name__}") from exc


def _login() -> str:
    email = settings.biofloc_integration_email
    password = settings.biofloc_integration_password
    if not email or not password:
        raise HTTPException(status_code=503, detail="Faltan credenciales de integración de Biofloc.")
    payload = _request_json("/api/v1/auth/login", body={"correo": email, "password": password})
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if not token:
        raise HTTPException(status_code=502, detail="Biofloc no devolvió un token de acceso válido.")
    return token

def _count_source_records(entities: dict[str, list[dict]]) -> int:
    """Count each fetched source row once; cost snapshots are separate writes."""
    return sum(len(rows) for rows in entities.values())


def _validate_sync_write_counts(read_counts: dict[str, int], write_counts: dict[str, int]) -> None:
    """Fail closed with per-entity diagnostics if any fetched source row was not mirrored."""
    mismatches = {
        entity: {"read": count, "written": write_counts.get(entity, 0)}
        for entity, count in read_counts.items()
        if count != write_counts.get(entity, 0)
    }
    if mismatches:
        detail = ", ".join(
            f"{entity}: {counts['written']}/{counts['read']}" for entity, counts in sorted(mismatches.items())
        )
        raise HTTPException(status_code=502, detail=f"El espejo no guardó todos los registros fuente ({detail}); se abortó la sincronización.")


def _validate_source_rows(rows: object, entity: str) -> list[dict]:
    """Fail closed unless an endpoint returned a complete, well-formed list."""
    if not isinstance(rows, list):
        raise HTTPException(status_code=502, detail=f"El recurso {entity} no devolvió una lista.")
    seen: set[str] = set()
    validated: list[dict] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise HTTPException(status_code=502, detail=f"El recurso {entity} contiene un registro inválido en la posición {index}.")
        source_id = row.get("id") if row.get("id") is not None else row.get("producto_id")
        if source_id is None:
            raise HTTPException(status_code=502, detail=f"El recurso {entity} contiene un registro sin identificador.")
        key = str(source_id)
        if key in seen:
            raise HTTPException(status_code=502, detail=f"El recurso {entity} contiene identificadores duplicados.")
        seen.add(key)
        validated.append(row)
    return validated



BOGOTA_TZ = ZoneInfo("America/Bogota")


def _as_date(value):
    """Parse a source date; aware timestamps are assigned to the Bogotá calendar day."""
    if not value:
        return None
    raw = str(value).strip()
    try:
        if len(raw) == 10:
            return date.fromisoformat(raw)
        timestamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            # BIOFLOC timestamps without an offset are local operational times.
            timestamp = timestamp.replace(tzinfo=BOGOTA_TZ)
        return timestamp.astimezone(BOGOTA_TZ).date()
    except ValueError:
        return None


def annotate_biometry_quality(biometry_history: list[dict], minimum_weight_ratio: Decimal = Decimal("0.20")) -> list[dict]:
    """Flag implausible downward jumps and return only measurements usable in diagnostics.

    Original rows are retained and flagged; a flagged value never becomes the
    baseline for judging later measurements, nor is it used for biomass/FCA.
    """
    valid: list[dict] = []
    previous_valid_weight: Decimal | None = None
    for item in biometry_history:
        weight = item.get("average_weight_g")
        item["quality_flag"] = None
        if weight is None:
            item["quality_flag"] = "PESO_NO_CALCULABLE"
            continue
        weight = Decimal(str(weight))
        if not weight.is_finite() or weight <= 0:
            item["quality_flag"] = "PESO_NO_CALCULABLE"
            continue
        if previous_valid_weight is not None and weight < previous_valid_weight * minimum_weight_ratio:
            item["quality_flag"] = "POSIBLE_ERROR_DE_DIGITACION"
            continue
        valid.append(item)
        previous_valid_weight = weight
    return valid


def estimate_mortality_biomass(
    mortality_rows: list[dict],
    valid_biometrics: list[dict],
    stocking_date: date | None,
    initial_weight_g: Decimal,
) -> tuple[list[dict], Decimal]:
    """Estimate removed biomass per mortality using the closest valid weight reference.

    Ties prefer the measurement on or before the mortality date, avoiding a
    retrospective estimate when an equally close previous measurement exists.
    Original source rows are not modified.
    """
    total_removed_kg = Decimal("0")
    estimates: list[dict] = []
    initial_reference = ({
        "id": "PESO_INICIAL_LOTE",
        "measured_at": stocking_date.isoformat(),
        "average_weight_g": initial_weight_g,
        "reference_source": "PESO_INICIAL_LOTE",
    } if stocking_date and initial_weight_g > 0 else None)
    for mortality in mortality_rows:
        occurred_at = mortality.get("occurred_at") or mortality.get("event_date")
        mortality_date = _as_date(occurred_at)
        candidates = []
        for biometric in valid_biometrics:
            biometric_date = _as_date(biometric.get("measured_at"))
            if mortality_date and biometric_date:
                candidates.append((
                    abs((biometric_date - mortality_date).days),
                    biometric_date > mortality_date,
                    biometric_date,
                    biometric,
                ))
        # Respect the requested method: use the closest valid biometry whenever
        # one can be dated. The initial lot weight is only a fallback when no
        # usable biometric reference exists for this mortality event.
        nearest = min(candidates, key=lambda item: (item[0], item[1]))[3] if candidates else (
            initial_reference if mortality_date and initial_reference else None
        )
        nearest_date = _as_date(nearest.get("measured_at")) if nearest else None
        reference_weight = nearest["average_weight_g"] if nearest else None
        fish_count = Decimal(str(mortality.get("quantity") or 0))
        estimated_kg = (
            fish_count * Decimal(str(reference_weight)) / Decimal("1000")
            if reference_weight is not None else None
        )
        if estimated_kg is not None:
            total_removed_kg += estimated_kg
        estimates.append({
            "mortality_id": mortality.get("source_id"),
            "date": mortality_date.isoformat() if mortality_date else None,
            "fish_count": fish_count,
            "reference_biometry_date": nearest_date.isoformat() if nearest_date else None,
            "reference_average_weight_g": reference_weight,
            "reference_source": nearest.get("reference_source", "BIOMETRIA") if nearest else None,
            "reference_days_difference": abs((nearest_date - mortality_date).days) if nearest_date and mortality_date else None,
            "estimated_biomass_removed_kg": estimated_kg,
            "estimate_timing": (
                "POSTERIOR" if nearest_date and nearest_date > mortality_date else "ANTERIOR_OR_SAME"
            ) if nearest and mortality_date else "UNKNOWN",
        })

    return estimates, total_removed_kg


def _seeded_fish_count(lot_payload: dict) -> int:
    """Prefer the actual seeded count, including an explicit zero."""
    value = lot_payload.get("cantidad_sembrada")
    if value is None:
        value = lot_payload.get("cantidad_prevista")
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def add_calendar_months(value: date, months: int) -> date:
    """Add calendar months, clamping the day to the target month's last day."""
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def missing_dates_in_range(start_date: date, end_date: date, recorded_dates: set[date]) -> list[date]:
    """Dates without source feeding events within the observed feeding interval."""
    if end_date < start_date:
        return []
    return [start_date + timedelta(days=offset)
            for offset in range((end_date - start_date).days + 1)
            if start_date + timedelta(days=offset) not in recorded_dates]


def cycle_harvest_target_date(
    stocking_date: date | None,
    actual_closing_date: date | None,
    source_estimated_harvest_date: date | None = None,
) -> date | None:
    """Prefer actual close, then source estimate, then six calendar months."""
    if actual_closing_date is not None:
        return actual_closing_date
    if source_estimated_harvest_date is not None:
        return source_estimated_harvest_date
    if stocking_date is None:
        return None
    return add_calendar_months(stocking_date, AQUACONTA_TARGET_CYCLE_MONTHS)


def _accounting_cost_per_kg_sold(cost_of_sales: Decimal, sold_kg: Decimal) -> Decimal | None:
    """Use recognized cost of sales, not all cycle expenses, per kg sold."""
    if sold_kg <= 0:
        return None
    return (cost_of_sales / sold_kg).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def has_continuous_budget_coverage(
    periods: list[tuple[date, date]],
    coverage_start: date | None,
    coverage_end: date | None,
) -> bool:
    """Return True only when active budget intervals cover every day to harvest."""
    if coverage_start is None or coverage_end is None or coverage_end < coverage_start:
        return False
    cursor = coverage_start
    for period_start, period_end in sorted(periods):
        if period_end < cursor:
            continue
        if period_start > cursor:
            return False
        if period_end >= coverage_end:
            return True
        cursor = period_end + timedelta(days=1)
    return False


def mark_missing_source_records(db: Session, business_id, run_id, entities, seen_cycle_ids) -> None:
    """Mark rows absent from a completed source snapshot without deleting history."""
    for entity in entities:
        db.execute(text("""
            UPDATE biofloc_source_records
            SET source_missing_since=COALESCE(source_missing_since,now())
            WHERE business_id=:business_id AND source_entity=:entity
              AND last_seen_sync_run_id IS DISTINCT FROM :run_id
        """), {"business_id":str(business_id),"entity":entity,"run_id":str(run_id)})
    if seen_cycle_ids:
        db.execute(text("""
            UPDATE production_cycles_mirror SET source_missing_since=NULL
            WHERE business_id=:business_id AND source_cycle_id = ANY(:source_cycle_ids)
        """), {"business_id":str(business_id),"source_cycle_ids":list(seen_cycle_ids)})
    db.execute(text("""
        UPDATE production_cycles_mirror c
        SET source_missing_since=COALESCE(c.source_missing_since,now())
        WHERE c.business_id=:business_id
          AND NOT EXISTS (
            SELECT 1 FROM biofloc_source_records r
            WHERE r.business_id=c.business_id AND r.source_entity='lotes'
              AND r.source_id=c.source_cycle_id
              AND r.last_seen_sync_run_id=:run_id
          )
    """), {"business_id":str(business_id),"run_id":str(run_id)})

def _number(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _record_values(entity: str, row: dict, cycle_by_id: dict[str, str], reference_cycle_by_key: dict[str, str], product_units: dict[str, str]):
    source_id = row.get("id") if row.get("id") is not None else row.get("producto_id")
    if source_id is None:
        raise HTTPException(status_code=502, detail=f"El recurso {entity} contiene un registro sin identificador al normalizarlo.")
    cycle_id = row.get("lote_id")
    if cycle_id is None and entity == "movimientos_inventario":
        ref_type = row.get("referencia_tipo")
        ref_id = row.get("referencia_id")
        if ref_type == "SIEMBRA":
            cycle_id = ref_id
        elif ref_type and ref_id is not None:
            cycle_id = reference_cycle_by_key.get(f"{ref_type}:{ref_id}")
    # Preserve the source lot reference even when the lot is absent from the
    # latest complete lot snapshot. Clearing it would misclassify a direct-lot
    # expense as a tank/general expense and allow it to be allocated again.
    source_cycle_id = str(cycle_id) if cycle_id is not None else None
    tank_id = row.get("estanque_id")
    # A date-only source field is already a business date. Otherwise convert
    # the event timestamp to America/Bogota before storing the mirror date.
    event_date = _as_date(row.get("fecha") or row.get("fecha_hora") or row.get("created_at"))
    quantity = _number(row.get("cantidad") or row.get("peso_total_kg"))
    amount = _number(row.get("valor") or row.get("total") or row.get("costo_total") or row.get("subtotal"))
    unit = row.get("unidad") or row.get("unidad_medida") or row.get("unit") or product_units.get(str(row.get("producto_id")))
    return str(source_id), source_cycle_id, str(tank_id) if tank_id is not None else None, event_date, quantity, str(unit) if unit else None, amount


@router.get("/status", summary="Estado de la integración Biofloc")
def integration_status(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    cycles = db.scalar(select(text("count(*)")).select_from(ProductionCycleMirror).where(ProductionCycleMirror.business_id == ctx.business_id)) or 0
    records = db.execute(text("SELECT source_entity, count(*)::int AS total, COUNT(*) FILTER (WHERE source_missing_since IS NOT NULL)::int AS missing_at_source FROM biofloc_source_records WHERE business_id=:business_id GROUP BY source_entity ORDER BY source_entity"), {"business_id": str(ctx.business_id)}).mappings().all()
    latest = db.execute(text("SELECT status, started_at, finished_at, records_read, records_written, error_summary FROM integration_sync_runs WHERE business_id=:business_id AND source_system='BIOFLOC' ORDER BY started_at DESC LIMIT 1"), {"business_id": str(ctx.business_id)}).mappings().first()
    cycle_rows = db.execute(text("""
        SELECT c.id, c.source_cycle_id, c.source_tank_id, c.cycle_code, c.status, c.stocking_date, c.closing_date, c.source_missing_since,
               s.direct_cost, s.harvested_kg, s.sold_kg, s.cost_per_kg, s.synced_at AS cost_synced_at
        FROM production_cycles_mirror c
        LEFT JOIN biofloc_cycle_cost_snapshots s
          ON s.business_id=c.business_id AND s.source_cycle_id=c.source_cycle_id
        WHERE c.business_id=:business_id
        ORDER BY c.stocking_date DESC NULLS LAST, c.cycle_code
    """), {"business_id": str(ctx.business_id)}).mappings().all()
    snapshots = db.execute(text("SELECT count(*) FROM biofloc_cycle_cost_snapshots WHERE business_id=:business_id"), {"business_id": str(ctx.business_id)}).scalar_one()
    return {"connected_configured": bool(settings.biofloc_base_url and settings.biofloc_integration_email and settings.biofloc_integration_password), "cycles_mirrored": int(cycles), "cost_snapshots": int(snapshots), "cycles": [dict(r) for r in cycle_rows], "source_records": [dict(r) for r in records], "last_sync": dict(latest) if latest else None}



class ExpenseAllocationCreate(BaseModel):
    target_cycle_id: str
    amount: Decimal
    notes: str | None = None


class ExpenseAutoAllocationCreate(BaseModel):
    method: str = Field(default="EQUAL", pattern="^EQUAL$")
    notes: str | None = None


def split_amount_equally(total: Decimal, parts: int) -> list[Decimal]:
    value = Decimal(str(total)).quantize(Decimal("0.01"))
    if not value.is_finite() or value <= 0 or parts < 1:
        raise ValueError("El importe debe ser positivo y debe existir al menos un ciclo activo.")
    cents = int(value * 100)
    base, remainder = divmod(cents, parts)
    return [Decimal(base + (1 if index < remainder else 0)) / Decimal(100) for index in range(parts)]


class ExpenseAllocationUpdate(BaseModel):
    amount: Decimal
    notes: str | None = None


def _validate_allocation_amount(amount: Decimal, original: Decimal, allocated: Decimal) -> Decimal:
    value = Decimal(str(amount)).quantize(Decimal("0.01"))
    if not value.is_finite() or value <= 0:
        raise ValueError("El monto debe ser mayor que cero.")
    if allocated + value > original:
        raise ValueError("La asignación supera el saldo disponible del gasto.")
    return value


def _expense_destination(source_cycle_id, source_tank_id):
    if source_cycle_id is not None:
        return "CYCLE"
    if source_tank_id is not None:
        return "TANK_PENDING"
    return "GENERAL"

def _is_active_cycle(status) -> bool:
    return str(status or "").strip().upper() == "ACTIVO"


def _validate_tank_allocation(source_tank_id, target_tank_id) -> None:
    if source_tank_id is not None and str(source_tank_id) != str(target_tank_id):
        raise ValueError("Un gasto asociado a un estanque solo puede distribuirse entre ciclos de ese mismo estanque.")


@router.get("/expenses", summary="Gastos sincronizados desde Biofloc")
def biofloc_expenses(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT g.id AS record_id, g.source_id, g.event_date, g.amount, g.source_cycle_id, g.source_tank_id,
               g.payload, category.payload->>'nombre' AS category_name,
               category.payload->>'activo' AS category_active
        FROM biofloc_source_records g
        LEFT JOIN biofloc_source_records category
          ON category.business_id=g.business_id
         AND category.source_entity='categorias_gasto'
         AND category.source_id=g.payload->>'categoria_id'
        WHERE g.business_id=:business_id AND g.source_entity='gastos'
        ORDER BY g.event_date DESC NULLS LAST, g.source_id DESC
    """), {"business_id": str(ctx.business_id)}).mappings().all()
    allocations = db.execute(text("""
        SELECT a.id, a.source_record_id, a.target_cycle_id, c.source_cycle_id,
               c.cycle_code, a.amount, a.notes, a.created_at, a.updated_at
        FROM biofloc_expense_allocations a
        JOIN production_cycles_mirror c
          ON c.business_id=a.business_id AND c.id=a.target_cycle_id
        WHERE a.business_id=:business_id
        ORDER BY a.created_at, a.id
    """), {"business_id": str(ctx.business_id)}).mappings().all()
    by_source = {}
    for allocation in allocations:
        by_source.setdefault(str(allocation["source_record_id"]), []).append({
            "id": str(allocation["id"]), "target_cycle_id": str(allocation["target_cycle_id"]),
            "source_cycle_id": allocation["source_cycle_id"], "cycle_code": allocation["cycle_code"],
            "amount": allocation["amount"], "notes": allocation["notes"],
        })
    items = []
    totals = {"direct_cycle": Decimal("0"), "tank_pending": Decimal("0"), "general": Decimal("0"),
              "allocated": Decimal("0"), "unallocated": Decimal("0")}
    for row in rows:
        payload = row["payload"] if isinstance(row["payload"], dict) else json.loads(row["payload"])
        amount = Decimal(str(row["amount"] or 0))
        destination = _expense_destination(row["source_cycle_id"], row["source_tank_id"])
        expense_allocations = by_source.get(str(row["record_id"]), [])
        allocated = sum((Decimal(str(a["amount"])) for a in expense_allocations), Decimal("0"))
        remaining = amount - allocated
        if destination == "CYCLE":
            totals["direct_cycle"] += amount
        elif destination == "TANK_PENDING":
            totals["tank_pending"] += amount
        else:
            totals["general"] += amount
        totals["allocated"] += allocated
        totals["unallocated"] += remaining if destination != "CYCLE" else Decimal("0")
        items.append({
            "record_id": str(row["record_id"]), "source_id": row["source_id"],
            "date": row["event_date"].isoformat() if row["event_date"] else payload.get("fecha"),
            "category_id": payload.get("categoria_id"), "category_name": row["category_name"],
            "category_active": row["category_active"], "description": payload.get("descripcion"),
            "amount": amount, "provider": payload.get("proveedor"),
            "observations": payload.get("observaciones"), "source_cycle_id": row["source_cycle_id"],
            "source_tank_id": row["source_tank_id"], "destination": destination,
            "allocations": expense_allocations, "allocated_amount": allocated,
            "remaining_to_allocate": remaining if destination != "CYCLE" else Decimal("0"),
            "source_system": "BIOFLOC",
        })
    return {"items": items, "totals": {
        **totals, "total": sum((totals[k] for k in ("direct_cycle","tank_pending","general")), Decimal("0")),
        "count": len(items)},
        "allocation_note": "Los gastos asociados a lote ya pertenecen al costo directo. Por defecto, los gastos generales se distribuyen en porcentajes iguales entre todos los ciclos activos y los gastos de estanque entre los ciclos activos de ese estanque. Los centavos se ajustan para que el total concilie exactamente. Se permite ajuste manual y no se generan asientos contables."}


@router.post("/expenses/{record_id}/allocations/automatic", summary="Distribuir un gasto por porcentaje entre ciclos activos")
def create_automatic_expense_allocations(record_id: str, payload: ExpenseAutoAllocationCreate,
                                         ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    _require_allocation(ctx)
    try:
        expense = db.execute(text("""
            SELECT id, amount, source_cycle_id, source_tank_id
            FROM biofloc_source_records
            WHERE id=:record_id AND business_id=:business_id AND source_entity='gastos'
            FOR UPDATE
        """), {"record_id": record_id, "business_id": str(ctx.business_id)}).mappings().first()
        if not expense:
            raise HTTPException(status_code=404, detail="No se encontró el gasto sincronizado.")
        if _expense_destination(expense["source_cycle_id"], expense["source_tank_id"]) == "CYCLE":
            raise HTTPException(status_code=409, detail="El gasto ya pertenece directamente a un lote.")
        existing = db.execute(text("""
            SELECT id FROM biofloc_expense_allocations
            WHERE business_id=:business_id AND source_record_id=:record_id
            LIMIT 1
        """), {"business_id": str(ctx.business_id), "record_id": record_id}).first()
        if existing:
            raise HTTPException(status_code=409, detail="Este gasto ya tiene distribuciones. Modifícalas en lugar de volver a distribuirlo.")
        cycles = db.execute(text("""
            SELECT id, source_tank_id FROM production_cycles_mirror
            WHERE business_id=:business_id AND upper(trim(status))='ACTIVO'
              AND (:tank_id IS NULL OR source_tank_id=:tank_id)
            ORDER BY stocking_date NULLS LAST, cycle_code, id
        """), {"business_id": str(ctx.business_id), "tank_id": expense["source_tank_id"]}).mappings().all()
        if not cycles:
            raise HTTPException(status_code=409, detail="No hay ciclos activos compatibles para distribuir este gasto.")
        total = Decimal(str(expense["amount"] or 0)).quantize(Decimal("0.01"))
        if not total.is_finite() or total <= 0:
            raise HTTPException(status_code=422, detail="El gasto no tiene un importe positivo distribuible.")
        count = len(cycles)
        split_amounts = split_amount_equally(total, count)
        allocations = []
        for cycle, amount in zip(cycles, split_amounts):
            if amount <= 0:
                continue
            row = db.execute(text("""
                INSERT INTO biofloc_expense_allocations
                  (business_id,source_record_id,target_cycle_id,amount,notes)
                VALUES (:business_id,:record_id,:cycle_id,:amount,:notes)
                RETURNING id, target_cycle_id, amount, notes, created_at
            """), {"business_id":str(ctx.business_id),"record_id":record_id,
                   "cycle_id":str(cycle["id"]),"amount":amount,
                   "notes":payload.notes or f"Distribución automática igualitaria: {count} ciclos; {Decimal(100/count).quantize(Decimal('0.01'))}% aproximado por ciclo."}).mappings().one()
            allocations.append(dict(row))
        if sum((Decimal(str(x["amount"])) for x in allocations), Decimal("0.00")) != total:
            raise HTTPException(status_code=409, detail="La distribución no concilia con el gasto original; se canceló la operación.")
        db.commit()
        return {"status":"CREATED","method":"EQUAL","total":total,"active_cycles":count,"allocations":allocations}
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="No fue posible distribuir el gasto automáticamente.") from exc


@router.post("/expenses/{record_id}/allocations", summary="Asignar gasto general o de estanque a un ciclo")
def create_expense_allocation(record_id: str, payload: ExpenseAllocationCreate,
                              ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    _require_allocation(ctx)
    if not payload.amount.is_finite() or payload.amount <= 0:
        raise HTTPException(status_code=422, detail="El monto debe ser mayor que cero.")
    try:
        expense = db.execute(text("""
            SELECT id, amount, source_cycle_id, source_tank_id
            FROM biofloc_source_records
            WHERE id=:record_id AND business_id=:business_id AND source_entity='gastos'
            FOR UPDATE
        """), {"record_id": record_id, "business_id": str(ctx.business_id)}).mappings().first()
        if not expense:
            raise HTTPException(status_code=404, detail="No se encontró el gasto sincronizado.")
        if _expense_destination(expense["source_cycle_id"], expense["source_tank_id"]) == "CYCLE":
            raise HTTPException(status_code=409, detail="El gasto ya está asociado a un lote y no puede distribuirse otra vez.")
        cycle = db.execute(text("""
            SELECT id, status, source_tank_id FROM production_cycles_mirror
            WHERE id=:cycle_id AND business_id=:business_id
        """), {"cycle_id": payload.target_cycle_id, "business_id": str(ctx.business_id)}).mappings().first()
        if not cycle or not _is_active_cycle(cycle["status"]):
            raise HTTPException(status_code=409, detail="El ciclo destino debe estar activo para recibir una distribución.")
        try:
            _validate_tank_allocation(expense["source_tank_id"], cycle["source_tank_id"])
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        allocated = db.execute(text("""
            SELECT COALESCE(SUM(amount),0) FROM biofloc_expense_allocations
            WHERE business_id=:business_id AND source_record_id=:record_id
        """), {"business_id": str(ctx.business_id), "record_id": record_id}).scalar_one()
        amount = _validate_allocation_amount(payload.amount, Decimal(str(expense["amount"] or 0)), Decimal(str(allocated)))
        result = db.execute(text("""
            INSERT INTO biofloc_expense_allocations
              (business_id,source_record_id,target_cycle_id,amount,notes)
            VALUES (:business_id,:record_id,:cycle_id,:amount,:notes)
            RETURNING id, amount, notes, created_at
        """), {"business_id": str(ctx.business_id), "record_id": record_id,
               "cycle_id": payload.target_cycle_id, "amount": amount, "notes": payload.notes}).mappings().one()
        db.commit()
        return {"status":"CREATED", "allocation":dict(result)}
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="No se pudo guardar la asignación; comprueba si ya existe una asignación al mismo ciclo.") from exc


@router.put("/expenses/{record_id}/allocations/{allocation_id}", summary="Modificar asignación manual")
def update_expense_allocation(record_id: str, allocation_id: str, payload: ExpenseAllocationUpdate,
                              ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    _require_allocation(ctx)
    if payload.amount <= 0 or not payload.amount.is_finite():
        raise HTTPException(status_code=422, detail="El monto debe ser mayor que cero.")
    try:
        expense = db.execute(text("""
            SELECT id, amount, source_cycle_id, source_tank_id FROM biofloc_source_records
            WHERE id=:record_id AND business_id=:business_id AND source_entity='gastos' FOR UPDATE
        """), {"record_id": record_id, "business_id": str(ctx.business_id)}).mappings().first()
        if not expense:
            raise HTTPException(status_code=404, detail="No se encontró el gasto.")
        if _expense_destination(expense["source_cycle_id"], expense["source_tank_id"]) == "CYCLE":
            raise HTTPException(status_code=409, detail="No se puede modificar la distribución de un gasto directo.")
        current = db.execute(text("""
            SELECT id FROM biofloc_expense_allocations
            WHERE id=:allocation_id AND source_record_id=:record_id AND business_id=:business_id FOR UPDATE
        """), {"allocation_id": allocation_id, "record_id": record_id,
               "business_id": str(ctx.business_id)}).first()
        if not current:
            raise HTTPException(status_code=404, detail="No se encontró la asignación.")
        others = db.execute(text("""
            SELECT COALESCE(SUM(amount),0) FROM biofloc_expense_allocations
            WHERE business_id=:business_id AND source_record_id=:record_id AND id<>:allocation_id
        """), {"business_id": str(ctx.business_id), "record_id": record_id,
               "allocation_id": allocation_id}).scalar_one()
        amount = _validate_allocation_amount(payload.amount, Decimal(str(expense["amount"] or 0)), Decimal(str(others)))
        result = db.execute(text("""
            UPDATE biofloc_expense_allocations SET amount=:amount,notes=:notes,updated_at=now()
            WHERE id=:allocation_id RETURNING id,amount,notes,updated_at
        """), {"amount": amount, "notes": payload.notes, "allocation_id": allocation_id}).mappings().one()
        db.commit()
        return {"status":"UPDATED", "allocation":dict(result)}
    except HTTPException:
        db.rollback()
        raise
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="No se pudo actualizar la asignación.") from exc


@router.delete("/expenses/{record_id}/allocations/{allocation_id}", summary="Eliminar asignación manual")
def delete_expense_allocation(record_id: str, allocation_id: str,
                              ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    _require_allocation(ctx)
    result = db.execute(text("""
        DELETE FROM biofloc_expense_allocations
        WHERE id=:allocation_id AND source_record_id=:record_id AND business_id=:business_id
        RETURNING id
    """), {"allocation_id": allocation_id, "record_id": record_id,
           "business_id": str(ctx.business_id)}).first()
    if not result:
        raise HTTPException(status_code=404, detail="No se encontró la asignación.")
    db.commit()
    return {"status":"DELETED", "allocation_id": str(result[0])}



@router.get("/cycles/{source_cycle_id}/production", summary="Biomasa viva y población estimada por ciclo")
def biofloc_cycle_production(
    source_cycle_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    lot = db.execute(text("""
        SELECT payload FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='lotes' AND source_id=:source_id
    """), {"business_id":str(ctx.business_id),"source_id":source_cycle_id}).mappings().first()
    if not lot:
        raise HTTPException(status_code=404, detail="No existe el lote sincronizado.")
    lot_payload = lot["payload"] if isinstance(lot["payload"],dict) else json.loads(lot["payload"])
    seeded = _seeded_fish_count(lot_payload)
    biometrics = db.execute(text("""
        SELECT source_id,event_date,payload FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='biometrias' AND source_cycle_id=:cycle_id
        ORDER BY NULLIF(payload->>'fecha_hora','')::timestamptz ASC NULLS LAST,source_id::bigint ASC
    """), {"business_id":str(ctx.business_id),"cycle_id":source_cycle_id}).mappings().all()
    mortalities = db.execute(text("""
        SELECT COALESCE(SUM(quantity),0) AS total,COUNT(*)::int AS events
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='mortalidades' AND source_cycle_id=:cycle_id
    """), {"business_id":str(ctx.business_id),"cycle_id":source_cycle_id}).mappings().one()
    harvest = db.execute(text("""
        SELECT COALESCE(SUM(COALESCE(NULLIF(payload->>'cantidad_peces','')::numeric,
                                     NULLIF(payload->>'cantidad','')::numeric,0)),0) AS fish,
               COALESCE(SUM(COALESCE(NULLIF(payload->>'peso_total_kg','')::numeric,0)),0) AS kg
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='cosechas' AND source_cycle_id=:cycle_id
    """), {"business_id":str(ctx.business_id),"cycle_id":source_cycle_id}).mappings().one()
    history=[]
    for row in biometrics:
        payload=row["payload"] if isinstance(row["payload"],dict) else json.loads(row["payload"])
        sample_count=Decimal(str(payload.get("cantidad_muestra") or 0))
        sample_total=Decimal(str(payload.get("peso_total_muestra_g") or 0))
        avg=sample_total/sample_count if sample_count>0 else Decimal("0")
        history.append({"biometry_id":row["source_id"],"date":payload.get("fecha_hora") or row["event_date"],
                        "sample_count":sample_count,"sample_total_g":sample_total,
                        "average_weight_g":avg,"observations":payload.get("observaciones")})
    valid_history=annotate_biometry_quality(history)
    latest=valid_history[-1] if valid_history else None
    history_for_display=list(reversed(history))
    mortality_count=Decimal(str(mortalities["total"] or 0))
    harvested_fish=Decimal(str(harvest["fish"] or 0))
    live_population=max(Decimal("0"),Decimal(seeded)-mortality_count-harvested_fish)
    average_weight=latest["average_weight_g"] if latest else None
    live_biomass=(live_population*average_weight/Decimal("1000")) if average_weight is not None else None
    direct_cost = db.execute(text("""
        SELECT direct_cost FROM biofloc_cycle_cost_snapshots
        WHERE business_id=:business_id AND source_cycle_id=:cycle_id
    """), {"business_id":str(ctx.business_id),"cycle_id":source_cycle_id}).scalar()
    accumulated_cost = Decimal(str(direct_cost or 0))
    estimated_cost_per_live_kg = (accumulated_cost/live_biomass) if live_biomass and live_biomass > 0 else None
    return {
        "cycle_id":source_cycle_id,"cycle_code":lot_payload.get("codigo"),
        "stocked_fish":seeded,"mortality_count":mortality_count,
        "harvested_fish":harvested_fish,"estimated_live_population":live_population,
        "mortality_events":mortalities["events"],"latest_biometry":latest,
        "biometry_history":history_for_display[:20],"flagged_biometry_records":sum(1 for item in history if item.get("quality_flag")),"estimated_live_biomass_kg":live_biomass,
        "accumulated_direct_cost":accumulated_cost,"estimated_cost_per_live_kg":estimated_cost_per_live_kg,
        "source_estimated_months": int(lot_payload["meses_ciclo_estimado"]) if lot_payload.get("meses_ciclo_estimado") is not None else None,
        "biomass_status":"ESTIMATED" if latest else "NO_BIOMETRY",
        "method_note":"Biomasa estimada = población viva (siembra - mortalidades - peces cosechados) × peso promedio de la última biometría. No sustituye un pesaje de cosecha.",
    }

@router.get("/inventory", summary="Kardex valorizado del inventario espejo de Biofloc")
def biofloc_inventory(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(text("""
        WITH catalog AS (
            SELECT source_id AS product_id, payload->>'codigo' AS code, payload->>'nombre' AS name,
                   COALESCE(payload->>'unidad_comercial', payload->>'unidad', unit) AS unit,
                   NULLIF(payload->>'stock_minimo','')::numeric AS minimum_stock
            FROM biofloc_source_records
            WHERE business_id=:business_id AND source_entity='productos'
        ), ledger AS (
            SELECT payload->>'producto_id' AS product_id, unit,
                   SUM(CASE WHEN payload->>'tipo_movimiento_id'='1' THEN quantity ELSE 0 END) AS purchased_quantity,
                   SUM(CASE WHEN payload->>'tipo_movimiento_id'='1' THEN amount ELSE 0 END) AS purchased_value,
                   SUM(CASE WHEN payload->>'tipo_movimiento_id'='2' THEN quantity ELSE 0 END) AS consumed_quantity,
                   SUM(CASE WHEN payload->>'tipo_movimiento_id'='2' THEN amount ELSE 0 END) AS consumed_value,
                   COUNT(*) FILTER (WHERE payload->>'tipo_movimiento_id'='1') AS receipt_count,
                   COUNT(*) FILTER (WHERE payload->>'tipo_movimiento_id'='2') AS issue_count
            FROM biofloc_source_records
            WHERE business_id=:business_id AND source_entity='movimientos_inventario'
            GROUP BY payload->>'producto_id', unit
        )
        SELECT COALESCE(c.product_id,l.product_id) AS product_id,c.code,c.name,COALESCE(c.unit,l.unit) AS unit,
               COALESCE(l.purchased_quantity,0) AS purchased_quantity,COALESCE(l.purchased_value,0) AS purchased_value,
               COALESCE(l.consumed_quantity,0) AS consumed_quantity,COALESCE(l.consumed_value,0) AS consumed_value,
               COALESCE(l.purchased_quantity,0)-COALESCE(l.consumed_quantity,0) AS on_hand_quantity,
               COALESCE(l.purchased_value,0)-COALESCE(l.consumed_value,0) AS on_hand_value,
               COALESCE(l.receipt_count,0) AS receipt_count,COALESCE(l.issue_count,0) AS issue_count,c.minimum_stock
        FROM catalog c FULL OUTER JOIN ledger l ON l.product_id=c.product_id
        ORDER BY c.name NULLS LAST,COALESCE(c.product_id,l.product_id)
    """), {"business_id":str(ctx.business_id)}).mappings().all()
    totals = db.execute(text("""
        SELECT COALESCE(SUM(CASE WHEN payload->>'tipo_movimiento_id'='1' THEN amount ELSE 0 END),0) AS purchases,
               COALESCE(SUM(CASE WHEN payload->>'tipo_movimiento_id'='2' THEN amount ELSE 0 END),0) AS consumption
        FROM biofloc_source_records WHERE business_id=:business_id AND source_entity='movimientos_inventario'
    """), {"business_id":str(ctx.business_id)}).mappings().one()
    return {"valuation_basis":"Costos registrados por Biofloc; provisional", "method":"SOURCE_MOVEMENT_COST",
            "items":[dict(row) for row in rows],
            "totals":{"purchased_value":totals["purchases"],"consumed_value":totals["consumption"],
                      "on_hand_value":totals["purchases"]-totals["consumption"]}}





@router.get("/cycles/{source_cycle_id}/history", summary="Evolución histórica de biomasa, alimentación y costos")
def biofloc_cycle_history(
    source_cycle_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    params = {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id}
    biometric_rows = db.execute(text("""
        SELECT source_id, payload->>'fecha_hora' AS measured_at,
               NULLIF(payload->>'cantidad_muestra','')::numeric AS sample_count,
               NULLIF(payload->>'peso_total_muestra_g','')::numeric AS sample_total_g
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='biometrias'
          AND source_cycle_id=:cycle_id
        ORDER BY NULLIF(payload->>'fecha_hora','')::timestamptz, source_id::bigint
    """), params).mappings().all()
    feed_rows = db.execute(text("""
        SELECT a.event_date, a.payload->>'fecha_hora' AS occurred_at,
               COALESCE(NULLIF(a.payload->>'cantidad','')::numeric,a.quantity,0) AS quantity,
               COALESCE((
                   SELECT SUM(m.amount) FROM biofloc_source_records m
                   WHERE m.business_id=a.business_id
                     AND m.source_entity='movimientos_inventario'
                     AND m.payload->>'referencia_tipo'='ALIMENTACION'
                     AND m.payload->>'referencia_id'=a.source_id
                     AND m.payload->>'tipo_movimiento_id'='2'
               ),0) AS amount
        FROM biofloc_source_records a
        WHERE a.business_id=:business_id AND a.source_entity='alimentaciones'
          AND a.source_cycle_id=:cycle_id
        ORDER BY a.event_date, a.source_id::bigint
    """), params).mappings().all()
    biofloc_issue_rows = db.execute(text("""
        SELECT event_date, payload->>'fecha_hora' AS occurred_at,
               COALESCE(quantity,0) AS quantity, COALESCE(amount,0) AS amount,
               payload->>'referencia_tipo' AS reference_type
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='movimientos_inventario'
          AND payload->>'tipo_movimiento_id'='2' AND source_cycle_id=:cycle_id
          AND payload->>'referencia_tipo' IN ('ACONDICIONAMIENTO_BIOFLOC','APLICACION_BIOFLOC')
        ORDER BY event_date, source_id::bigint
    """), params).mappings().all()
    biometric_history = []
    for row in biometric_rows:
        count = Decimal(str(row["sample_count"] or 0))
        total = Decimal(str(row["sample_total_g"] or 0))
        avg = total / count if count > 0 else None
        biometric_history.append({
            "id": row["source_id"], "measured_at": row["measured_at"],
            "sample_count": count, "sample_total_g": total,
            "average_weight_g": avg,
        })
    valid_biometrics = annotate_biometry_quality(biometric_history)
    daily = {}
    for row in feed_rows:
        day = str(row["event_date"])
        item = daily.setdefault(day, {"date":day,"feed_kg":Decimal("0"),"feed_cost":Decimal("0"),"biofloc_input_cost":Decimal("0"),"feeding_events":0})
        item["feed_kg"] += Decimal(str(row["quantity"] or 0))
        item["feed_cost"] += Decimal(str(row["amount"] or 0))
        item["feeding_events"] += 1
    for row in biofloc_issue_rows:
        day = str(row["event_date"])
        item = daily.setdefault(day, {"date":day,"feed_kg":Decimal("0"),"feed_cost":Decimal("0"),"biofloc_input_cost":Decimal("0"),"feeding_events":0})
        item["biofloc_input_cost"] += Decimal(str(row["amount"] or 0))
    daily_series = sorted(daily.values(), key=lambda x:x["date"])
    feed_dates = sorted({row["event_date"] for row in feed_rows if row["event_date"] is not None})
    feed_days = len(feed_dates)
    feed_date_span = (feed_dates[-1] - feed_dates[0]).days + 1 if len(feed_dates) >= 2 else feed_days
    missing_feed_dates = missing_dates_in_range(feed_dates[0], feed_dates[-1], set(feed_dates)) if feed_dates else []
    cumulative_feed_cost = Decimal("0")
    cumulative_biofloc_cost = Decimal("0")
    for item in daily_series:
        cumulative_feed_cost += item["feed_cost"]
        cumulative_biofloc_cost += item["biofloc_input_cost"]
        item["cumulative_feed_cost"] = cumulative_feed_cost
        item["cumulative_biofloc_input_cost"] = cumulative_biofloc_cost
    lot_row = db.execute(text("""
        SELECT payload FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='lotes' AND source_id=:cycle_id
    """), params).mappings().first()
    lot_payload = lot_row["payload"] if lot_row and isinstance(lot_row["payload"],dict) else (json.loads(lot_row["payload"]) if lot_row else {})
    stocked = Decimal(_seeded_fish_count(lot_payload))
    stocking_date = _as_date(lot_payload.get("fecha_siembra"))
    weekly_reference = [14,20,28,34,34,37,41,45,53,60,73,75,77,79,80,82,84,85,87,88]
    base_stock = Decimal("2570")
    scale = stocked/base_stock if base_stock > 0 else Decimal("0")
    actual_weekly = {}
    for row in feed_rows:
        if row["event_date"] is None or stocking_date is None:
            continue
        week = max(1, ((row["event_date"] - stocking_date).days // 7) + 1)
        actual_weekly[week] = actual_weekly.get(week, Decimal("0")) + Decimal(str(row["quantity"] or 0))
    latest_feed_date = max((r["event_date"] for r in feed_rows if r["event_date"] is not None), default=None)
    elapsed_weeks = min(20, max(actual_weekly.keys(), default=0))
    initial_weight_g = Decimal(str(lot_payload.get("peso_inicial_promedio_g") or 0))
    initial_biomass_kg = stocked * initial_weight_g / Decimal("1000")
    # Use exactly the same validated series for latest weight and mortality estimates.
    latest_valid = valid_biometrics[-1] if valid_biometrics else None
    latest_valid_weight = latest_valid["average_weight_g"] if latest_valid else None
    mortality_rows = db.execute(text("""
        SELECT source_id, event_date, quantity, payload->>'fecha_hora' AS occurred_at
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='mortalidades' AND source_cycle_id=:cycle_id
        ORDER BY event_date, source_id::bigint
    """), params).mappings().all()
    mortality_total = sum((Decimal(str(row["quantity"] or 0)) for row in mortality_rows), Decimal("0"))
    harvest_totals = db.execute(text("""
        SELECT COALESCE(SUM(COALESCE(NULLIF(payload->>'cantidad_peces','')::numeric,
                                     NULLIF(payload->>'cantidad','')::numeric,0)),0) AS fish,
               COALESCE(SUM(NULLIF(payload->>'peso_total_kg','')::numeric),0) AS biomass_kg
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='cosechas' AND source_cycle_id=:cycle_id
    """), params).mappings().one()
    harvested_fish = Decimal(str(harvest_totals["fish"] or 0))
    harvested_biomass_kg = Decimal(str(harvest_totals["biomass_kg"] or 0))
    current_population = max(Decimal("0"), stocked - mortality_total - harvested_fish)
    current_biomass_kg = current_population * latest_valid_weight / Decimal("1000") if latest_valid_weight is not None else None
    mortality_estimates, mortality_biomass_estimated_kg = estimate_mortality_biomass(
        mortality_rows, valid_biometrics, stocking_date, initial_weight_g
    )
    feed_total_kg = sum((Decimal(str(x["quantity"] or 0)) for x in feed_rows),Decimal("0"))
    biomass_gain_kg = (current_biomass_kg + mortality_biomass_estimated_kg + harvested_biomass_kg - initial_biomass_kg
                       if current_biomass_kg is not None else None)
    apparent_fca = feed_total_kg / biomass_gain_kg if biomass_gain_kg and biomass_gain_kg > 0 else None
    latest_biometry_date = _as_date(latest_valid["measured_at"]) if latest_valid and latest_valid.get("measured_at") else None
    elapsed_days = (latest_biometry_date - stocking_date).days if latest_biometry_date and stocking_date else None
    average_daily_gain_g = ((latest_valid_weight - initial_weight_g) / Decimal(str(elapsed_days))) if latest_valid_weight is not None and elapsed_days and elapsed_days > 0 else None
    weekly_comparison = []
    actual_cumulative = Decimal("0")
    planned_cumulative = Decimal("0")
    for week, base_kg in enumerate(weekly_reference, start=1):
        planned = Decimal(str(base_kg))*scale
        actual = actual_weekly.get(week, Decimal("0"))
        actual_cumulative += actual
        planned_cumulative += planned
        if week <= elapsed_weeks:
            weekly_comparison.append({
                "week": week, "planned_feed_kg": planned,
                "actual_feed_kg": actual,
                "weekly_variance_kg": actual-planned,
                "planned_cumulative_kg": planned_cumulative,
                "actual_cumulative_kg": actual_cumulative,
                "protein_percent": 45 if week <= 4 else (32 if week <= 10 else 28),
            })
    return {
        "cycle_id": source_cycle_id,
        "biometry_history": biometric_history,
        "feeding_plan_comparison": {
            "basis": "Programa de referencia de 20 semanas escalado proporcionalmente a peces sembrados; requiere validación técnica de ración y biomasa.",
            "stocked_fish": stocked,
            "reference_stocked_fish": base_stock,
            "scale_factor": scale,
            "elapsed_weeks_with_feed": elapsed_weeks,
            "latest_feed_date": latest_feed_date.isoformat() if latest_feed_date else None,
            "planned_total_20_weeks_kg": sum((Decimal(str(x))*scale for x in weekly_reference),Decimal("0")),
            "weekly": weekly_comparison,
        },
        "production_efficiency_diagnostics": {
            "initial_biomass_kg": initial_biomass_kg,
            "latest_valid_average_weight_g": latest_valid_weight,
            "estimated_live_population": current_population,
            "harvested_fish": harvested_fish,
            "harvested_biomass_kg": harvested_biomass_kg,
            "estimated_live_biomass_kg": current_biomass_kg,
            "feed_consumed_kg": feed_total_kg,
            "estimated_mortality_biomass_removed_kg": mortality_biomass_estimated_kg,
            "mortality_biomass_estimates": mortality_estimates,
            "estimated_biomass_gain_kg": biomass_gain_kg,
            "apparent_fca": apparent_fca,
            "apparent_fca_status": "INCOMPLETE_FEED_RECORDS" if missing_feed_dates else "PROVISIONAL",
            "average_daily_gain_g": average_daily_gain_g,
            "elapsed_days_since_stocking": elapsed_days,
            "interpretation": "FCA aparente = alimento registrado / (biomasa viva actual + biomasa retirada estimada por mortalidad + biomasa cosechada - biomasa inicial). La biomasa de mortalidad usa la biometría válida más cercana y puede ser retrospectiva; no equivale a pesaje real. El indicador queda INCOMPLETO si hay días sin registro de alimentación y no se presenta como FCA técnica definitiva.",
        },
        "daily_operational_history": daily_series,
        "totals": {
            "biometry_records": len(biometric_history),
            "feeding_events": len(feed_rows),
            "feed_quantity_kg": sum((Decimal(str(x["quantity"] or 0)) for x in feed_rows),Decimal("0")),
            "feed_cost": sum((Decimal(str(x["amount"] or 0)) for x in feed_rows),Decimal("0")),
            "feed_days_with_records": feed_days,
            "feed_date_span_days": feed_date_span,
            "days_without_feed_record": len(missing_feed_dates),
            "missing_feed_dates": [day.isoformat() for day in missing_feed_dates],
            "feed_record_coverage_percent": (Decimal(feed_days) / Decimal(feed_date_span) * Decimal("100")).quantize(Decimal("0.01")) if feed_date_span else None,
            "feed_events_on_multi_event_days": sum(1 for item in daily_series if item["feeding_events"] > 1),
            "biofloc_input_cost": sum((Decimal(str(x["amount"] or 0)) for x in biofloc_issue_rows),Decimal("0")),
        },
        "data_quality": {
            "biometry_records_same_day": len(biometric_history) - len(set(str(x["measured_at"])[:10] for x in biometric_history if x["measured_at"])),
            "flagged_biometry_records": sum(1 for x in biometric_history if x.get("quality_flag")),
            "note": "Se conservan todas las mediciones originales. Las mediciones marcadas por salto descendente atípico se excluyen de biomasa, FCA, ganancia diaria y referencias de mortalidad; requieren validación en Biofloc.",
        },
    }

@router.get("/cycles/{source_cycle_id}/cost-trace", summary="Trazabilidad y conciliación de costos por ciclo")
def biofloc_cycle_cost_trace(
    source_cycle_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    snapshot = db.execute(text("""
        SELECT cycle_code,direct_cost,fingerling_cost,feed_cost,biofloc_input_cost,
               other_direct_cost,tank_cost_unallocated,harvested_kg,sold_kg,cost_per_kg,
               source_payload
        FROM biofloc_cycle_cost_snapshots
        WHERE business_id=:business_id AND source_cycle_id=:cycle_id
    """), {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id}).mappings().first()
    if not snapshot:
        raise HTTPException(status_code=404, detail="No existe resumen de costos para este ciclo.")
    movements = db.execute(text("""
        SELECT m.payload->>'referencia_tipo' AS reference_type,
               p.payload->>'nombre' AS product_name, m.unit,
               COUNT(*)::int AS movement_count,
               COALESCE(SUM(m.quantity),0) AS quantity,
               COALESCE(SUM(m.amount),0) AS source_cost
        FROM biofloc_source_records m
        LEFT JOIN biofloc_source_records p
          ON p.business_id=m.business_id AND p.source_entity='productos'
         AND p.source_id=m.payload->>'producto_id'
        WHERE m.business_id=:business_id AND m.source_entity='movimientos_inventario'
          AND m.payload->>'tipo_movimiento_id'='2'
          AND m.source_cycle_id=:cycle_id
        GROUP BY 1,2,3 ORDER BY 1,2
    """), {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id}).mappings().all()
    totals = db.execute(text("""
        SELECT COUNT(*) FILTER (WHERE source_cycle_id=:cycle_id)::int AS movements,
               COUNT(*) FILTER (WHERE source_cycle_id IS NULL)::int AS unlinked_global,
               COALESCE(SUM(amount) FILTER (WHERE source_cycle_id=:cycle_id),0) AS movement_cost
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='movimientos_inventario'
          AND payload->>'tipo_movimiento_id'='2'
    """), {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id}).mappings().one()
    by_type = {}
    for row in movements:
        key = row["reference_type"] or "SIN_CLASIFICAR"
        by_type[key] = by_type.get(key, Decimal("0")) + Decimal(str(row["source_cost"] or 0))
    fingerlings = by_type.get("SIEMBRA", Decimal("0"))
    feed = by_type.get("ALIMENTACION", Decimal("0"))
    biofloc_inputs = by_type.get("ACONDICIONAMIENTO_BIOFLOC", Decimal("0")) + by_type.get("APLICACION_BIOFLOC", Decimal("0"))
    traced_cost = sum((Decimal(str(row["source_cost"] or 0)) for row in movements), Decimal("0"))
    reported = Decimal(str(snapshot["direct_cost"] or 0))
    return {
        "cycle_code": snapshot["cycle_code"],
        "source_cycle_id": source_cycle_id,
        "cost_components": {
            "fingerling_cost": fingerlings,
            "feed_cost": feed,
            "biofloc_input_cost": biofloc_inputs,
            "other_direct_cost": Decimal(str(snapshot["other_direct_cost"] or 0)),
            "tank_cost_unallocated": Decimal(str(snapshot["tank_cost_unallocated"] or 0)),
        },
        "movement_detail": [dict(row) for row in movements],
        "reconciliation": {
            "source_snapshot_direct_cost": reported,
            "traced_inventory_issue_cost": traced_cost,
            "difference": traced_cost - reported,
            "all_issue_movements": totals["movements"],
            "unlinked_issue_movements_global": totals["unlinked_global"],
            "cycle_trace_complete": traced_cost == reported,
        },
        "harvested_kg": snapshot["harvested_kg"],
        "sold_kg": snapshot["sold_kg"],
        "cost_per_kg": snapshot["cost_per_kg"],
        "note": "La conciliación se evalúa para el ciclo consultado. Las salidas sin ciclo se informan por separado y no invalidan la trazabilidad de otro ciclo; compras permanecen como inventario hasta su consumo. Sin asientos automáticos.",
    }

@router.get("/inventory/valuation", summary="Valorización de inventario por promedio ponderado móvil")
def biofloc_inventory_valuation(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    rows = db.execute(text("""
        SELECT m.source_id, m.payload->>'producto_id' AS product_id,
               p.payload->>'codigo' AS product_code, p.payload->>'nombre' AS product_name,
               COALESCE(p.payload->>'unidad_comercial', p.payload->>'unidad', p.unit) AS product_unit,
               m.event_date, m.payload->>'fecha_hora' AS source_timestamp,
               m.payload->>'tipo_movimiento_id' AS movement_type_id,
               m.payload->>'referencia_tipo' AS reference_type,
               m.payload->>'referencia_id' AS reference_id,
               m.quantity, m.unit, m.amount AS source_amount,
               NULLIF(m.payload->>'costo_unitario','')::numeric AS source_unit_cost
        FROM biofloc_source_records m
        LEFT JOIN biofloc_source_records p
          ON p.business_id=m.business_id AND p.source_entity='productos'
         AND p.source_id=m.payload->>'producto_id'
        WHERE m.business_id=:business_id AND m.source_entity='movimientos_inventario'
        ORDER BY COALESCE(NULLIF(m.payload->>'fecha_hora','')::timestamptz, m.event_date::timestamp AT TIME ZONE 'UTC'), m.source_id::bigint
    """), {"business_id": str(ctx.business_id)}).mappings().all()

    states = {}
    history = []
    issues = []
    for row in rows:
        pid_value = row["product_id"]
        movement_id = str(row["source_id"])
        movement_type = str(row["movement_type_id"] or "")
        qty_value = row["quantity"]
        amount_value = row["source_amount"]
        unit = str(row["unit"]).strip() if row["unit"] else ""
        if not pid_value or not str(pid_value).strip():
            issues.append({"movement_id": movement_id, "reason": "Movimiento sin producto asociado."})
            continue
        pid = str(pid_value)
        if not unit:
            issues.append({"movement_id": movement_id, "reason": "Movimiento sin unidad de medida."})
            continue
        if qty_value is None or Decimal(str(qty_value)) <= 0:
            issues.append({"movement_id": movement_id, "reason": "Cantidad ausente, cero o negativa."})
            continue
        qty = Decimal(str(qty_value))
        if amount_value is None or Decimal(str(amount_value)) < 0:
            issues.append({"movement_id": movement_id, "reason": "Costo de origen ausente o negativo."})
            continue
        source_amount = Decimal(str(amount_value))
        if source_amount == 0:
            issues.append({"movement_id": movement_id, "reason": "Costo de origen igual a cero; requiere revisión."})
            continue
        if movement_type not in {"1", "2"}:
            issues.append({"movement_id": movement_id, "reason": "Tipo de movimiento no soportado."})
            continue
        if not row["product_name"]:
            issues.append({"movement_id": movement_id, "reason": "Movimiento asociado a un producto que no existe en el catálogo sincronizado."})
            continue
        product_unit = str(row["product_unit"]).strip() if row["product_unit"] else ""
        if not product_unit:
            issues.append({"movement_id": movement_id, "reason": "El producto del catálogo no tiene unidad de medida."})
            continue
        if unit != product_unit:
            issues.append({"movement_id": movement_id, "reason": "La unidad del movimiento no coincide con la unidad del producto en el catálogo."})
            continue
        state = states.setdefault(pid, {
            "product_id": pid, "code": row["product_code"], "name": row["product_name"],
            "unit": unit, "quantity": Decimal("0"), "value": Decimal("0"),
            "purchased_quantity": Decimal("0"), "purchased_value": Decimal("0"),
            "issued_quantity": Decimal("0"), "issued_value": Decimal("0"),
        })
        if state["unit"] != unit:
            issues.append({"movement_id": movement_id, "reason": "La unidad del movimiento no coincide con la unidad del producto."})
            continue
        if movement_type == "1":
            state["quantity"] += qty
            state["value"] += source_amount
            state["purchased_quantity"] += qty
            state["purchased_value"] += source_amount
            average = state["value"] / state["quantity"]
            calculated_amount = source_amount
        else:
            if qty > state["quantity"]:
                issues.append({"movement_id": movement_id, "reason": "Salida superior a la existencia disponible."})
                continue
            average = state["value"] / state["quantity"] if state["quantity"] else Decimal("0")
            calculated_amount = (average * qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            state["quantity"] -= qty
            state["value"] -= calculated_amount
            state["issued_quantity"] += qty
            state["issued_value"] += calculated_amount
        history.append({
            "source_id": movement_id, "product_id": pid, "product_name": state["name"],
            "event_date": row["event_date"].isoformat() if row["event_date"] else None,
            "movement_type": "ENTRADA" if movement_type == "1" else "SALIDA",
            "reference_type": row["reference_type"], "reference_id": row["reference_id"],
            "quantity": qty, "unit": state["unit"], "average_unit_cost": average,
            "calculated_amount": calculated_amount, "source_amount": source_amount,
            "cost_difference": calculated_amount - source_amount,
            "balance_quantity": state["quantity"], "balance_value": state["value"],
        })
    items = []
    for state in states.values():
        avg = state["value"] / state["quantity"] if state["quantity"] else Decimal("0")
        items.append({**state, "average_unit_cost": avg})
    history.sort(key=lambda x: (x["event_date"] or "", int(x["source_id"])), reverse=True)
    return {
        "method": "MOVING_WEIGHTED_AVERAGE",
        "status": "VALID" if not issues else "REQUIRES_REVIEW",
        "items": items, "recent_movements": history[:100], "issues": issues,
        "totals": {
            "purchased_value": sum((s["purchased_value"] for s in states.values()), Decimal("0")),
            "consumed_value": sum((s["issued_value"] for s in states.values()), Decimal("0")),
            "on_hand_value": sum((s["value"] for s in states.values()), Decimal("0")),
        },
        "note": "Cálculo informativo por promedio ponderado móvil sobre movimientos importados; no genera asientos ni modifica Biofloc. VALID solo indica que los movimientos procesados superaron las validaciones de integridad, no una auditoría contable externa.",
    }


@router.get("/inventory/kardex", summary="Kardex detallado de movimientos de inventario")
def biofloc_inventory_kardex(
    product_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    params = {"business_id": str(ctx.business_id), "limit": limit}
    product_filter = ""
    if product_id:
        product_filter = "AND m.payload->>'producto_id'=:product_id"
        params["product_id"] = product_id
    rows = db.execute(text(f"""
        WITH movements AS (
            SELECT m.source_id, m.payload->>'producto_id' AS product_id,
                   p.payload->>'codigo' AS product_code, p.payload->>'nombre' AS product_name,
                   m.event_date, m.payload->>'fecha_hora' AS source_timestamp,
                   m.payload->>'tipo_movimiento_id' AS movement_type_id,
                   CASE m.payload->>'tipo_movimiento_id' WHEN '1' THEN 'ENTRADA'
                        WHEN '2' THEN 'SALIDA' ELSE 'NO_CLASIFICADO' END AS movement_type,
                   m.payload->>'referencia_tipo' AS reference_type,
                   m.payload->>'referencia_id' AS reference_id,
                   m.source_cycle_id, m.quantity, m.unit,
                   NULLIF(m.payload->>'costo_unitario','')::numeric AS unit_cost,
                   m.amount AS total_cost,
                   CASE m.payload->>'tipo_movimiento_id' WHEN '1' THEN COALESCE(m.quantity,0)
                        WHEN '2' THEN -COALESCE(m.quantity,0) ELSE 0 END AS signed_quantity,
                   CASE m.payload->>'tipo_movimiento_id' WHEN '1' THEN COALESCE(m.amount,0)
                        WHEN '2' THEN -COALESCE(m.amount,0) ELSE 0 END AS signed_value
            FROM biofloc_source_records m
            LEFT JOIN biofloc_source_records p
              ON p.business_id=m.business_id AND p.source_entity='productos'
             AND p.source_id=m.payload->>'producto_id'
            WHERE m.business_id=:business_id AND m.source_entity='movimientos_inventario'
              {product_filter}
        ), balances AS (
            SELECT *, SUM(signed_quantity) OVER (PARTITION BY product_id ORDER BY event_date, source_id::bigint
                     ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_quantity,
                   SUM(signed_value) OVER (PARTITION BY product_id ORDER BY event_date, source_id::bigint
                     ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_value
            FROM movements
        )
        SELECT * FROM balances ORDER BY event_date DESC NULLS LAST, source_id DESC LIMIT :limit
    """), params).mappings().all()
    checks = db.execute(text("""
        SELECT COUNT(*)::int AS movement_count,
               COUNT(*) FILTER (WHERE payload->>'tipo_movimiento_id' NOT IN ('1','2'))::int AS unknown_types,
               COUNT(*) FILTER (WHERE source_cycle_id IS NULL
                    AND COALESCE(payload->>'referencia_tipo','')<>'DETALLE_COMPRA')::int AS unlinked_non_purchase,
               COUNT(*) FILTER (WHERE payload->>'referencia_tipo'='DETALLE_COMPRA')::int AS purchase_receipts
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='movimientos_inventario'
    """), {"business_id": str(ctx.business_id)}).mappings().one()
    return {"items": [dict(row) for row in rows], "checks": dict(checks),
            "limit": limit, "product_id": product_id,
            "valuation_note": "Saldos acumulados al costo registrado por Biofloc; no constituyen todavía una valoración por promedio ponderado móvil."}


@router.post("/sync", summary="Sincronizar datos operativos de Biofloc")
def sync_biofloc(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    _require_write(ctx)
    run_id = db.execute(text("""
        INSERT INTO integration_sync_runs(business_id,source_system,sync_type,status)
        VALUES (:business_id,'BIOFLOC','FULL_READ_ONLY','RUNNING') RETURNING id
    """), {"business_id": str(ctx.business_id)}).scalar_one()
    db.commit()
    # Pin a dedicated connection for the session-level advisory lock. The
    # request Session commits several times; acquiring the lock on that Session
    # could return its connection to the pool before the matching unlock.
    lock_connection = db.get_bind().connect()
    sync_locked = lock_connection.execute(
        text("SELECT pg_try_advisory_lock(hashtextextended(:lock_key,0))"),
        {"lock_key": f"aquaconta-biofloc-sync:{ctx.business_id}"},
    ).scalar_one()
    lock_connection.commit()
    if not sync_locked:
        lock_connection.close()
        db.execute(text("""
            UPDATE integration_sync_runs
            SET status='FAILED', finished_at=now(),
                error_summary='Ya existe una sincronización Biofloc en ejecución.'
            WHERE id=:run_id
        """), {"run_id": str(run_id)})
        db.commit()
        raise HTTPException(status_code=409, detail="Ya existe una sincronización Biofloc en ejecución. Intenta nuevamente cuando termine.")
    read_count = 0
    write_count = 0
    try:
        token = _login()
        lots = _validate_source_rows(_request_json("/api/v1/lotes/", token=token), "lotes")

        cycle_by_id: dict[str, str] = {}
        for lot in lots:
            source_id = str(lot["id"])
            cycle_by_id[source_id] = str(uuid5(NAMESPACE_URL, f"biofloc:lote:{source_id}"))

        conditioning_rows = []
        for lot in lots:
            rows = _validate_source_rows(
                _request_json(f"/api/v1/acondicionamientos-biofloc-estanque/lote/{lot['id']}", token=token),
                "acondicionamientos_biofloc",
            )
            conditioning_rows.extend(rows)
        product_stock = _validate_source_rows(_request_json("/api/v1/productos/stock", token=token), "productos")
        product_units = {str(product["producto_id"]): str(product.get("unidad_comercial") or product.get("unidad"))
                         for product in product_stock if product.get("producto_id") is not None and (product.get("unidad_comercial") or product.get("unidad"))}
        entities = {
            "productos": product_stock,
            "lotes": lots,
            "biometrias": _request_json("/api/v1/biometrias/", token=token),
            "mortalidades": _request_json("/api/v1/mortalidades/", token=token),
            "compras": _request_json("/api/v1/compras/", token=token),
            "aplicaciones_biofloc": _request_json("/api/v1/aplicaciones-biofloc/", token=token),
            "alimentaciones": _request_json("/api/v1/alimentaciones/", token=token),
            "acondicionamientos_biofloc": conditioning_rows,
            "movimientos_inventario": _request_json("/api/v1/movimientos-inventario/", token=token),
            "categorias_gasto": _request_json("/api/v1/categorias-gasto/", token=token),
            "gastos": _request_json("/api/v1/gastos/", token=token),
            "cosechas": _request_json("/api/v1/cosechas/", token=token),
            "ventas": _request_json("/api/v1/ventas/", token=token),
        }
        entities = {name: _validate_source_rows(rows, name) for name, rows in entities.items()}
        read_counts = {name: len(rows) for name, rows in entities.items()}
        write_counts = {name: 0 for name in entities}
        read_count = _count_source_records(entities)

        # Fetch every cycle cost snapshot before the mirror-write transaction.
        # A failed or malformed cost response aborts the complete sync instead
        # of silently publishing a SUCCEEDED run with stale/missing cost data.
        cost_snapshots: dict[str, dict] = {}
        for lot in lots:
            source_id = str(lot["id"])
            cost = _request_json(f"/api/v1/lotes/{source_id}/costos", token=token)
            if not isinstance(cost, dict):
                raise HTTPException(status_code=502, detail=f"El resumen de costos del lote {source_id} no tiene el formato esperado.")
            cost_snapshots[source_id] = cost
        # All remote reads are complete before opening the write transaction.
        # The session advisory lock remains held across commits, while this keeps
        # external HTTP latency out of PostgreSQL's transaction lifetime.
        has_estimated_harvest_column = db.execute(text("""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema='public' AND table_name='production_cycles_mirror'
                  AND column_name='estimated_harvest_date'
            )
        """)).scalar_one()
        for lot in lots:
            source_id = str(lot["id"])
            mirror_id = uuid5(NAMESPACE_URL, f"biofloc:lote:{source_id}")
            status_value = lot.get("estado", {})
            status_name = status_value.get("nombre", "UNKNOWN") if isinstance(status_value, dict) else str(status_value or "UNKNOWN")
            cycle = db.scalar(select(ProductionCycleMirror).where(
                ProductionCycleMirror.business_id == ctx.business_id,
                ProductionCycleMirror.source_cycle_id == source_id,
            ))
            if cycle is None:
                db.add(ProductionCycleMirror(
                    id=mirror_id, business_id=ctx.business_id, source_cycle_id=source_id,
                    source_tank_id=str(lot.get("estanque_id")) if lot.get("estanque_id") is not None else None,
                    cycle_code=str(lot.get("codigo") or source_id), status=status_name,
                    stocking_date=_as_date(lot.get("fecha_siembra")),
                    closing_date=_as_date(lot.get("fecha_cierre")),
                ))
            else:
                cycle.source_tank_id = str(lot.get("estanque_id")) if lot.get("estanque_id") is not None else None
                cycle.cycle_code = str(lot.get("codigo") or source_id)
                cycle.status = status_name
                cycle.stocking_date = _as_date(lot.get("fecha_siembra"))
                cycle.closing_date = _as_date(lot.get("fecha_cierre"))
                cycle.synced_at = datetime.now(timezone.utc)
        db.flush()
        if has_estimated_harvest_column:
            for lot in lots:
                db.execute(text("""
                    UPDATE production_cycles_mirror
                    SET estimated_harvest_date=:estimated_harvest_date
                    WHERE business_id=:business_id AND source_cycle_id=:source_cycle_id
                """), {
                    "estimated_harvest_date": _as_date(lot.get("fecha_estimada_cosecha")),
                    "business_id": str(ctx.business_id),
                    "source_cycle_id": str(lot["id"]),
                })

        reference_cycle_by_key = {}
        for entity_name, ref_type in (("aplicaciones_biofloc", "APLICACION_BIOFLOC"),
                                      ("alimentaciones", "ALIMENTACION"),
                                      ("acondicionamientos_biofloc", "ACONDICIONAMIENTO_BIOFLOC")):
            for source_row in entities[entity_name]:
                if source_row.get("id") is not None and source_row.get("lote_id") is not None:
                    reference_cycle_by_key[f"{ref_type}:{source_row['id']}"] = str(source_row["lote_id"])
        # Count each source row once. Cost snapshots are included in records_written, not records_read.
        for entity, rows in entities.items():
            for row in rows:
                vals = _record_values(entity, row, cycle_by_id, reference_cycle_by_key, product_units)
                if vals is None:
                    continue
                source_id, source_cycle_id, tank_id, event_date, quantity, unit, amount = vals
                db.execute(text("""
                    INSERT INTO biofloc_source_records
                    (business_id,source_entity,source_id,source_cycle_id,source_tank_id,event_date,quantity,unit,amount,payload,synced_at,last_seen_sync_run_id,source_missing_since)
                    VALUES (:business_id,:entity,:source_id,:cycle_id,:tank_id,:event_date,:quantity,:unit,:amount,CAST(:payload AS jsonb),now(),:run_id,NULL)
                    ON CONFLICT (business_id,source_entity,source_id) DO UPDATE SET
                      source_cycle_id=EXCLUDED.source_cycle_id, source_tank_id=EXCLUDED.source_tank_id,
                      event_date=EXCLUDED.event_date, quantity=EXCLUDED.quantity, unit=EXCLUDED.unit, amount=EXCLUDED.amount,
                      payload=EXCLUDED.payload, synced_at=now(),
                      last_seen_sync_run_id=EXCLUDED.last_seen_sync_run_id, source_missing_since=NULL
                """), {"business_id":str(ctx.business_id),"entity":entity,"source_id":source_id,"run_id":str(run_id),
                    "cycle_id":source_cycle_id,"tank_id":tank_id,"event_date":event_date,
                    "quantity":quantity,"unit":unit,"amount":amount,"payload":json.dumps(row, default=str)})
                write_count += 1
                write_counts[entity] += 1

        # Validate per-entity counts so a mismatch identifies the affected source resource.
        _validate_sync_write_counts(read_counts, write_counts)

        # Complete source lists allow safe tombstoning; never delete history or allocations.
        mark_missing_source_records(
            db, ctx.business_id, run_id, entities.keys(), [str(lot["id"]) for lot in lots]
        )

        for lot in lots:
            source_id = str(lot["id"])
            cost = cost_snapshots[source_id]
            db.execute(text("""
                INSERT INTO biofloc_cycle_cost_snapshots
                (business_id,source_cycle_id,cycle_code,direct_cost,fingerling_cost,feed_cost,biofloc_input_cost,
                 other_direct_cost,tank_cost_unallocated,harvested_kg,sold_kg,cost_per_kg,estimated_cost_of_sales,source_payload,synced_at)
                VALUES (:business_id,:source_id,:code,:direct,:fingerlings,:feed,:biofloc,:other,:tank,:harvested,:sold,:perkg,:sales,
                        CAST(:payload AS jsonb),now())
                ON CONFLICT (business_id,source_cycle_id) DO UPDATE SET
                 cycle_code=EXCLUDED.cycle_code,direct_cost=EXCLUDED.direct_cost,fingerling_cost=EXCLUDED.fingerling_cost,
                 feed_cost=EXCLUDED.feed_cost,biofloc_input_cost=EXCLUDED.biofloc_input_cost,other_direct_cost=EXCLUDED.other_direct_cost,
                 tank_cost_unallocated=EXCLUDED.tank_cost_unallocated,harvested_kg=EXCLUDED.harvested_kg,sold_kg=EXCLUDED.sold_kg,
                 cost_per_kg=EXCLUDED.cost_per_kg,estimated_cost_of_sales=EXCLUDED.estimated_cost_of_sales,
                 source_payload=EXCLUDED.source_payload,synced_at=now()
            """), {"business_id":str(ctx.business_id),"source_id":source_id,"code":str(lot.get("codigo") or source_id),
                "direct":_number(cost.get("costo_directo_lote")) or 0,"fingerlings":_number(cost.get("alevinos")) or 0,
                "feed":_number(cost.get("alimento")) or 0,"biofloc":_number(cost.get("biofloc_insumos")) or 0,
                "other":max(Decimal("0"), (_number(cost.get("otros_costos_directos")) or Decimal("0")) - (_number(cost.get("biofloc_insumos")) or Decimal("0"))),"tank":_number(cost.get("costos_estanque_no_asignados")) or 0,
                "harvested":_number(cost.get("kg_cosechados")) or 0,"sold":_number(cost.get("kg_vendidos")) or 0,
                "perkg":_number(cost.get("costo_por_kg")),"sales":_number(cost.get("costo_ventas_estimado")) or 0,
                "payload":json.dumps(cost,default=str)})
            write_count += 1

        db.execute(text("""
            UPDATE integration_sync_runs SET status='SUCCEEDED',finished_at=now(),
              records_read=:read_count,records_written=:write_count
            WHERE id=:run_id
        """), {"read_count":read_count,"write_count":write_count,"run_id":str(run_id)})
        db.commit()
        return {"status":"SUCCEEDED","cycles_synced":len(lots),"records_read":read_count,
                "records_written":write_count,"message":"Datos operativos importados en modo espejo; no se generaron asientos contables."}
    except Exception as exc:
        db.rollback()
        safe_error = exc.detail if isinstance(exc, HTTPException) else f"Error interno de sincronización ({type(exc).__name__})."
        db.execute(text("""
            UPDATE integration_sync_runs SET status='FAILED',finished_at=now(),
              records_read=:read_count,records_written=:write_count,error_summary=:error
            WHERE id=:run_id
        """), {"read_count":read_count,"write_count":write_count,"error":str(safe_error)[:300],"run_id":str(run_id)})
        db.commit()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=502, detail=f"Falló la sincronización Biofloc: {type(exc).__name__}") from exc
    finally:
        # Session-level lock survives the commits above and is always released
        # before the request-scoped SQLAlchemy session returns to the pool.
        try:
            lock_connection.execute(
                text("SELECT pg_advisory_unlock(hashtextextended(:lock_key,0))"),
                {"lock_key": f"aquaconta-biofloc-sync:{ctx.business_id}"},
            )
            lock_connection.commit()
        except Exception:
            lock_connection.rollback()
        finally:
            lock_connection.close()


@router.get("/cycles/comparison", summary="Comparar costos y resultados contables entre ciclos")
def biofloc_cycles_comparison(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(text("""
        SELECT c.id, c.source_cycle_id, c.cycle_code, c.status, c.stocking_date, c.closing_date,
               s.direct_cost AS biofloc_direct_cost, s.harvested_kg, s.sold_kg,
               s.cost_per_kg AS biofloc_cost_per_kg, s.synced_at AS cost_snapshot_at,
               COALESCE(a.accounting_cost,0) AS accounting_posted_cost,
               COALESCE(a.accounting_revenue,0) AS accounting_posted_revenue,
               COALESCE(a.cost_of_sales,0) AS accounting_cost_of_sales
        FROM production_cycles_mirror c
        LEFT JOIN biofloc_cycle_cost_snapshots s
          ON s.business_id=c.business_id AND s.source_cycle_id=c.source_cycle_id
        LEFT JOIN LATERAL (
            SELECT
              SUM(CASE WHEN coa.account_type IN ('EXPENSE','PRODUCTION_COST','COST_OF_SALES')
                       THEN jl.debit-jl.credit ELSE 0 END) AS accounting_cost,
              SUM(CASE WHEN coa.account_type='REVENUE'
                       THEN jl.credit-jl.debit ELSE 0 END) AS accounting_revenue,
              SUM(CASE WHEN coa.account_type='COST_OF_SALES'
                       THEN jl.debit-jl.credit ELSE 0 END) AS cost_of_sales
            FROM journal_entry_lines jl
            JOIN journal_entries je ON je.business_id=jl.business_id AND je.id=jl.journal_entry_id
            JOIN accounting_vouchers v ON v.business_id=je.business_id AND v.id=je.voucher_id
            JOIN chart_of_accounts coa ON coa.business_id=jl.business_id AND coa.id=jl.account_id
            WHERE jl.business_id=c.business_id AND jl.production_cycle_id=c.id
              AND v.status IN ('POSTED','REVERSED')
        ) a ON TRUE
        WHERE c.business_id=:business_id
        ORDER BY c.stocking_date DESC NULLS LAST, c.cycle_code
    """), {"business_id": str(ctx.business_id)}).mappings().all()
    comparison = []
    for row in rows:
        cost = Decimal(str(row["accounting_posted_cost"] or 0))
        revenue = Decimal(str(row["accounting_posted_revenue"] or 0))
        gross_profit = revenue - Decimal(str(row["accounting_cost_of_sales"] or 0))
        net_result = revenue - cost
        sold = Decimal(str(row["sold_kg"] or 0))
        comparison.append({
            "id": str(row["id"]),
            "source_cycle_id": row["source_cycle_id"],
            "cycle_code": row["cycle_code"],
            "status": row["status"],
            "stocking_date": row["stocking_date"].isoformat() if row["stocking_date"] else None,
            "closing_date": row["closing_date"].isoformat() if row["closing_date"] else None,
            "biofloc_direct_cost": row["biofloc_direct_cost"],
            "harvested_kg": row["harvested_kg"],
            "sold_kg": row["sold_kg"],
            "biofloc_cost_per_kg": row["biofloc_cost_per_kg"],
            "accounting_posted_cost": cost,
            "accounting_posted_revenue": revenue,
            "accounting_gross_profit": gross_profit,
            "accounting_net_result": net_result,
            "accounting_net_margin_percent": (net_result / revenue * Decimal("100")).quantize(Decimal("0.01")) if revenue else None,
            "accounting_cost_per_kg_sold": _accounting_cost_per_kg_sold(Decimal(str(row["accounting_cost_of_sales"] or 0)), sold),
            "cost_snapshot_at": row["cost_snapshot_at"].isoformat() if row["cost_snapshot_at"] else None,
        })
    return {
        "cycles": comparison,
        "note": "Los costos directos espejo de Biofloc y los costos/ingresos contables se muestran por separado. No se suman entre sí para evitar doble contabilización. Los márgenes se calculan únicamente con movimientos contables vinculados al ciclo.",
    }


@router.get("/cycles/{source_cycle_id}/financial", summary="Perspectivas financieras acumulada, mensual y proyectada de un ciclo")
def biofloc_cycle_financial(
    source_cycle_id: str,
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    cycle = db.execute(text("""
        SELECT c.id, c.source_cycle_id, c.cycle_code, c.status, c.stocking_date, c.closing_date,
               COALESCE(
                 NULLIF(to_jsonb(c)->>'estimated_harvest_date','')::date,
                 NULLIF(l.payload->>'fecha_estimada_cosecha','')::date
               ) AS estimated_harvest_date,
               CURRENT_DATE AS today
        FROM production_cycles_mirror c
        LEFT JOIN biofloc_source_records l
          ON l.business_id=c.business_id
         AND l.source_entity='lotes'
         AND l.source_id=c.source_cycle_id
        WHERE c.business_id=:business_id AND c.source_cycle_id=:cycle_id
    """), {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id}).mappings().first()
    if not cycle:
        raise HTTPException(status_code=404, detail="No existe el ciclo sincronizado.")

    month_start = date.fromisoformat(month + "-01")
    if month_start.month == 12:
        month_end = date(month_start.year + 1, 1, 1)
    else:
        month_end = date(month_start.year, month_start.month + 1, 1)

    snapshot = db.execute(text("""
        SELECT direct_cost, fingerling_cost, feed_cost, biofloc_input_cost,
               other_direct_cost, tank_cost_unallocated, harvested_kg, sold_kg,
               cost_per_kg, synced_at
        FROM biofloc_cycle_cost_snapshots
        WHERE business_id=:business_id AND source_cycle_id=:cycle_id
    """), {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id}).mappings().first()

    accounting = db.execute(text("""
        SELECT
          COALESCE(SUM(CASE WHEN a.account_type IN ('EXPENSE','PRODUCTION_COST','COST_OF_SALES')
                            THEN jl.debit-jl.credit ELSE 0 END),0) AS cost_total,
          COALESCE(SUM(CASE WHEN a.account_type='COST_OF_SALES'
                            THEN jl.debit-jl.credit ELSE 0 END),0) AS cost_of_sales,
          COALESCE(SUM(CASE WHEN a.account_type='PRODUCTION_COST'
                            THEN jl.debit-jl.credit ELSE 0 END),0) AS production_cost,
          COALESCE(SUM(CASE WHEN a.account_type='EXPENSE'
                            THEN jl.debit-jl.credit ELSE 0 END),0) AS operating_expenses,
          COALESCE(SUM(CASE WHEN a.account_type='REVENUE'
                            THEN jl.credit-jl.debit ELSE 0 END),0) AS revenue_total,
          COALESCE(SUM(CASE WHEN je.entry_date>=:month_start AND je.entry_date<:month_end
                            AND a.account_type IN ('EXPENSE','PRODUCTION_COST','COST_OF_SALES')
                            THEN jl.debit-jl.credit ELSE 0 END),0) AS month_cost,
          COALESCE(SUM(CASE WHEN je.entry_date>=:month_start AND je.entry_date<:month_end
                            AND a.account_type='REVENUE'
                            THEN jl.credit-jl.debit ELSE 0 END),0) AS month_revenue
        FROM journal_entry_lines jl
        JOIN journal_entries je ON je.business_id=jl.business_id AND je.id=jl.journal_entry_id
        JOIN accounting_vouchers v ON v.business_id=je.business_id AND v.id=je.voucher_id
        JOIN chart_of_accounts a ON a.business_id=jl.business_id AND a.id=jl.account_id
        WHERE jl.business_id=:business_id AND jl.production_cycle_id=:mirror_id
          AND je.entry_date>=COALESCE(:stocking_date, DATE '1900-01-01')
          AND je.entry_date<=CURRENT_DATE
          AND v.status IN ('POSTED','REVERSED')
    """), {"business_id": str(ctx.business_id), "mirror_id": str(cycle["id"]),
           "stocking_date": cycle["stocking_date"],
           "month_start": month_start, "month_end": month_end}).mappings().one()

    # Cash actually paid through cash/bank accounts, restricted to vouchers
    # explicitly linked to this production cycle. Accrued costs remain separate.
    cash_paid = db.execute(text("""
        SELECT COALESCE(SUM(jl.credit-jl.debit),0) AS paid
        FROM journal_entry_lines jl
        JOIN journal_entries je ON je.business_id=jl.business_id AND je.id=jl.journal_entry_id
        JOIN accounting_vouchers v ON v.business_id=je.business_id AND v.id=je.voucher_id
        JOIN chart_of_accounts a ON a.business_id=jl.business_id AND a.id=jl.account_id
        WHERE jl.business_id=:business_id AND jl.production_cycle_id=:mirror_id
          AND a.code IN ('1101','1102')
          AND je.entry_date>=COALESCE(:stocking_date, DATE '1900-01-01')
          AND je.entry_date<=CURRENT_DATE
          AND v.status IN ('POSTED','REVERSED')
    """), {"business_id": str(ctx.business_id), "mirror_id": str(cycle["id"]),
           "stocking_date": cycle["stocking_date"]}).mappings().one()

    monthly_operational = db.execute(text("""
        SELECT COALESCE(SUM(amount),0) AS amount, COUNT(*)::int AS movements
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='movimientos_inventario'
          AND source_cycle_id=:cycle_id AND payload->>'tipo_movimiento_id'='2'
          AND event_date>=:month_start AND event_date<:month_end
    """), {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id,
           "month_start": month_start, "month_end": month_end}).mappings().one()

    monthly_biofloc_expenses = db.execute(text("""
        SELECT COALESCE(SUM(amount),0) AS amount, COUNT(*)::int AS movements
        FROM biofloc_source_records
        WHERE business_id=:business_id AND source_entity='gastos'
          AND source_cycle_id=:cycle_id
          AND event_date>=:month_start AND event_date<:month_end
    """), {"business_id": str(ctx.business_id), "cycle_id": source_cycle_id,
           "month_start": month_start, "month_end": month_end}).mappings().one()

    # Allocated general/tank Biofloc expenses remain operational mirror data.
    # Keep them separate from direct lot costs and posted accounting to prevent
    # double counting while making the cycle's allocated burden visible.
    allocated_expenses = db.execute(text("""
        SELECT COALESCE(SUM(a.amount),0) AS amount, COUNT(*)::int AS movements
        FROM biofloc_expense_allocations a
        JOIN biofloc_source_records e
          ON e.id=a.source_record_id AND e.business_id=a.business_id
         AND e.source_entity='gastos'
        WHERE a.business_id=:business_id AND a.target_cycle_id=:mirror_id
          AND e.event_date>=COALESCE(:stocking_date, DATE '1900-01-01')
          AND e.event_date<=CURRENT_DATE
    """), {"business_id": str(ctx.business_id), "mirror_id": str(cycle["id"]),
           "stocking_date": cycle["stocking_date"]}).mappings().one()

    monthly_allocated_expenses = db.execute(text("""
        SELECT COALESCE(SUM(a.amount),0) AS amount, COUNT(*)::int AS movements
        FROM biofloc_expense_allocations a
        JOIN biofloc_source_records e
          ON e.id=a.source_record_id AND e.business_id=a.business_id
         AND e.source_entity='gastos'
        WHERE a.business_id=:business_id AND a.target_cycle_id=:mirror_id
          AND e.event_date>=:month_start AND e.event_date<:month_end
    """), {"business_id": str(ctx.business_id), "mirror_id": str(cycle["id"]),
           "month_start": month_start, "month_end": month_end}).mappings().one()

    budgets = db.execute(text("""
        SELECT b.id, b.name, b.period_start, b.period_end,
               SUM(l.planned_amount) AS planned_amount,
               SUM(COALESCE(actual.amount,0)) AS actual_amount
        FROM financial_budgets b
        JOIN financial_budget_lines l
          ON l.business_id=b.business_id AND l.budget_id=b.id
        JOIN chart_of_accounts a
          ON a.business_id=l.business_id AND a.id=l.account_id
         AND a.account_type IN ('EXPENSE','PRODUCTION_COST','COST_OF_SALES')
        LEFT JOIN LATERAL (
            SELECT SUM(jl.debit-jl.credit) AS amount
            FROM journal_entry_lines jl
            JOIN journal_entries je ON je.business_id=jl.business_id AND je.id=jl.journal_entry_id
            JOIN accounting_vouchers v ON v.business_id=je.business_id AND v.id=je.voucher_id
            WHERE jl.business_id=l.business_id AND jl.account_id=l.account_id
              AND jl.production_cycle_id=l.production_cycle_id
              AND je.entry_date>=b.period_start
              AND je.entry_date<LEAST(b.period_end + 1, CURRENT_DATE + 1)
              AND v.status IN ('POSTED','REVERSED')
        ) actual ON TRUE
        WHERE b.business_id=:business_id AND b.status='ACTIVE'
          AND l.production_cycle_id=:mirror_id AND b.period_end>=CURRENT_DATE
        GROUP BY b.id,b.name,b.period_start,b.period_end
        ORDER BY b.period_start,b.name
    """), {"business_id": str(ctx.business_id), "mirror_id": str(cycle["id"])}).mappings().all()

    budget_items = []
    remaining_budget = Decimal("0")
    budget_coverage_end = None
    for row in budgets:
        planned = Decimal(str(row["planned_amount"] or 0))
        actual = Decimal(str(row["actual_amount"] or 0))
        remaining = max(Decimal("0"), planned - actual)
        remaining_budget += remaining
        budget_coverage_end = max(budget_coverage_end, row["period_end"]) if budget_coverage_end else row["period_end"]
        budget_items.append({
            "name": row["name"],
            "period_start": row["period_start"].isoformat(),
            "period_end": row["period_end"].isoformat(),
            "planned_amount": planned,
            "actual_posted": actual,
            "remaining": remaining,
        })

    direct = Decimal(str(snapshot["direct_cost"] or 0)) if snapshot else Decimal("0")
    month_operational = Decimal(str(monthly_operational["amount"] or 0))
    accounting_cost = Decimal(str(accounting["cost_total"] or 0))
    accounting_revenue = Decimal(str(accounting["revenue_total"] or 0))
    accounting_cost_of_sales = Decimal(str(accounting["cost_of_sales"] or 0))
    accounting_production_cost = Decimal(str(accounting["production_cost"] or 0))
    accounting_operating_expenses = Decimal(str(accounting["operating_expenses"] or 0))
    accounting_net_result = accounting_revenue - accounting_cost
    accounting_gross_profit = accounting_revenue - accounting_cost_of_sales
    accounting_net_margin = (accounting_net_result / accounting_revenue * Decimal("100")).quantize(Decimal("0.01")) if accounting_revenue else None
    accounting_gross_margin = (accounting_gross_profit / accounting_revenue * Decimal("100")).quantize(Decimal("0.01")) if accounting_revenue else None
    sold_kg = Decimal(str(snapshot["sold_kg"] or 0)) if snapshot else Decimal("0")
    accounting_cost_per_kg_sold = _accounting_cost_per_kg_sold(accounting_cost_of_sales, sold_kg)
    month_accounting_cost = Decimal(str(accounting["month_cost"] or 0))
    month_accounting_revenue = Decimal(str(accounting["month_revenue"] or 0))
    month_accounting_net_result = month_accounting_revenue - month_accounting_cost
    has_budget = bool(budget_items)
    harvest_target_date = cycle_harvest_target_date(
        cycle["stocking_date"], cycle["closing_date"], cycle["estimated_harvest_date"]
    )
    complete_through_harvest = has_continuous_budget_coverage(
        [(row["period_start"], row["period_end"]) for row in budgets],
        cycle["today"],
        harvest_target_date,
    )
    return {
        "cycle": {
            "id": str(cycle["id"]),
            "source_cycle_id": cycle["source_cycle_id"],
            "cycle_code": cycle["cycle_code"],
            "status": cycle["status"],
            "stocking_date": cycle["stocking_date"].isoformat() if cycle["stocking_date"] else None,
            "closing_date": cycle["closing_date"].isoformat() if cycle["closing_date"] else None,
            "estimated_harvest_date": cycle["estimated_harvest_date"].isoformat() if cycle["estimated_harvest_date"] else None,
        },
        "month": month,
        "accumulated": {
            "biofloc_direct_cost": direct,
            "accounting_posted_cost": accounting_cost,
            "accounting_cash_paid": Decimal(str(cash_paid["paid"] or 0)),
            "accounting_posted_revenue": accounting_revenue,
            "accounting_cost_of_sales": accounting_cost_of_sales,
            "accounting_production_cost": accounting_production_cost,
            "accounting_operating_expenses": accounting_operating_expenses,
            "accounting_gross_profit": accounting_gross_profit,
            "accounting_gross_margin_percent": accounting_gross_margin,
            "accounting_net_result": accounting_net_result,
            "accounting_net_margin_percent": accounting_net_margin,
            "accounting_cost_per_kg_sold": accounting_cost_per_kg_sold,
            "break_even_revenue": accounting_cost,
            "harvested_kg": snapshot["harvested_kg"] if snapshot else None,
            "sold_kg": snapshot["sold_kg"] if snapshot else None,
            "cost_per_kg": snapshot["cost_per_kg"] if snapshot else None,
            "cost_components": {
                "fingerlings": snapshot["fingerling_cost"] if snapshot else 0,
                "feed": snapshot["feed_cost"] if snapshot else 0,
                "biofloc_inputs": snapshot["biofloc_input_cost"] if snapshot else 0,
                "other_direct": snapshot["other_direct_cost"] if snapshot else 0,
                "tank_unallocated": snapshot["tank_cost_unallocated"] if snapshot else 0,
            },
            "allocated_biofloc_expenses": Decimal(str(allocated_expenses["amount"] or 0)),
            "allocated_biofloc_expense_movements": allocated_expenses["movements"],
            "cost_snapshot_at": snapshot["synced_at"].isoformat() if snapshot and snapshot["synced_at"] else None,
        },
        "monthly": {
            "biofloc_inventory_consumption": month_operational,
            "biofloc_issue_movements": monthly_operational["movements"],
            "biofloc_source_expenses": Decimal(str(monthly_biofloc_expenses["amount"] or 0)),
            "biofloc_source_expense_movements": monthly_biofloc_expenses["movements"],
            "biofloc_allocated_expenses": Decimal(str(monthly_allocated_expenses["amount"] or 0)),
            "biofloc_allocated_expense_movements": monthly_allocated_expenses["movements"],
            "accounting_posted_cost": month_accounting_cost,
            "accounting_posted_revenue": month_accounting_revenue,
            "accounting_net_result": month_accounting_net_result,
        },
        "projected": {
            "status": "BUDGET_AVAILABLE" if has_budget else "NO_ACTIVE_CYCLE_BUDGET",
            "active_cycle_budget_remaining": remaining_budget,
            "projected_total_cost_at_harvest": (accounting_cost + remaining_budget) if complete_through_harvest else None,
            "projection_basis": "Costos contables acumulados más saldo de presupuesto activo con cobertura continua hasta cosecha; no incluye ingresos futuros no presupuestados.",
            "budgets": budget_items,
            "budget_coverage_end": budget_coverage_end.isoformat() if budget_coverage_end else None,
            "cycle_closing_date": cycle["closing_date"].isoformat() if cycle["closing_date"] else None,
            "estimated_harvest_date": cycle["estimated_harvest_date"].isoformat() if cycle["estimated_harvest_date"] else None,
            "harvest_target_date": harvest_target_date.isoformat() if harvest_target_date else None,
            "complete_through_harvest": bool(has_budget and complete_through_harvest),
            "note": "La proyección usa únicamente presupuestos ACTIVOS asociados a este ciclo y descuenta su ejecución contable contabilizada. El costo operativo espejo de Biofloc se presenta por separado: no se suma automáticamente al gasto contable para evitar doble contabilización.",
        },
    }
