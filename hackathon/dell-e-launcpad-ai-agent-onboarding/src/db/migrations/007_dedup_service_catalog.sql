-- LaunchPad AI Agent for Onboarding
-- Migration 007: De-duplicate sn_service_catalog and add UNIQUE constraint
--
-- The original seed INSERT in 006 used ON CONFLICT DO NOTHING without a
-- unique constraint on `name`, so re-runs inserted duplicate Confluence,
-- GitHub, and Jira rows.  This migration removes duplicates (keeping the
-- row with the lowest id) and ensures the UNIQUE constraint exists.

-- Step 1: Remove duplicate rows, keeping the row with the smallest id
DELETE FROM sn_service_catalog
WHERE id NOT IN (
    SELECT MIN(id) FROM sn_service_catalog GROUP BY name
);

-- Step 2: Add unique constraint if not already present (idempotent)
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_sn_service_catalog_name'
    ) THEN
        ALTER TABLE sn_service_catalog ADD CONSTRAINT uq_sn_service_catalog_name UNIQUE (name);
    END IF;
END $$;
