from app.db.migrate import PATTERN


def test_migration_pattern_supports_supplemental_ordered_versions():
    assert PATTERN.match("009_scope_voucher_source_events_by_business.sql")
    assert PATTERN.match("009a_third_parties.sql")
    assert PATTERN.match("018_voucher_documents.sql")
    assert not PATTERN.match("009ab_invalid.sql")
