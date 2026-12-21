-- Scope source-event idempotency to each business.
-- The previous index was global and incorrectly prevented two businesses
-- from recording the same source event identifier.
DROP INDEX IF EXISTS uq_voucher_source_event;

CREATE UNIQUE INDEX uq_voucher_source_event
ON accounting_vouchers(business_id, source_system, source_event_id)
WHERE source_system IS NOT NULL AND source_event_id IS NOT NULL;
