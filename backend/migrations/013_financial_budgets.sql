-- Period and account/cycle based financial budgets.
CREATE TABLE IF NOT EXISTS financial_budgets (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), business_id UUID NOT NULL,
 name VARCHAR(180) NOT NULL, period_start DATE NOT NULL, period_end DATE NOT NULL,
 status VARCHAR(16) NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','ACTIVE','CLOSED')),
 notes VARCHAR(1000), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(business_id,id), CHECK(period_end>=period_start),
 FOREIGN KEY(business_id) REFERENCES businesses(id)
);
CREATE INDEX IF NOT EXISTS idx_financial_budgets_period ON financial_budgets(business_id,period_start,period_end,status);
CREATE TABLE IF NOT EXISTS financial_budget_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(), business_id UUID NOT NULL,
 budget_id UUID NOT NULL, account_id UUID NOT NULL, production_cycle_id UUID,
 planned_amount NUMERIC(18,2) NOT NULL CHECK(planned_amount>0),
 notes VARCHAR(500), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE(business_id,id),
 FOREIGN KEY(business_id,budget_id) REFERENCES financial_budgets(business_id,id),
 FOREIGN KEY(business_id,account_id) REFERENCES chart_of_accounts(business_id,id),
 FOREIGN KEY(business_id,production_cycle_id) REFERENCES production_cycles_mirror(business_id,id)
);
CREATE INDEX IF NOT EXISTS idx_financial_budget_lines_budget ON financial_budget_lines(business_id,budget_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_financial_budget_line_scope ON financial_budget_lines(business_id,budget_id,account_id,COALESCE(production_cycle_id,'00000000-0000-0000-0000-000000000000'::uuid));
