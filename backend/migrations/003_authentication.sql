-- Authentication and business membership. Apply after 001 and 002.
CREATE TABLE IF NOT EXISTS app_users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(254) NOT NULL,
    full_name VARCHAR(160) NOT NULL,
    password_hash TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_app_users_email_lower ON app_users(LOWER(email));

CREATE TABLE IF NOT EXISTS business_memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id),
    user_id UUID NOT NULL REFERENCES app_users(id),
    role VARCHAR(24) NOT NULL CHECK(role IN ('OWNER','ADMIN','ACCOUNTANT','VIEWER')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(business_id,user_id),
    UNIQUE(business_id,id)
);
CREATE INDEX IF NOT EXISTS idx_memberships_user ON business_memberships(user_id) WHERE is_active = TRUE;
