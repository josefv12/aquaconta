-- Secure user activation and least-privilege integration operator.
ALTER TABLE business_memberships
  DROP CONSTRAINT IF EXISTS business_memberships_role_check;
ALTER TABLE business_memberships
  ADD CONSTRAINT business_memberships_role_check
  CHECK (role IN ('OWNER','ADMIN','ACCOUNTANT','VIEWER','INTEGRATION_OPERATOR'));

CREATE TABLE IF NOT EXISTS user_activation_invites (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id),
    user_id UUID NOT NULL REFERENCES app_users(id),
    token_hash CHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,
    created_by UUID NOT NULL REFERENCES app_users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (business_id, user_id, id)
);
CREATE INDEX IF NOT EXISTS idx_user_activation_invites_active
  ON user_activation_invites (business_id, user_id, expires_at)
  WHERE used_at IS NULL AND revoked_at IS NULL;

-- Keep the integration-only role away from every financial write path.
