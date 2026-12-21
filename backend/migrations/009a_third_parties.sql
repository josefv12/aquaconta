-- Third-party registry used by vouchers, receivables/payables and loans.
-- Kept as a supplemental 009a migration so it runs before migration 010,
-- which creates foreign keys to this table.
CREATE TABLE IF NOT EXISTS third_parties (
    id UUID PRIMARY KEY,
    business_id UUID NOT NULL REFERENCES businesses(id),
    party_type VARCHAR(20) NOT NULL,
    display_name VARCHAR(180) NOT NULL,
    document_type VARCHAR(20),
    document_number VARCHAR(40),
    email VARCHAR(254),
    phone VARCHAR(40),
    address TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_third_parties_business_id UNIQUE (business_id, id),
    CONSTRAINT uq_third_parties_document UNIQUE (business_id, document_type, document_number),
    CONSTRAINT ck_third_parties_type CHECK (party_type IN ('CUSTOMER','SUPPLIER','EMPLOYEE','OTHER'))
);

CREATE INDEX IF NOT EXISTS ix_third_parties_business_name
    ON third_parties(business_id, display_name);
