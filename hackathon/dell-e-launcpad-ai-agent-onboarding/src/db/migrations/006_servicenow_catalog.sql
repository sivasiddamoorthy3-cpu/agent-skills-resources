-- LaunchPad AI Agent for Onboarding
-- Migration 006: ServiceNow Service Catalog & Access Requests
-- Integrates the onboarding-launchpad MVP service catalog

-- Service Catalog: defines requestable services (Confluence, GitHub, Jira, etc.)
CREATE TABLE IF NOT EXISTS sn_service_catalog (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    icon VARCHAR(50) DEFAULT 'box',
    category VARCHAR(50) DEFAULT 'application',
    servicenow_catalog_item VARCHAR(100) NOT NULL,
    servicenow_item_sys_id VARCHAR(64),
    environment_url VARCHAR(255),
    request_template JSONB NOT NULL,
    display_config JSONB,
    user_editable_fields TEXT[] DEFAULT '{}',
    active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Access Requests: tracks ServiceNow ticket submissions
CREATE TABLE IF NOT EXISTS sn_access_requests (
    id SERIAL PRIMARY KEY,
    requester_id VARCHAR(100) NOT NULL,
    service_id INTEGER REFERENCES sn_service_catalog(id) ON DELETE CASCADE,
    ticket_id VARCHAR(50),
    ritm_id VARCHAR(50),
    status VARCHAR(20) CHECK (status IN ('requested', 'in_progress', 'completed', 'failed')) DEFAULT 'requested',
    servicenow_state VARCHAR(50),
    request_payload JSONB,
    response_payload JSONB,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sn_access_requests_requester ON sn_access_requests(requester_id);
CREATE INDEX IF NOT EXISTS idx_sn_access_requests_service ON sn_access_requests(service_id);
CREATE INDEX IF NOT EXISTS idx_sn_access_requests_status ON sn_access_requests(status);

-- Ensure unique constraint exists so ON CONFLICT works
DO $$ BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_sn_service_catalog_name'
    ) THEN
        ALTER TABLE sn_service_catalog ADD CONSTRAINT uq_sn_service_catalog_name UNIQUE (name);
    END IF;
END $$;

-- Seed the 3 MVP services from access-steps.md
INSERT INTO sn_service_catalog (
    name, description, icon, category, servicenow_catalog_item,
    servicenow_item_sys_id, environment_url, request_template
) VALUES
(
    'Confluence',
    'Wiki and documentation platform for team collaboration. Required for accessing DCM Architecture docs, Developer Getting Started guides, and team knowledge bases.',
    'book-open',
    'application',
    'Confluence-TechOps',
    'mock-sys-id-confluence-001',
    'confluence.cec.lab.emc.com',
    '{
        "sysparm_quantity": 1,
        "variables": {
            "application_name": "Confluence-TechOps",
            "action_requested": "Access Request",
            "action_request_type": "New Account (Dell Internal)",
            "select_environment": "confluence.cec.lab.emc.com",
            "watchlist": "{{manager_sys_id}}"
        }
    }'
),
(
    'GitHub',
    'Source code repository and version control. Required for accessing DCM organization repos, code reviews, and CI/CD pipelines.',
    'git-branch',
    'application',
    'Github-TechOps',
    'mock-sys-id-github-001',
    'https://eos2git.cec.lab.emc.com/',
    '{
        "sysparm_quantity": 1,
        "variables": {
            "application_name": "Github-TechOps",
            "action_requested": "Access Request",
            "application_url": "https://eos2git.cec.lab.emc.com/",
            "watchlist": "{{manager_sys_id}}"
        }
    }'
),
(
    'Jira',
    'Project tracking and issue management. Required for sprint boards, story tracking, and team task management.',
    'layout-dashboard',
    'application',
    'Jira-TechOps',
    'mock-sys-id-jira-001',
    'jira.cec.lab.emc.com',
    '{
        "sysparm_quantity": 1,
        "variables": {
            "application_name": "Jira-TechOps",
            "action_requested": "Access Request",
            "action_request_type": "New Account (Dell Internal)",
            "select_environment": "jira.cec.lab.emc.com",
            "watchlist": "{{manager_sys_id}}"
        }
    }'
)
ON CONFLICT (name) DO NOTHING;
