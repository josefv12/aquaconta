-- Un comprobante de egreso representa un único pago de cuota.
-- Evita aplicar el mismo movimiento contable más de una vez, incluso entre obligaciones.
ALTER TABLE loan_payment_applications
    ADD CONSTRAINT uq_loan_payment_applications_business_voucher
    UNIQUE (business_id, payment_voucher_id);
