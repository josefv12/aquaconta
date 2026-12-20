-- Explicit, traceable reversal references for posted accounting vouchers.
ALTER TABLE accounting_vouchers ADD COLUMN IF NOT EXISTS reversal_of_voucher_id UUID;
DO $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='accounting_vouchers'::regclass AND conname='accounting_vouchers_business_reversal_fkey') THEN
  ALTER TABLE accounting_vouchers ADD CONSTRAINT accounting_vouchers_business_reversal_fkey
   FOREIGN KEY (business_id,reversal_of_voucher_id) REFERENCES accounting_vouchers(business_id,id);
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='accounting_vouchers'::regclass AND conname='accounting_vouchers_reversal_type_check') THEN
  ALTER TABLE accounting_vouchers ADD CONSTRAINT accounting_vouchers_reversal_type_check
   CHECK (reversal_of_voucher_id IS NULL OR voucher_type='REVERSAL');
 END IF;
END $$;
CREATE UNIQUE INDEX IF NOT EXISTS uq_accounting_voucher_reversal
 ON accounting_vouchers(business_id,reversal_of_voucher_id) WHERE reversal_of_voucher_id IS NOT NULL;
