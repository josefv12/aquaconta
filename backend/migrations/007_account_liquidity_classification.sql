ALTER TABLE chart_of_accounts ADD COLUMN IF NOT EXISTS liquidity_classification VARCHAR(16), ADD COLUMN IF NOT EXISTS is_inventory BOOLEAN NOT NULL DEFAULT FALSE;
UPDATE chart_of_accounts SET liquidity_classification=CASE WHEN account_type='ASSET' AND LEFT(code,2) IN ('11','12','13','14') THEN 'CURRENT' WHEN account_type='LIABILITY' AND LEFT(code,2)='21' THEN 'CURRENT' WHEN account_type IN ('ASSET','LIABILITY') THEN 'NON_CURRENT' ELSE NULL END WHERE liquidity_classification IS NULL;
UPDATE chart_of_accounts SET is_inventory=TRUE WHERE account_type='ASSET' AND LEFT(code,2)='13' AND is_inventory=FALSE;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_chart_accounts_liquidity_classification') THEN
  ALTER TABLE chart_of_accounts ADD CONSTRAINT ck_chart_accounts_liquidity_classification CHECK (liquidity_classification IS NULL OR liquidity_classification IN ('CURRENT','NON_CURRENT'));
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='ck_chart_accounts_liquidity_scope') THEN
  ALTER TABLE chart_of_accounts ADD CONSTRAINT ck_chart_accounts_liquidity_scope CHECK (account_type IN ('ASSET','LIABILITY') OR (liquidity_classification IS NULL AND is_inventory=FALSE));
 END IF;
END $$;