from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.api.auth import _login_email_hash, _register_login_attempt


class _Mappings:
    def __init__(self, row):
        self.row = row

    def one(self):
        return self.row


class _Result:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return _Mappings(self.row)


class _Database:
    def __init__(self, row):
        self.row = row
        self.commits = 0
        self.statement = None
        self.params = None

    def execute(self, statement, params=None):
        self.statement = str(statement)
        self.params = params
        return _Result(self.row)

    def commit(self):
        self.commits += 1


def test_login_rate_limit_key_is_normalized_and_does_not_store_email():
    assert _login_email_hash(" Owner@Example.Test ") == _login_email_hash("owner@example.test")
    assert _login_email_hash("owner@example.test") != "owner@example.test"
    assert len(_login_email_hash("owner@example.test")) == 64


def test_login_rate_limit_persists_attempt_atomically():
    db = _Database({"attempts": 1, "blocked_until": None})
    key = _register_login_attempt(db, "owner@example.test")
    assert key == _login_email_hash("owner@example.test")
    assert db.commits == 1
    assert "ON CONFLICT" in db.statement
    assert db.params["limit"] == 10


def test_login_rate_limit_returns_retry_after_when_blocked():
    blocked_until = datetime.now(timezone.utc) + timedelta(seconds=90)
    db = _Database({"attempts": 10, "blocked_until": blocked_until})
    with pytest.raises(HTTPException) as exc:
        _register_login_attempt(db, "owner@example.test")
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) > 0
    assert db.commits == 1
