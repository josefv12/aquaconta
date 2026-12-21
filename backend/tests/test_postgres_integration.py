"""PostgreSQL integration tests; enabled in CI against an ephemeral database."""
from concurrent.futures import ThreadPoolExecutor
import os
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.api.auth import LOGIN_LIMIT, _login_email_hash, _register_login_attempt
from app.api.integrations_biofloc import mark_missing_source_records


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not configured")
engine = create_engine(DATABASE_URL, pool_pre_ping=True) if DATABASE_URL else None


@pytest.fixture
def db_transaction():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def test_postgres_login_limit_blocks_after_ten_and_resets_after_window():
    email = f"rate-limit-{uuid4()}@example.test"
    key = _login_email_hash(email)
    try:
        with Session(engine) as db:
            for _ in range(LOGIN_LIMIT - 1):
                assert _register_login_attempt(db, email) == key
            with pytest.raises(HTTPException) as exc:
                _register_login_attempt(db, email)
            assert exc.value.status_code == 429
            row = db.execute(
                text("SELECT attempts, blocked_until > now() AS blocked FROM auth_login_rate_limits WHERE email_hash=:key"),
                {"key": key},
            ).mappings().one()
            assert row["attempts"] == LOGIN_LIMIT
            assert row["blocked"] is True
            db.execute(
                text("UPDATE auth_login_rate_limits SET window_started_at=now()-interval '16 minutes',blocked_until=NULL WHERE email_hash=:key"),
                {"key": key},
            )
            db.commit()
            _register_login_attempt(db, email)
            row = db.execute(
                text("SELECT attempts,blocked_until FROM auth_login_rate_limits WHERE email_hash=:key"),
                {"key": key},
            ).mappings().one()
            assert row["attempts"] == 1
            assert row["blocked_until"] is None
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM auth_login_rate_limits WHERE email_hash=:key"), {"key": key})


def test_postgres_login_limit_prunes_stale_hashes():
    stale_email = f"stale-limit-{uuid4()}@example.test"
    active_email = f"active-limit-{uuid4()}@example.test"
    stale_key = _login_email_hash(stale_email)
    with Session(engine) as db:
        db.execute(text("""
            INSERT INTO auth_login_rate_limits(email_hash,window_started_at,attempts,updated_at)
            VALUES (:key,now()-interval '2 days',3,now()-interval '2 days')
        """), {"key": stale_key})
        db.commit()
        _register_login_attempt(db, active_email)
        assert db.execute(
            text("SELECT COUNT(*) FROM auth_login_rate_limits WHERE email_hash=:key"),
            {"key": stale_key},
        ).scalar_one() == 0
        db.execute(
            text("DELETE FROM auth_login_rate_limits WHERE email_hash=:key"),
            {"key": _login_email_hash(active_email)},
        )
        db.commit()
def test_postgres_login_limit_is_atomic_under_concurrent_requests():
    email = f"concurrent-limit-{uuid4()}@example.test"
    key = _login_email_hash(email)

    def attempt(_):
        with Session(engine) as db:
            try:
                _register_login_attempt(db, email)
                return "allowed"
            except HTTPException as exc:
                assert exc.status_code == 429
                return "blocked"

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(attempt, range(14)))
        with Session(engine) as db:
            row = db.execute(
                text("SELECT attempts,blocked_until > now() AS blocked FROM auth_login_rate_limits WHERE email_hash=:key"),
                {"key": key},
            ).mappings().one()
        assert outcomes.count("allowed") == LOGIN_LIMIT - 1
        assert outcomes.count("blocked") == 14 - (LOGIN_LIMIT - 1)
        assert row["attempts"] == LOGIN_LIMIT
        assert row["blocked"] is True
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM auth_login_rate_limits WHERE email_hash=:key"), {"key": key})


