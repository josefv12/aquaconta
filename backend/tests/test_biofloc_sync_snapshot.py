import pytest
from fastapi import HTTPException

from app.api.integrations_biofloc import (
    _count_source_records,
    _record_values,
    _validate_source_rows,
    _validate_sync_write_counts,
)


def test_validate_source_rows_accepts_empty_complete_snapshot():
    assert _validate_source_rows([], "gastos") == []


def test_validate_source_rows_accepts_source_id_and_product_id_fallback():
    rows = [{"id": 10, "nombre": "Alimento"}, {"producto_id": 20, "nombre": "Melaza"}]
    assert _validate_source_rows(rows, "productos") == rows


@pytest.mark.parametrize(
    "rows",
    [
        None,
        {},
        "not-a-list",
        [None],
        ["not-an-object"],
        [{"nombre": "sin identificador"}],
        [{"id": 1}, {"id": 1}],
        [{"producto_id": 4}, {"id": 4}],
    ],
)
def test_validate_source_rows_rejects_incomplete_or_ambiguous_snapshots(rows):
    with pytest.raises(HTTPException) as exc:
        _validate_source_rows(rows, "gastos")
    assert exc.value.status_code == 502


def test_expense_keeps_direct_lot_reference_when_lot_is_missing_from_latest_snapshot():
    values = _record_values(
        "gastos",
        {"id": 701, "lote_id": 999, "estanque_id": 12, "fecha": "2026-12-20", "valor": "150.00"},
        cycle_by_id={},
        reference_cycle_by_key={},
        product_units={},
    )
    assert values[1] == "999"
    assert values[2] == "12"


def test_record_values_rejects_a_row_without_source_identifier():
    with pytest.raises(HTTPException) as exc:
        _record_values(
            "gastos", {"valor": "10.00"}, cycle_by_id={},
            reference_cycle_by_key={}, product_units={},
        )
    assert exc.value.status_code == 502


def test_sync_read_count_counts_each_source_entity_row_once():
    entities = {
        "lotes": [{"id": 2}],
        "productos": [{"producto_id": 1}, {"producto_id": 2}],
        "gastos": [],
        "ventas": [{"id": 9}],
    }
    assert _count_source_records(entities) == 4


def test_sync_write_counts_rejects_dropped_source_rows_with_entity_diagnostic():
    with pytest.raises(HTTPException) as exc:
        _validate_sync_write_counts(
            {"biometrias": 12, "gastos": 3},
            {"biometrias": 12, "gastos": 2},
        )
    assert exc.value.status_code == 502
    assert "gastos: 2/3" in exc.value.detail


def test_sync_write_counts_accepts_complete_entity_snapshots():
    _validate_sync_write_counts(
        {"biometrias": 12, "gastos": 3},
        {"biometrias": 12, "gastos": 3},
    )



@pytest.mark.parametrize(
    ("timestamp", "expected"),
    [
        ("2026-11-29T00:32:00Z", "2026-11-28"),
        ("2026-12-10T00:02:00Z", "2026-12-09"),
        ("2026-12-08T23:50:00Z", "2026-12-08"),
    ],
)
def test_source_event_timestamp_is_normalized_to_bogota_calendar_date(timestamp, expected):
    values = _record_values(
        "alimentaciones",
        {"id": 63, "lote_id": 2, "fecha_hora": timestamp, "cantidad": "2.2"},
        cycle_by_id={},
        reference_cycle_by_key={},
        product_units={},
    )
    assert values[3].isoformat() == expected


def test_source_date_only_is_preserved_as_business_date():
    values = _record_values(
        "alimentaciones",
        {"id": 64, "lote_id": 2, "fecha": "2026-11-28", "cantidad": "2.2"},
        cycle_by_id={},
        reference_cycle_by_key={},
        product_units={},
    )
    assert values[3].isoformat() == "2026-11-28"
