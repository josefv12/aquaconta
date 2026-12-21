-- Document-level receivables/payables and payment applications.
CREATE TABLE IF NOT EXISTS financial_documents (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), business_id UUID NOT NULL,
 kind VARCHAR(12) NOT NULL CHECK(kind IN ('RECEIVABLE','PAYABLE')),
 third_party_id UUID NOT NULL, source_voucher_id UUID NOT NULL,
 document_number VARCHAR(120) NOT NULL, issue_date DATE NOT NULL, due_date DATE NOT NULL,
 original_amount NUMERIC(18,2) NOT NULL CHECK(original_amount > 0),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), CHECK(due_date >= issue_date),
 UNIQUE(business_id,id), UNIQUE(business_id,source_voucher_id), UNIQUE(business_id,kind,document_number),
 FOREIGN KEY(business_id,third_party_id) REFERENCES third_parties(business_id,id),
 FOREIGN KEY(business_id,source_voucher_id) REFERENCES accounting_vouchers(business_id,id)
);
CREATE INDEX IF NOT EXISTS idx_financial_documents_due ON financial_documents(business_id,kind,due_date);
CREATE TABLE IF NOT EXISTS payment_applications (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), business_id UUID NOT NULL,
 financial_document_id UUID NOT NULL, payment_voucher_id UUID NOT NULL,
 amount NUMERIC(18,2) NOT NULL CHECK(amount > 0), applied_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 memo VARCHAR(500), UNIQUE(business_id,id),
 FOREIGN KEY(business_id,financial_document_id) REFERENCES financial_documents(business_id,id),
 FOREIGN KEY(business_id,payment_voucher_id) REFERENCES accounting_vouchers(business_id,id)
);
CREATE INDEX IF NOT EXISTS idx_payment_applications_document ON payment_applications(business_id,financial_document_id);
CREATE INDEX IF NOT EXISTS idx_payment_applications_voucher ON payment_applications(business_id,payment_voucher_id);
