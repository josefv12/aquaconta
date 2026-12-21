-- Some live databases already carried the equivalent FK under the legacy
-- name fk_voucher_third_party. Keep one equivalent constraint only.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid='accounting_vouchers'::regclass
          AND conname='fk_voucher_third_party'
    ) AND EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid='accounting_vouchers'::regclass
          AND conname='accounting_vouchers_business_third_party_fkey'
    ) THEN
        ALTER TABLE accounting_vouchers
            DROP CONSTRAINT accounting_vouchers_business_third_party_fkey;
    END IF;
END $$;
