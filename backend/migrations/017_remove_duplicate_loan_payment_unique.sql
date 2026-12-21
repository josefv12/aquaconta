-- Migration 014 already creates uq_loan_payment_voucher_once on
-- (business_id, payment_voucher_id). Migration 016 added an equivalent
-- UNIQUE constraint with a second index. Keep the original protection and
-- remove only the redundant index introduced by migration 016.
ALTER TABLE loan_payment_applications
    DROP CONSTRAINT IF EXISTS uq_loan_payment_applications_business_voucher;
