-- AquaConta initial accounting core. Validate in development before production.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE TABLE IF NOT EXISTS businesses (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 name VARCHAR(160) NOT NULL,
 base_currency CHAR(3) NOT NULL DEFAULT 'COP',
 timezone VARCHAR(64) NOT NULL DEFAULT 'America/Bogota',
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(id, base_currency)
);
CREATE TABLE IF NOT EXISTS accounting_periods (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 period_year SMALLINT NOT NULL CHECK(period_year BETWEEN 2000 AND 2200),
 period_month SMALLINT NOT NULL CHECK(period_month BETWEEN 1 AND 12),
 status VARCHAR(16) NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','REVIEW','CLOSED','REOPENED')),
 closed_at TIMESTAMPTZ,
 UNIQUE(business_id,period_year,period_month),
 UNIQUE(business_id,id)
);
CREATE TABLE IF NOT EXISTS chart_of_accounts (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 code VARCHAR(24) NOT NULL,
 name VARCHAR(160) NOT NULL,
 account_type VARCHAR(24) NOT NULL CHECK(account_type IN ('ASSET','LIABILITY','EQUITY','REVENUE','EXPENSE','PRODUCTION_COST','COST_OF_SALES')),
 normal_balance CHAR(1) NOT NULL CHECK(normal_balance IN ('D','C')),
 parent_id UUID,
 is_postable BOOLEAN NOT NULL DEFAULT TRUE,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 UNIQUE(business_id,code), UNIQUE(business_id,id),
 FOREIGN KEY(business_id,parent_id) REFERENCES chart_of_accounts(business_id,id)
);
CREATE TABLE IF NOT EXISTS production_cycles_mirror (
 id UUID PRIMARY KEY,
 business_id UUID NOT NULL REFERENCES businesses(id),
 source_cycle_id VARCHAR(100) NOT NULL,
 source_tank_id VARCHAR(100),
 cycle_code VARCHAR(80) NOT NULL,
 status VARCHAR(24) NOT NULL,
 stocking_date DATE,
 closing_date DATE,
 synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(business_id,source_cycle_id), UNIQUE(business_id,id)
);
CREATE TABLE IF NOT EXISTS accounting_vouchers (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 voucher_number BIGINT NOT NULL,
 voucher_type VARCHAR(24) NOT NULL CHECK(voucher_type IN ('GENERAL','RECEIPT','PAYMENT','TRANSFER','ADJUSTMENT','REVERSAL','CLOSING')),
 description TEXT NOT NULL,
 status VARCHAR(16) NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','POSTED','REVERSED','VOID')),
 source_system VARCHAR(40), source_event_id VARCHAR(120),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), posted_at TIMESTAMPTZ,
 UNIQUE(business_id,voucher_number), UNIQUE(business_id,id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_voucher_source_event
ON accounting_vouchers(source_system,source_event_id)
WHERE source_system IS NOT NULL AND source_event_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS journal_entries (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 voucher_id UUID NOT NULL,
 accounting_period_id UUID NOT NULL,
 entry_date DATE NOT NULL,
 description TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(business_id,id),
 FOREIGN KEY(business_id,voucher_id) REFERENCES accounting_vouchers(business_id,id),
 FOREIGN KEY(business_id,accounting_period_id) REFERENCES accounting_periods(business_id,id)
);
CREATE TABLE IF NOT EXISTS journal_entry_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL,
 journal_entry_id UUID NOT NULL,
 line_number SMALLINT NOT NULL CHECK(line_number>0),
 account_id UUID NOT NULL,
 production_cycle_id UUID,
 memo TEXT,
 debit NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK(debit>=0),
 credit NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK(credit>=0),
 CHECK((debit>0 AND credit=0) OR (credit>0 AND debit=0)),
 UNIQUE(journal_entry_id,line_number),
 FOREIGN KEY(business_id,journal_entry_id) REFERENCES journal_entries(business_id,id),
 FOREIGN KEY(business_id,account_id) REFERENCES chart_of_accounts(business_id,id),
 FOREIGN KEY(business_id,production_cycle_id) REFERENCES production_cycles_mirror(business_id,id)
);
CREATE INDEX IF NOT EXISTS idx_journal_entries_date ON journal_entries(business_id,entry_date);
CREATE INDEX IF NOT EXISTS idx_journal_lines_account ON journal_entry_lines(business_id,account_id);
CREATE INDEX IF NOT EXISTS idx_journal_lines_cycle ON journal_entry_lines(business_id,production_cycle_id);
