-- Shared PostgreSQL-backed login throttling across Render instances.
-- Store only a SHA-256 digest of the normalized email, not the address itself.
CREATE TABLE IF NOT EXISTS auth_login_rate_limits (
    email_hash CHAR(64) PRIMARY KEY,
    window_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts SMALLINT NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    blocked_until TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_auth_login_rate_limits_updated
    ON auth_login_rate_limits(updated_at);
