import pytest
from fastapi import HTTPException

from app.api.integrations_biofloc import _validate_source_rows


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
