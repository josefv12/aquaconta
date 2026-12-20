-- Private object metadata for accounting voucher supporting documents.
CREATE TABLE IF NOT EXISTS voucher_documents (
    id UUID PRIMARY KEY,
    business_id UUID NOT NULL,
    voucher_id UUID NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    content_type VARCHAR(120) NOT NULL,
    size_bytes BIGINT NOT NULL,
    object_key VARCHAR(512) NOT NULL,
    uploaded_by UUID NOT NULL REFERENCES app_users(id),
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_voucher_documents_voucher
        FOREIGN KEY (business_id, voucher_id)
        REFERENCES accounting_vouchers(business_id, id),
    CONSTRAINT uq_voucher_documents_object UNIQUE (business_id, object_key),
    CONSTRAINT ck_voucher_documents_size CHECK (size_bytes > 0 AND size_bytes <= 10485760)
);
-- The table may predate this migration. Replace the legacy two-column
-- index with the ordered index used by the document listing endpoint.
DROP INDEX IF EXISTS ix_voucher_documents_voucher;
CREATE INDEX IF NOT EXISTS ix_voucher_documents_voucher
    ON voucher_documents(business_id, voucher_id, uploaded_at DESC);
