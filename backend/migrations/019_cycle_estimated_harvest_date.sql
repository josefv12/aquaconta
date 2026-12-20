-- Preserve Biofloc's computed harvest estimate in AquaConta's read-only cycle mirror.
ALTER TABLE production_cycles_mirror
    ADD COLUMN IF NOT EXISTS estimated_harvest_date DATE;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'ck_production_cycles_estimated_harvest_date'
          AND conrelid = 'public.production_cycles_mirror'::regclass
    ) THEN
        ALTER TABLE production_cycles_mirror
            ADD CONSTRAINT ck_production_cycles_estimated_harvest_date
            CHECK (
                estimated_harvest_date IS NULL
                OR stocking_date IS NULL
                OR estimated_harvest_date >= stocking_date
            );
    END IF;
END $$;
