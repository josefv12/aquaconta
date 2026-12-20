-- Financial loan registry, amortization schedule and payment applications.
CREATE TABLE IF NOT EXISTS financial_loans (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), business_id UUID NOT NULL,
 lender_third_party_id UUID NOT NULL, disbursement_voucher_id UUID NOT NULL,
 contract_reference VARCHAR(120) NOT NULL, disbursement_date DATE NOT NULL, first_due_date DATE NOT NULL,
 principal_amount NUMERIC(18,2) NOT NULL CHECK(principal_amount>0),
 annual_interest_rate NUMERIC(7,4) NOT NULL CHECK(annual_interest_rate>=0 AND annual_interest_rate<=100),
 term_months SMALLINT NOT NULL CHECK(term_months BETWEEN 1 AND 360),
 monthly_payment NUMERIC(18,2) NOT NULL CHECK(monthly_payment>0),
 status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','PAID','CLOSED')),
 notes VARCHAR(1000), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(business_id,id), UNIQUE(business_id,disbursement_voucher_id),
 FOREIGN KEY(business_id,lender_third_party_id) REFERENCES third_parties(business_id,id),
 FOREIGN KEY(business_id,disbursement_voucher_id) REFERENCES accounting_vouchers(business_id,id),
 CHECK(first_due_date>=disbursement_date)
);
CREATE INDEX IF NOT EXISTS idx_financial_loans_business_status ON financial_loans(business_id,status);
CREATE TABLE IF NOT EXISTS financial_loan_installments (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), business_id UUID NOT NULL,
 loan_id UUID NOT NULL, installment_number SMALLINT NOT NULL,
 due_date DATE NOT NULL, opening_balance NUMERIC(18,2) NOT NULL,
 principal_due NUMERIC(18,2) NOT NULL CHECK(principal_due>0),
 interest_due NUMERIC(18,2) NOT NULL CHECK(interest_due>=0),
 total_due NUMERIC(18,2) NOT NULL CHECK(total_due>0),
 UNIQUE(business_id,id), UNIQUE(business_id,loan_id,id), UNIQUE(business_id,loan_id,installment_number),
 FOREIGN KEY(business_id,loan_id) REFERENCES financial_loans(business_id,id)
);
CREATE INDEX IF NOT EXISTS idx_financial_loan_installments_due ON financial_loan_installments(business_id,due_date);
CREATE TABLE IF NOT EXISTS loan_payment_applications (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), business_id UUID NOT NULL,
 loan_id UUID NOT NULL, installment_id UUID NOT NULL, payment_voucher_id UUID NOT NULL,
 principal_amount NUMERIC(18,2) NOT NULL CHECK(principal_amount>=0),
 interest_amount NUMERIC(18,2) NOT NULL CHECK(interest_amount>=0),
 applied_at TIMESTAMPTZ NOT NULL DEFAULT now(), memo VARCHAR(500),
 UNIQUE(business_id,id),
 FOREIGN KEY(business_id,loan_id) REFERENCES financial_loans(business_id,id),
 FOREIGN KEY(business_id,loan_id,installment_id) REFERENCES financial_loan_installments(business_id,loan_id,id),
 FOREIGN KEY(business_id,payment_voucher_id) REFERENCES accounting_vouchers(business_id,id),
 CHECK(principal_amount+interest_amount>0)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_loan_payment_voucher_once ON loan_payment_applications(business_id,payment_voucher_id);
CREATE INDEX IF NOT EXISTS idx_loan_payment_installment ON loan_payment_applications(business_id,installment_id);
