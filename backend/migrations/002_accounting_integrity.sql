-- Integrity rules for accounting entries. Apply after 001_initial_core.sql.
CREATE UNIQUE INDEX IF NOT EXISTS uq_journal_entry_one_per_voucher
ON journal_entries(business_id, voucher_id);

CREATE OR REPLACE FUNCTION aquaconta_assert_posted_entry_balanced()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_entry_id UUID;
    v_status VARCHAR(16);
    v_debit NUMERIC(18,2);
    v_credit NUMERIC(18,2);
    v_count BIGINT;
BEGIN
    IF TG_OP = 'DELETE' THEN
        v_entry_id := OLD.journal_entry_id;
    ELSE
        v_entry_id := NEW.journal_entry_id;
    END IF;

    SELECT v.status INTO v_status
    FROM journal_entries je
    JOIN accounting_vouchers v
      ON v.business_id = je.business_id AND v.id = je.voucher_id
    WHERE je.id = v_entry_id;

    IF v_status = 'POSTED' THEN
        SELECT COALESCE(SUM(debit),0), COALESCE(SUM(credit),0), COUNT(*)
          INTO v_debit, v_credit, v_count
        FROM journal_entry_lines
        WHERE journal_entry_id = v_entry_id;

        IF v_count < 2 OR v_debit <> v_credit OR v_debit <= 0 THEN
            RAISE EXCEPTION 'El asiento contabilizado debe tener al menos dos líneas y débitos iguales a créditos.';
        END IF;
    END IF;

    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_posted_entry_balance ON journal_entry_lines;
CREATE CONSTRAINT TRIGGER trg_posted_entry_balance
AFTER INSERT OR UPDATE OR DELETE ON journal_entry_lines
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION aquaconta_assert_posted_entry_balanced();

CREATE OR REPLACE FUNCTION aquaconta_validate_voucher_posting()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_entry RECORD;
    v_debit NUMERIC(18,2);
    v_credit NUMERIC(18,2);
    v_count BIGINT;
    v_period_status VARCHAR(16);
    v_period_year SMALLINT;
    v_period_month SMALLINT;
BEGIN
    IF NEW.status = 'POSTED' AND OLD.status IS DISTINCT FROM 'POSTED' THEN
        IF NEW.posted_at IS NULL THEN
            NEW.posted_at := now();
        END IF;

        SELECT COUNT(*) INTO v_count
        FROM journal_entries
        WHERE business_id = NEW.business_id AND voucher_id = NEW.id;

        IF v_count <> 1 THEN
            RAISE EXCEPTION 'Un comprobante debe tener exactamente un asiento contable.';
        END IF;

        FOR v_entry IN
            SELECT je.id, je.entry_date, je.accounting_period_id
            FROM journal_entries je
            WHERE je.business_id = NEW.business_id AND je.voucher_id = NEW.id
        LOOP
            SELECT status, period_year, period_month
              INTO v_period_status, v_period_year, v_period_month
            FROM accounting_periods
            WHERE business_id = NEW.business_id AND id = v_entry.accounting_period_id;

            IF v_period_status NOT IN ('OPEN','REOPENED') THEN
                RAISE EXCEPTION 'No se puede contabilizar en un periodo que no está abierto.';
            END IF;

            IF EXTRACT(YEAR FROM v_entry.entry_date)::SMALLINT <> v_period_year
               OR EXTRACT(MONTH FROM v_entry.entry_date)::SMALLINT <> v_period_month THEN
                RAISE EXCEPTION 'La fecha del asiento no corresponde al periodo contable seleccionado.';
            END IF;

            SELECT COALESCE(SUM(debit),0), COALESCE(SUM(credit),0), COUNT(*)
              INTO v_debit, v_credit, v_count
            FROM journal_entry_lines
            WHERE journal_entry_id = v_entry.id;

            IF v_count < 2 OR v_debit <= 0 OR v_debit <> v_credit THEN
                RAISE EXCEPTION 'El asiento no está balanceado o no tiene suficientes líneas.';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM journal_entry_lines l
                JOIN chart_of_accounts a
                  ON a.business_id = l.business_id AND a.id = l.account_id
                WHERE l.business_id = NEW.business_id
                  AND l.journal_entry_id = v_entry.id
                  AND (a.is_active = FALSE OR a.is_postable = FALSE)
            ) THEN
                RAISE EXCEPTION 'El asiento contiene cuentas inactivas o no imputables.';
            END IF;
        END LOOP;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_voucher_posting ON accounting_vouchers;
CREATE TRIGGER trg_validate_voucher_posting
BEFORE UPDATE OF status ON accounting_vouchers
FOR EACH ROW EXECUTE FUNCTION aquaconta_validate_voucher_posting();
