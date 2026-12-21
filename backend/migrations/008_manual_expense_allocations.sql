CREATE TABLE IF NOT EXISTS biofloc_expense_allocations (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 source_record_id UUID NOT NULL REFERENCES biofloc_source_records(id),
 target_cycle_id UUID NOT NULL,
 amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
 notes TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CONSTRAINT fk_expense_alloc_cycle FOREIGN KEY (business_id,target_cycle_id) REFERENCES production_cycles_mirror(business_id,id),
 CONSTRAINT uq_expense_alloc_source_cycle UNIQUE (business_id,source_record_id,target_cycle_id)
);
CREATE INDEX IF NOT EXISTS idx_expense_alloc_business_cycle ON biofloc_expense_allocations(business_id,target_cycle_id);
CREATE INDEX IF NOT EXISTS idx_expense_alloc_source ON biofloc_expense_allocations(business_id,source_record_id);