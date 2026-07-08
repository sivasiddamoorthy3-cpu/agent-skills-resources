-- LaunchPad AI Agent for Onboarding
-- Migration 003: Sample Entitlement Matrix Seed Data

-- Remove any existing duplicates first (keep lowest id)
DELETE FROM entitlement_matrix
WHERE id NOT IN (
  SELECT MIN(id) FROM entitlement_matrix
  GROUP BY role, business_unit, team, resource_type, resource_id
);

-- Add unique constraint to prevent future duplicates (idempotent)
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'uq_entitlement_role_bu_team_resource'
  ) THEN
    ALTER TABLE entitlement_matrix
      ADD CONSTRAINT uq_entitlement_role_bu_team_resource
      UNIQUE (role, business_unit, team, resource_type, resource_id);
  END IF;
END $$;

INSERT INTO entitlement_matrix (role, business_unit, team, resource_type, resource_id, access_level, approval_required, duration_days, is_active)
VALUES
  -- Backend Engineer - Cloud BU - Platform Team
  ('backend-engineer', 'cloud', 'platform', 'iam_group',      'cloud-engineers',          'member', FALSE, NULL, TRUE),
  ('backend-engineer', 'cloud', 'platform', 'iam_group',      'github-users',             'member', FALSE, NULL, TRUE),
  ('backend-engineer', 'cloud', 'platform', 'github_repo',    'platform-api',             'write',  FALSE, NULL, TRUE),
  ('backend-engineer', 'cloud', 'platform', 'github_repo',    'platform-infra',           'read',   FALSE, NULL, TRUE),
  ('backend-engineer', 'cloud', 'platform', 'github_repo',    'platform-prod-config',     'read',   TRUE,  NULL, TRUE),
  ('backend-engineer', 'cloud', 'platform', 'nexus_vm',       'dev-ubuntu-standard',      'owner',  FALSE, NULL, TRUE),
  ('backend-engineer', 'cloud', 'platform', 'teams_channel',  'cloud-platform-team',      'member', FALSE, NULL, TRUE),
  ('backend-engineer', 'cloud', 'platform', 'teams_channel',  'cloud-engineering-all',    'member', FALSE, NULL, TRUE),

  -- Data Engineer - Analytics BU - Data Team
  ('data-engineer', 'analytics', 'data', 'iam_group',         'analytics-engineers',      'member', FALSE, NULL, TRUE),
  ('data-engineer', 'analytics', 'data', 'iam_group',         'github-users',             'member', FALSE, NULL, TRUE),
  ('data-engineer', 'analytics', 'data', 'github_repo',       'data-pipelines',           'write',  FALSE, NULL, TRUE),
  ('data-engineer', 'analytics', 'data', 'github_repo',       'data-models',              'write',  FALSE, NULL, TRUE),
  ('data-engineer', 'analytics', 'data', 'github_repo',       'analytics-prod-db',        'read',   TRUE,  NULL, TRUE),
  ('data-engineer', 'analytics', 'data', 'nexus_vm',          'dev-ubuntu-standard',      'owner',  FALSE, NULL, TRUE),
  ('data-engineer', 'analytics', 'data', 'teams_channel',     'analytics-team',           'member', FALSE, NULL, TRUE),

  -- DevOps Engineer - Cloud BU - Infrastructure Team
  ('devops-engineer', 'cloud', 'infrastructure', 'iam_group', 'devops-engineers',         'member', FALSE, NULL, TRUE),
  ('devops-engineer', 'cloud', 'infrastructure', 'iam_group', 'infra-admin',              'member', TRUE,  NULL, TRUE),
  ('devops-engineer', 'cloud', 'infrastructure', 'github_repo','platform-infra',          'write',  FALSE, NULL, TRUE),
  ('devops-engineer', 'cloud', 'infrastructure', 'github_repo','helm-charts',             'write',  FALSE, NULL, TRUE),
  ('devops-engineer', 'cloud', 'infrastructure', 'github_repo','terraform-modules',       'write',  TRUE,  NULL, TRUE),
  ('devops-engineer', 'cloud', 'infrastructure', 'nexus_vm',  'dev-ubuntu-standard',      'owner',  FALSE, NULL, TRUE),
  ('devops-engineer', 'cloud', 'infrastructure', 'teams_channel','cloud-infra-team',      'member', FALSE, NULL, TRUE),
  ('devops-engineer', 'cloud', 'infrastructure', 'teams_channel','cloud-engineering-all', 'member', FALSE, NULL, TRUE)
ON CONFLICT ON CONSTRAINT uq_entitlement_role_bu_team_resource DO NOTHING;
