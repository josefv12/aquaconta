-- Preserve historical mirror rows when a complete Biofloc snapshot no longer
-- returns them. Missing source records are flagged, never deleted or detached
-- from existing accounting allocations.
ALTER TABLE biofloc_source_records
    ADD COLUMN IF NOT EXISTS last_seen_sync_run_id UUID,
    ADD COLUMN IF NOT EXISTS source_missing_since TIMESTAMPTZ;

ALTER TABLE production_cycles_mirror
    ADD COLUMN IF NOT EXISTS source_missing_since TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS ix_biofloc_source_records_missing
    ON biofloc_source_records(business_id, source_entity, source_missing_since)
    WHERE source_missing_since IS NOT NULL;

INSERT INTO schema_migrations(version, name)
VALUES ('021', 'biofloc_source_tombstones')
ON CONFLICT (version) DO NOTHING;
