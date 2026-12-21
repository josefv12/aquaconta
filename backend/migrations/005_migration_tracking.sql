-- Track schema migrations applied to the independent AquaConta database.
CREATE TABLE IF NOT EXISTS schema_migrations (
    version VARCHAR(32) PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO schema_migrations(version, name)
VALUES
    ('001', 'initial_accounting_core'),
    ('002', 'accounting_integrity'),
    ('003', 'authentication'),
    ('004', 'posted_entry_immutability'),
    ('005', 'migration_tracking')
ON CONFLICT (version) DO NOTHING;
