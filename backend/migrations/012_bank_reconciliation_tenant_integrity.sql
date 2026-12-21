-- Enforce tenant scope for bank statement matches at the database level.
DO $$
BEGIN
 IF NOT EXISTS (
  SELECT 1 FROM pg_constraint
  WHERE conrelid='journal_entry_lines'::regclass
    AND conname='uq_journal_entry_lines_business_id_id'
 ) THEN
  ALTER TABLE journal_entry_lines
   ADD CONSTRAINT uq_journal_entry_lines_business_id_id UNIQUE (business_id,id);
 END IF;
END $$;
ALTER TABLE bank_statement_lines
 DROP CONSTRAINT IF EXISTS bank_statement_lines_matched_journal_line_id_fkey;
ALTER TABLE bank_statement_lines
 ADD CONSTRAINT bank_statement_lines_business_journal_line_fkey
 FOREIGN KEY (business_id,matched_journal_line_id)
 REFERENCES journal_entry_lines(business_id,id);
