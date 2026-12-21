-- Version the voucher metadata used by the API and its auxiliary ledgers.
-- These columns existed in the live database but were missing from the
-- reproducible migration chain, which broke clean database provisioning.
ALTER TABLE accounting_vouchers
    ADD COLUMN IF NOT EXISTS third_party_id UUID,
    ADD COLUMN IF NOT EXISTS external_reference VARCHAR(120);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid='accounting_vouchers'::regclass
          AND conname='accounting_vouchers_business_third_party_fkey'
    ) THEN
        ALTER TABLE accounting_vouchers
            ADD CONSTRAINT accounting_vouchers_business_third_party_fkey
            FOREIGN KEY (business_id, third_party_id)
            REFERENCES third_parties(business_id, id);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_accounting_vouchers_third_party
    ON accounting_vouchers(business_id, third_party_id)
    WHERE third_party_id IS NOT NULL;
