-- Protect posted accounting records. Corrections must use reversal/adjustment vouchers.
CREATE OR REPLACE FUNCTION aquaconta_prevent_posted_line_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_entry_id UUID;
    v_status VARCHAR(16);
BEGIN
    IF TG_OP IN ('UPDATE','DELETE') THEN
        SELECT v.status INTO v_status
        FROM journal_entries je
        JOIN accounting_vouchers v ON v.business_id = je.business_id AND v.id = je.voucher_id
        WHERE je.id = OLD.journal_entry_id;
        IF v_status IN ('POSTED','REVERSED') THEN
            RAISE EXCEPTION 'No se pueden modificar líneas de un comprobante contabilizado. Registre un reverso o ajuste.';
        END IF;
    END IF;
    IF TG_OP IN ('INSERT','UPDATE') THEN
        SELECT v.status INTO v_status
        FROM journal_entries je
        JOIN accounting_vouchers v ON v.business_id = je.business_id AND v.id = je.voucher_id
        WHERE je.id = NEW.journal_entry_id;
        IF v_status IN ('POSTED','REVERSED') THEN
            RAISE EXCEPTION 'No se pueden modificar líneas de un comprobante contabilizado. Registre un reverso o ajuste.';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_prevent_posted_line_mutation ON journal_entry_lines;
CREATE TRIGGER trg_prevent_posted_line_mutation
BEFORE INSERT OR UPDATE OR DELETE ON journal_entry_lines
FOR EACH ROW EXECUTE FUNCTION aquaconta_prevent_posted_line_mutation();

CREATE OR REPLACE FUNCTION aquaconta_prevent_posted_entry_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    v_status VARCHAR(16);
BEGIN
    SELECT status INTO v_status
    FROM accounting_vouchers
    WHERE business_id = OLD.business_id AND id = OLD.voucher_id;

    IF v_status IN ('POSTED','REVERSED') THEN
        RAISE EXCEPTION 'No se puede modificar un asiento contabilizado. Registre un reverso o ajuste.';
    END IF;

    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_prevent_posted_entry_mutation ON journal_entries;
CREATE TRIGGER trg_prevent_posted_entry_mutation
BEFORE UPDATE OR DELETE ON journal_entries
FOR EACH ROW EXECUTE FUNCTION aquaconta_prevent_posted_entry_mutation();

CREATE OR REPLACE FUNCTION aquaconta_prevent_posted_voucher_edit()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.status IN ('POSTED','REVERSED') THEN
        IF NEW.business_id IS DISTINCT FROM OLD.business_id
           OR NEW.voucher_number IS DISTINCT FROM OLD.voucher_number
           OR NEW.voucher_type IS DISTINCT FROM OLD.voucher_type
           OR NEW.description IS DISTINCT FROM OLD.description
           OR NEW.source_system IS DISTINCT FROM OLD.source_system
           OR NEW.source_event_id IS DISTINCT FROM OLD.source_event_id
           OR NEW.created_at IS DISTINCT FROM OLD.created_at
           OR NEW.posted_at IS DISTINCT FROM OLD.posted_at
           OR (OLD.status = 'REVERSED' AND NEW.status IS DISTINCT FROM OLD.status)
           OR (OLD.status = 'POSTED' AND NEW.status NOT IN ('POSTED','REVERSED')) THEN
            RAISE EXCEPTION 'Un comprobante contabilizado es inmutable; use un reverso o ajuste.';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_prevent_posted_voucher_edit ON accounting_vouchers;
CREATE TRIGGER trg_prevent_posted_voucher_edit
BEFORE UPDATE ON accounting_vouchers
FOR EACH ROW EXECUTE FUNCTION aquaconta_prevent_posted_voucher_edit();
