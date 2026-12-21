from uuid import uuid4

from app.api.deps import AuthContext
from app.api.integrations_biofloc import biofloc_expenses


class EmptyMappings:
    def all(self):
        return []


class EmptyExpenseSession:
    def execute(self, _query, _params=None):
        return self

    def mappings(self):
        return EmptyMappings()


def test_biofloc_expenses_endpoint_returns_empty_totals_without_source_expenses():
    ctx = AuthContext(
        user_id=uuid4(),
        business_id=uuid4(),
        role="OWNER",
        email="owner@example.test",
    )

    result = biofloc_expenses(ctx, EmptyExpenseSession())

    assert result["items"] == []
    assert result["totals"]["count"] == 0
    assert result["totals"]["total"] == 0
    assert result["totals"]["allocated"] == 0
    assert result["totals"]["unallocated"] == 0
