-- Configure explicit liquidity and inventory attributes for chart accounts.
ALTER TABLE chart_of_accounts
    ADD COLUMN liquidity_classification VARCHAR(16),
    ADD COLUMN is_inventory BOOLEAN NOT NULL DEFAULT FALSE;

-- Preserve the previous PUC-based behavior for existing accounts as a one-time backfill.
UPDATE chart_of_accounts
SET liquidity_classification = CASE
    WHEN account_type = 'ASSET' AND LEFT(code, 2) IN ('11', '12', '13', '14') THEN 'CURRENT'
    WHEN account_type = 'LIABILITY' AND LEFT(code, 2) = '21' THEN 'CURRENT'
    WHEN account_type IN ('ASSET', 'LIABILITY') THEN 'NON_CURRENT'
    ELSE NULL
END;

-- Existing inventory accounts in the default chart use the 13xx group.
UPDATE chart_of_accounts
SET is_inventory = TRUE
WHERE account_type = 'ASSET' AND LEFT(code, 2) = '13';

ALTER TABLE chart_of_accounts
    ADD CONSTRAINT ck_chart_accounts_liquidity_classification
    CHECK (liquidity_classification IS NULL OR liquidity_classification IN ('CURRENT', 'NON_CURRENT'));

ALTER TABLE chart_of_accounts
    ADD CONSTRAINT ck_chart_accounts_liquidity_scope
    CHECK (
        account_type IN ('ASSET', 'LIABILITY')
        OR (liquidity_classification IS NULL AND is_inventory = FALSE)
    );
