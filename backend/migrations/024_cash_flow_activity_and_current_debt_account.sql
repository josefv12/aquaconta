-- Explicit cash-flow activity classification and current financial liabilities.
ALTER TABLE chart_of_accounts
    ADD COLUMN IF NOT EXISTS cash_flow_activity VARCHAR(16);

UPDATE chart_of_accounts
SET cash_flow_activity = CASE
    WHEN account_type = 'EQUITY' THEN 'FINANCING'
    WHEN account_type = 'ASSET' AND LEFT(code, 2) = '15' THEN 'INVESTING'
    WHEN account_type = 'LIABILITY' AND LEFT(code, 2) = '22' THEN 'FINANCING'
    ELSE 'OPERATING'
END
WHERE cash_flow_activity IS NULL;

ALTER TABLE chart_of_accounts
    ALTER COLUMN cash_flow_activity SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_chart_accounts_cash_flow_activity'
    ) THEN
        ALTER TABLE chart_of_accounts
            ADD CONSTRAINT ck_chart_accounts_cash_flow_activity
            CHECK (cash_flow_activity IN ('OPERATING', 'INVESTING', 'FINANCING'));
    END IF;
END $$;

-- Separate current portion of long-term financial obligations.
INSERT INTO chart_of_accounts
    (business_id, code, name, account_type, normal_balance, parent_id,
     liquidity_classification, is_inventory, cash_flow_activity, is_postable, is_active)
SELECT b.id, '2103', 'Obligaciones financieras corrientes', 'LIABILITY', 'C',
       parent.id, 'CURRENT', FALSE, 'FINANCING', TRUE, TRUE
FROM businesses b
LEFT JOIN chart_of_accounts parent
  ON parent.business_id = b.id AND parent.code = '2'
WHERE NOT EXISTS (
    SELECT 1 FROM chart_of_accounts existing
    WHERE existing.business_id = b.id AND existing.code = '2103'
);

INSERT INTO schema_migrations(version, name)
VALUES ('024', 'cash_flow_activity_and_current_debt_account')
ON CONFLICT (version) DO NOTHING;
