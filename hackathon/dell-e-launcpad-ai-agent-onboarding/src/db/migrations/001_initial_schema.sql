-- LaunchPad AI Agent for Onboarding
-- Migration 001: Initial Schema

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Entitlement Matrix: role/BU/team → access rules
CREATE TABLE IF NOT EXISTS entitlement_matrix (
    id SERIAL PRIMARY KEY,
    role VARCHAR(50) NOT NULL,
    business_unit VARCHAR(50) NOT NULL,
    team VARCHAR(50),
    resource_type VARCHAR(30) NOT NULL,       -- 'iam_group', 'github_repo', 'nexus_vm', 'teams_channel'
    resource_id VARCHAR(100) NOT NULL,
    access_level VARCHAR(20) NOT NULL,         -- 'read', 'write', 'admin', 'member'
    approval_required BOOLEAN DEFAULT FALSE,
    duration_days INTEGER,                     -- NULL = permanent
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Onboarding Sessions: one per new hire onboarding event
CREATE TABLE IF NOT EXISTS onboarding_sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    employee_id VARCHAR(50) NOT NULL,
    email VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL,
    business_unit VARCHAR(50) NOT NULL,
    team VARCHAR(50),
    status VARCHAR(30) DEFAULT 'INITIATED',    -- state machine states
    dry_run BOOLEAN DEFAULT FALSE,
    correlation_id UUID NOT NULL DEFAULT uuid_generate_v4(),
    started_at TIMESTAMP DEFAULT NOW(),
    completed_at TIMESTAMP,
    created_by VARCHAR(100),
    archived BOOLEAN DEFAULT FALSE
);

-- Audit Log: immutable append-only log of all actions
CREATE TABLE IF NOT EXISTS audit_log (
    id SERIAL PRIMARY KEY,
    session_id UUID REFERENCES onboarding_sessions(id),
    action VARCHAR(100) NOT NULL,
    actor VARCHAR(100) NOT NULL,
    actor_type VARCHAR(20) NOT NULL,           -- 'agent', 'manager', 'system'
    target_resource VARCHAR(200) NOT NULL,
    target_system VARCHAR(50) NOT NULL,        -- 'iam', 'github', 'nexus', 'teams'
    status VARCHAR(20) NOT NULL,               -- 'success', 'failed', 'rolled_back', 'simulated'
    details JSONB,
    rollback_ref INTEGER REFERENCES audit_log(id),
    correlation_id UUID NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Approval Requests: HITL approval workflow
CREATE TABLE IF NOT EXISTS approval_requests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID REFERENCES onboarding_sessions(id),
    resource_type VARCHAR(30) NOT NULL,
    resource_id VARCHAR(100) NOT NULL,
    access_level VARCHAR(20) NOT NULL,
    justification TEXT,
    approver_email VARCHAR(255) NOT NULL,
    escalation_level INTEGER DEFAULT 1,
    status VARCHAR(20) DEFAULT 'pending',      -- 'pending', 'approved', 'rejected', 'escalated', 'expired'
    decided_at TIMESTAMP,
    decision_note TEXT,
    expires_at TIMESTAMP NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

-- Provisioning Tasks: individual provisioning steps with idempotency
CREATE TABLE IF NOT EXISTS provisioning_tasks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id UUID REFERENCES onboarding_sessions(id),
    task_type VARCHAR(50) NOT NULL,            -- 'iam_group', 'github_repo', 'nexus_vm', 'teams_channel', 'ssh_key'
    target_system VARCHAR(50) NOT NULL,
    target_resource VARCHAR(200) NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',      -- 'pending', 'in_progress', 'completed', 'failed', 'rolled_back', 'simulated'
    is_critical BOOLEAN DEFAULT TRUE,
    idempotency_key VARCHAR(200) NOT NULL,
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    error_message TEXT,
    result JSONB,                              -- stores provisioning result (e.g., vm_id, repo_url)
    compensation_action JSONB,                 -- rollback instructions
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    CONSTRAINT uq_idempotency_key UNIQUE (idempotency_key)
);

-- Onboarding Checklist: per-session checklist items
CREATE TABLE IF NOT EXISTS onboarding_checklist (
    id SERIAL PRIMARY KEY,
    session_id UUID REFERENCES onboarding_sessions(id),
    item_name VARCHAR(200) NOT NULL,
    category VARCHAR(50) NOT NULL,             -- 'access', 'environment', 'collaboration', 'training', 'custom'
    is_required BOOLEAN DEFAULT TRUE,
    is_auto_verifiable BOOLEAN DEFAULT FALSE,
    status VARCHAR(20) DEFAULT 'pending',      -- 'pending', 'in_progress', 'completed', 'skipped'
    verified_by VARCHAR(100),                  -- 'agent', manager email, or buddy email
    verified_at TIMESTAMP,
    notes TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
