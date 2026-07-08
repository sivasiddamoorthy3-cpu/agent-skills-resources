-- LaunchPad AI Agent for Onboarding
-- Migration 002: Indexes

-- Audit Log indexes
CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_log(session_id);
CREATE INDEX IF NOT EXISTS idx_audit_correlation ON audit_log(correlation_id);
CREATE INDEX IF NOT EXISTS idx_audit_status ON audit_log(status);
CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_log(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_target_system ON audit_log(target_system);

-- Approval Requests indexes
CREATE INDEX IF NOT EXISTS idx_approval_status ON approval_requests(status, expires_at);
CREATE INDEX IF NOT EXISTS idx_approval_session ON approval_requests(session_id);
CREATE INDEX IF NOT EXISTS idx_approval_approver ON approval_requests(approver_email, status);

-- Provisioning Tasks indexes
CREATE INDEX IF NOT EXISTS idx_task_session ON provisioning_tasks(session_id);
CREATE INDEX IF NOT EXISTS idx_task_status ON provisioning_tasks(status);

-- Onboarding Checklist indexes
CREATE INDEX IF NOT EXISTS idx_checklist_session ON onboarding_checklist(session_id);
CREATE INDEX IF NOT EXISTS idx_checklist_status ON onboarding_checklist(status);

-- Onboarding Sessions indexes
CREATE INDEX IF NOT EXISTS idx_session_employee ON onboarding_sessions(employee_id, archived);
CREATE INDEX IF NOT EXISTS idx_session_status ON onboarding_sessions(status);
CREATE INDEX IF NOT EXISTS idx_session_correlation ON onboarding_sessions(correlation_id);

-- Entitlement Matrix indexes
CREATE INDEX IF NOT EXISTS idx_entitlement_role_bu_team ON entitlement_matrix(role, business_unit, team);
CREATE INDEX IF NOT EXISTS idx_entitlement_active ON entitlement_matrix(is_active);
