# Feature 004: Email Approval Escalation — Quickstart

## Prerequisites

- Python 3.10+ with `uv` package manager
- PostgreSQL database (asyncpg)
- SMTP relay access (or local MailHog for development)
- Existing codebase at: `/root/AI Learnings/dcm-ai/dell-e-launcpad-ai-agent-onboarding/`

## New Dependencies

```bash
# Add to pyproject.toml / requirements
uv add aiosmtplib    # Async SMTP client
uv add itsdangerous  # Signed URL tokens for action links
# Jinja2 already available (FastAPI dependency)
```

## Environment Variables

```bash
# Email configuration — add to .env
EMAIL_SMTP_HOST=smtp.company.com
EMAIL_SMTP_PORT=587
EMAIL_SMTP_USER=launchpad@company.com
EMAIL_SMTP_PASSWORD=<secret>
EMAIL_SMTP_TLS=true
EMAIL_FROM_ADDRESS=launchpad@company.com
EMAIL_FROM_NAME="LaunchPad AI"
EMAIL_ACTION_TOKEN_SECRET=<32-byte-secret-key>
EMAIL_ACTION_TOKEN_MAX_AGE=86400  # 24 hours in seconds
EMAIL_RATE_LIMIT_PER_SECOND=10

# For local development (MailHog):
EMAIL_SMTP_HOST=localhost
EMAIL_SMTP_PORT=1025
EMAIL_SMTP_TLS=false
```

## Database Migration

```bash
# Run migration to create email tables
# Migration file: src/db/migrations/005_email_notifications.sql
psql -U postgres -d launchpad -f src/db/migrations/005_email_notifications.sql
```

## New File Structure

```
src/
├── email/
│   ├── __init__.py
│   ├── config.py         # EmailSettings dataclass
│   ├── sender.py         # SMTP email sender with circuit breaker
│   ├── templates.py      # Jinja2 template renderer
│   ├── tokens.py         # itsdangerous signed token create/verify
│   ├── queue.py          # Async email queue with rate limiting
│   ├── digest.py         # Digest mode batch processor
│   └── service.py        # High-level email notification service
├── api/routes/
│   └── email.py          # Email API endpoints (preferences, action links, metrics)
prompts/
├── email/
│   ├── base.html         # Base HTML template (header/footer/styles)
│   ├── approval_request.html
│   ├── approval_request.txt
│   ├── escalation_l2.html
│   ├── escalation_l2.txt
│   ├── escalation_l3.html
│   ├── escalation_l3.txt
│   ├── expiration.html
│   ├── expiration.txt
│   ├── approval_approved.html
│   ├── approval_approved.txt
│   ├── approval_rejected.html
│   ├── approval_rejected.txt
│   ├── status_pending.html
│   ├── status_pending.txt
│   ├── onboarding_summary.html
│   ├── onboarding_summary.txt
│   ├── digest_summary.html
│   └── digest_summary.txt
tests/
├── unit/
│   ├── test_email_sender.py
│   ├── test_email_templates.py
│   ├── test_email_tokens.py
│   ├── test_email_queue.py
│   └── test_email_preferences.py
├── integration/
│   └── test_email_integration.py
```

## Testing

```bash
# Run all email-related tests
python -m pytest tests/unit/test_email_*.py tests/integration/test_email_integration.py -v

# Run with coverage
python -m pytest tests/unit/test_email_*.py --cov=src/email --cov-report=term-missing

# Local development: start MailHog to capture emails
docker run -d -p 1025:1025 -p 8025:8025 mailhog/mailhog
# View captured emails at http://localhost:8025
```

## Implementation Order

1. **Core email infrastructure** (sender.py, config.py, templates.py)
2. **Signed tokens** (tokens.py) — needed for action links
3. **Email queue with rate limiting** (queue.py)
4. **Notification service** (service.py) — orchestrates template rendering + queueing
5. **API endpoints** (email.py) — preferences, action links, unsubscribe, metrics
6. **Event bus integration** — hook into existing escalation events to trigger emails
7. **Digest mode** (digest.py) — batch processor
8. **Email templates** (prompts/email/) — HTML + plaintext pairs
9. **Database migration** (005_email_notifications.sql)
10. **Tests** — write alongside each module (test-first per Constitution)

## Key Integration Points

- **Event bus** (`src/events/bus.py`): Subscribe to escalation events to trigger email notifications
- **Approval workflow** (`src/api/routes/approvals.py`): Wire action link processing into existing approval decision flow
- **Notification preferences** (`notification_preferences` table): Add email columns to existing preference system
- **Audit log**: All email operations must create audit log entries with correlation_id

## MailHog for Local Dev

MailHog captures all outbound SMTP and provides a web UI at port 8025:
```bash
docker run -d --name mailhog -p 1025:1025 -p 8025:8025 mailhog/mailhog
```

Set `EMAIL_SMTP_HOST=localhost` and `EMAIL_SMTP_PORT=1025` with TLS disabled.
