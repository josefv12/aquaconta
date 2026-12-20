import pytest
from pydantic import ValidationError
from app.api.periods import AccountingPeriodCreate


def test_accounting_period_create_accepts_valid_month():
    payload = AccountingPeriodCreate(year=2026, month=12)
    assert payload.year == 2026
    assert payload.month == 12


@pytest.mark.parametrize("year,month", [(1999, 12), (2201, 1), (2026, 0), (2026, 13)])
def test_accounting_period_create_rejects_out_of_range_dates(year, month):
    with pytest.raises(ValidationError):
        AccountingPeriodCreate(year=year, month=month)