def test_biofloc_tombstones_preserve_missing_rows_and_clear_when_source_returns(db_transaction):
    db = db_transaction
    business_id, cycle_id, run_id, old_run_id = [uuid4() for _ in range(4)]
    db.execute(
        text("INSERT INTO businesses(id,name) VALUES (:id,'E2E tombstone fixture')"),
        {"id": str(business_id)},
    )
    db.execute(
        text("INSERT INTO integration_sync_runs(id,business_id,source_system,sync_type,status) VALUES (:id,:business,'BIOFLOC','TEST','SUCCEEDED')"),
        {"id": str(run_id), "business": str(business_id)},
    )
    db.execute(
        text("INSERT INTO production_cycles_mirror(id,business_id,source_cycle_id,cycle_code,status) VALUES (:id,:business,'TEST-CYCLE','TEST-CYCLE','ACTIVO')"),
        {"id": str(cycle_id), "business": str(business_id)},
    )
    db.execute(
        text("INSERT INTO biofloc_source_records(business_id,source_entity,source_id,payload,last_seen_sync_run_id) VALUES (:business,'productos','TEST-PRODUCT','{}'::jsonb,:old_run)"),
        {"business": str(business_id), "old_run": str(old_run_id)},
    )

    mark_missing_source_records(db, business_id, run_id, ["productos", "lotes"], [])
    product = db.execute(
        text("SELECT source_missing_since IS NOT NULL AS missing FROM biofloc_source_records WHERE business_id=:business AND source_entity='productos'"),
        {"business": str(business_id)},
    ).mappings().one()
    cycle = db.execute(
        text("SELECT source_missing_since IS NOT NULL AS missing FROM production_cycles_mirror WHERE id=:id"),
        {"id": str(cycle_id)},
    ).mappings().one()
    assert product["missing"] is True
    assert cycle["missing"] is True

    db.execute(
        text("INSERT INTO biofloc_source_records(business_id,source_entity,source_id,payload,last_seen_sync_run_id) VALUES (:business,'lotes','TEST-CYCLE','{}'::jsonb,:run)"),
        {"business": str(business_id), "run": str(run_id)},
    )
    db.execute(
        text("UPDATE biofloc_source_records SET last_seen_sync_run_id=:run,source_missing_since=NULL WHERE business_id=:business AND source_entity='productos'"),
        {"run": str(run_id), "business": str(business_id)},
    )
    mark_missing_source_records(db, business_id, run_id, ["productos", "lotes"], ["TEST-CYCLE"])

    product = db.execute(
        text("SELECT source_missing_since IS NULL AS restored FROM biofloc_source_records WHERE business_id=:business AND source_entity='productos'"),
        {"business": str(business_id)},
    ).mappings().one()
    cycle = db.execute(
        text("SELECT source_missing_since IS NULL AS restored FROM production_cycles_mirror WHERE id=:id"),
        {"id": str(cycle_id)},
    ).mappings().one()
    assert product["restored"] is True
    assert cycle["restored"] is True


def test_biofloc_sync_advisory_lock_serializes_same_business():
    lock_key = f"aquaconta-biofloc-sync:{uuid4()}"
    lock_sql = text("SELECT pg_try_advisory_lock(hashtextextended(:lock_key,0))")
    unlock_sql = text("SELECT pg_advisory_unlock(hashtextextended(:lock_key,0))")
    first = engine.connect()
    second = engine.connect()
    first_locked = False
    second_locked = False
    try:
        first_locked = bool(first.execute(lock_sql, {"lock_key": lock_key}).scalar_one())
        first.commit()
        second_locked = bool(second.execute(lock_sql, {"lock_key": lock_key}).scalar_one())
        second.commit()
        assert first_locked is True
        assert second_locked is False

        assert first.execute(unlock_sql, {"lock_key": lock_key}).scalar_one() is True
        first.commit()
        second_locked = bool(second.execute(lock_sql, {"lock_key": lock_key}).scalar_one())
        second.commit()
        assert second_locked is True
    finally:
        if first_locked:
            try:
                first.execute(unlock_sql, {"lock_key": lock_key})
                first.commit()
            except Exception:
                first.rollback()
        if second_locked:
            try:
                second.execute(unlock_sql, {"lock_key": lock_key})
                second.commit()
            except Exception:
                second.rollback()
        first.close()
        second.close()
