-- Migration 005: Email notification tables for Feature 004
-- Email approval escalation notification system
--
-- New tables:
--   - email_notifications: Outbound email queue with lifecycle tracking
--   - email_delivery_log: Per-attempt delivery audit log
--
-- Modified tables:
--   - notification_preferences: Add email preference columns

-- ============================================================================
-- Table: email_notifications
-- ============================================================================

CREATE TABLE IF NOT EXISTS email_notifications (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    idempotency_key VARCHAR(255) UNIQUE NOT NULL,
    recipient_email VARCHAR(255) NOT NULL,
    subject TEXT NOT NULL,
    body_html TEXT NOT NULL,
    body_text TEXT NOT NULL,
    template_id VARCHAR(50) NOT NULL,
    event_type VARCHAR(30) NOT NULL,
    approval_request_id UUID REFERENCES approval_requests(id),
    session_id UUID REFERENCES onboarding_sessions(id),
    status VARCHAR(20) NOT NULL DEFAULT 'queued',
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    scheduled_at TIMESTAMP DEFAULT NOW(),
    sent_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    correlation_id UUID NOT NULL
);

-- ============================================================================
-- Table: email_delivery_log
-- ============================================================================

CREATE TABLE IF NOT EXISTS email_delivery_log (
    id SERIAL PRIMARY KEY,
    notification_id UUID NOT NULL REFERENCES email_notifications(id),
    attempt_number INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL,
    smtp_response_code INTEGER,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================================
-- Alter: notification_preferences (add email preference columns)
-- ============================================================================

ALTER TABLE notification_preferences ADD COLUMN IF NOT EXISTS email_enabled BOOLEAN DEFAULT TRUE;
ALTER TABLE notification_preferences ADD COLUMN IF NOT EXISTS email_declined BOOLEAN DEFAULT FALSE;
ALTER TABLE notification_preferences ADD COLUMN IF NOT EXISTS email_event_types JSONB;
ALTER TABLE notification_preferences ADD COLUMN IF NOT EXISTS email_digest_enabled BOOLEAN DEFAULT FALSE;
ALTER TABLE notification_preferences ADD COLUMN IF NOT EXISTS email_digest_interval_minutes INTEGER DEFAULT 60;

-- ============================================================================
-- Indexes
-- ============================================================================

-- Idempotency enforcement (also created by UNIQUE constraint, but explicit for clarity)
CREATE UNIQUE INDEX IF NOT EXISTS idx_email_notifications_idempotency
    ON email_notifications(idempotency_key);

-- Queue consumer: find emails ready to send
CREATE INDEX IF NOT EXISTS idx_email_notifications_status_scheduled
    ON email_notifications(status, scheduled_at)
    WHERE status IN ('queued', 'digest_pending');

-- Suppression check: find queued emails for a given approval request
CREATE INDEX IF NOT EXISTS idx_email_notifications_approval_request
    ON email_notifications(approval_request_id);

-- Session-level queries
CREATE INDEX IF NOT EXISTS idx_email_notifications_session
    ON email_notifications(session_id);

-- Delivery attempt history
CREATE INDEX IF NOT EXISTS idx_email_delivery_log_notification
    ON email_delivery_log(notification_id);
