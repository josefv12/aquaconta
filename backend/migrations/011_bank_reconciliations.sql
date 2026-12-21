-- Bank statement reconciliation sessions and statement lines.
CREATE TABLE IF NOT EXISTS bank_reconciliations (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL,
 account_id UUID NOT NULL,
 period_start DATE NOT NULL,
 period_end DATE NOT NULL,
 opening_balance NUMERIC(18,2) NOT NULL,
 closing_balance NUMERIC(18,2) NOT NULL,
 status VARCHAR(16) NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','RECONCILED')),
 notes VARCHAR(1000),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 reconciled_at TIMESTAMPTZ,
 UNIQUE(business_id,id),
 FOREIGN KEY(business_id,account_id) REFERENCES chart_of_accounts(business_id,id),
 CHECK(period_end>=period_start)
);
CREATE INDEX IF NOT EXISTS idx_bank_reconciliations_account_period
 ON bank_reconciliations(business_id,account_id,period_start,period_end);
CREATE TABLE IF NOT EXISTS bank_statement_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL,
 reconciliation_id UUID NOT NULL,
 transaction_date DATE NOT NULL,
 description VARCHAR(500) NOT NULL,
 reference VARCHAR(120),
 amount NUMERIC(18,2) NOT NULL CHECK(amount<>0),
 matched_journal_line_id UUID REFERENCES journal_entry_lines(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(business_id,id),
 FOREIGN KEY(business_id,reconciliation_id) REFERENCES bank_reconciliations(business_id,id)
);
CREATE INDEX IF NOT EXISTS idx_bank_statement_lines_reconciliation
 ON bank_statement_lines(business_id,reconciliation_id,transaction_date);
CREATE UNIQUE INDEX IF NOT EXISTS uq_bank_statement_matched_journal_line
 ON bank_statement_lines(matched_journal_line_id) WHERE matched_journal_line_id IS NOT NULL;
