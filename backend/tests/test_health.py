from fastapi import HTTPException

from app.api.health import health, liveness


class HealthySession:
    def execute(self, _statement):
        return self

    def scalar_one(self):
        return 1


class UnavailableSession:
    def execute(self, _statement):
        from sqlalchemy.exc import OperationalError
        raise OperationalError("SELECT 1", {}, Exception("database unavailable"))


def test_liveness_does_not_depend_on_database():
    assert liveness()["status"] == "ok"


def test_readiness_confirms_database_connection():
    result = health(HealthySession())
    assert result["database"] == "ok"


def test_readiness_returns_503_when_database_is_unavailable():
    import pytest

    with pytest.raises(HTTPException) as exc:
        health(UnavailableSession())
    assert exc.value.status_code == 503
