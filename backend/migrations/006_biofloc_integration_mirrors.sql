-- AquaConta: idempotent read-only mirrors for Biofloc operational data.
CREATE TABLE IF NOT EXISTS integration_sync_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id),
    source_system VARCHAR(40) NOT NULL,
    sync_type VARCHAR(40) NOT NULL,
    status VARCHAR(16) NOT NULL CHECK (status IN ('RUNNING','SUCCEEDED','FAILED','PARTIAL')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    records_read INTEGER NOT NULL DEFAULT 0 CHECK (records_read >= 0),
    records_written INTEGER NOT NULL DEFAULT 0 CHECK (records_written >= 0),
    error_summary TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_integration_sync_runs_business
    ON integration_sync_runs(business_id, started_at DESC);

CREATE TABLE IF NOT EXISTS biofloc_source_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id),
    source_entity VARCHAR(48) NOT NULL,
    source_id VARCHAR(120) NOT NULL,
    source_cycle_id VARCHAR(100),
    source_tank_id VARCHAR(100),
    event_date DATE,
    quantity NUMERIC(18,4),
    unit VARCHAR(32),
    amount NUMERIC(18,2),
    payload JSONB NOT NULL,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (business_id, source_entity, source_id)
);
CREATE INDEX IF NOT EXISTS idx_biofloc_source_records_cycle
    ON biofloc_source_records(business_id, source_cycle_id, source_entity);
CREATE INDEX IF NOT EXISTS idx_biofloc_source_records_entity_date
    ON biofloc_source_records(business_id, source_entity, event_date);

CREATE TABLE IF NOT EXISTS biofloc_cycle_cost_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id),
    source_cycle_id VARCHAR(100) NOT NULL,
    cycle_code VARCHAR(80) NOT NULL,
    direct_cost NUMERIC(18,2) NOT NULL DEFAULT 0,
    fingerling_cost NUMERIC(18,2) NOT NULL DEFAULT 0,
    feed_cost NUMERIC(18,2) NOT NULL DEFAULT 0,
    biofloc_input_cost NUMERIC(18,2) NOT NULL DEFAULT 0,
    other_direct_cost NUMERIC(18,2) NOT NULL DEFAULT 0,
    tank_cost_unallocated NUMERIC(18,2) NOT NULL DEFAULT 0,
    harvested_kg NUMERIC(18,3) NOT NULL DEFAULT 0,
    sold_kg NUMERIC(18,3) NOT NULL DEFAULT 0,
    cost_per_kg NUMERIC(18,2),
    estimated_cost_of_sales NUMERIC(18,2) NOT NULL DEFAULT 0,
    source_payload JSONB NOT NULL,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (business_id, source_cycle_id)
);
CREATE INDEX IF NOT EXISTS idx_biofloc_cycle_cost_snapshots_cycle
    ON biofloc_cycle_cost_snapshots(business_id, source_cycle_id);

INSERT INTO schema_migrations(version, name)
VALUES ('006', 'biofloc_integration_mirrors')
ON CONFLICT (version) DO NOTHING;
