from pathlib import Path

from app.db.migrate import PATTERN


def test_migration_pattern_supports_supplemental_ordered_versions():
    assert PATTERN.match("009_scope_voucher_source_events_by_business.sql")
    assert PATTERN.match("009a_third_parties.sql")
    assert PATTERN.match("018_voucher_documents.sql")
    assert not PATTERN.match("009ab_invalid.sql")


def test_voucher_documents_migration_replaces_legacy_index_definition():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "018_voucher_documents.sql"
    ).read_text(encoding="utf-8")

    drop_position = migration.index("DROP INDEX IF EXISTS ix_voucher_documents_voucher")
    create_position = migration.index("CREATE INDEX IF NOT EXISTS ix_voucher_documents_voucher")

    assert drop_position < create_position
    assert "ON voucher_documents(business_id, voucher_id, uploaded_at DESC)" in migration



def test_cycle_estimated_harvest_migration_adds_nullable_date_column():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "019_cycle_estimated_harvest_date.sql"
    ).read_text(encoding="utf-8")

    assert "ADD COLUMN IF NOT EXISTS estimated_harvest_date DATE" in migration
    assert "ck_production_cycles_estimated_harvest_date" in migration
