# Research: Email Notification System for Approval Workflow Escalations

**Feature Branch**: `004-email-approval-escalation`
**Date**: 2026-03-26
**Status**: Complete

## Research Summary

Research focused on selecting libraries and patterns for adding an email notification channel to the existing approval workflow escalation system. The codebase has no email infrastructure today -- notifications are delivered exclusively via Microsoft Teams DM (`src/tools/teams_tool.py`). Each research item evaluates options against the project's async Python/FastAPI stack, the Constitution's resilience requirements (circuit breakers, idempotency, saga-first), and the spec's constraint of using an existing SMTP relay with no vendor lock-in.

---

## R-001: Email Sending Library

**Decision**: `aiosmtplib` -- pure async SMTP client library.

**Rationale**:
- The entire backend is async (FastAPI + asyncpg + `asyncio`-based event bus). A synchronous SMTP client would require wrapping calls in `asyncio.to_thread()` or a thread pool executor, adding complexity and reducing throughput under load.
- `aiosmtplib` is the de facto async SMTP library for Python. It supports STARTTLS and TLS, SMTP AUTH, and the full SMTP protocol. Well-maintained with regular releases.
- The spec assumes an "existing SMTP relay" (Assumptions section). `aiosmtplib` works with any standards-compliant SMTP server -- corporate Exchange relay, Postfix, or a transactional email provider's SMTP endpoint. Zero vendor lock-in.
- Lightweight dependency (~15 KB installed). No transitive dependencies beyond the standard library and `anyio`.
- Aligns with the existing pattern of using protocol-level libraries rather than vendor SDKs (e.g., the codebase uses `httpx` for REST APIs, not vendor-specific SDKs).

**Alternatives Considered**:
1. **SendGrid Python SDK** (`sendgrid`): Full-featured email API client. Rejected because it introduces vendor lock-in to SendGrid's API, requires a SendGrid account and API key, and doesn't work with an arbitrary SMTP relay. If the organization later adopts SendGrid, their SMTP relay interface (`smtp.sendgrid.net`) works directly with `aiosmtplib`.
2. **AWS SES via `boto3`**: Powerful delivery infrastructure, but ties the system to AWS. The codebase has no existing AWS dependency. Rejected for vendor neutrality.
3. **Standard library `smtplib` + `asyncio.to_thread()`**: Zero new dependencies, but wrapping synchronous I/O in threads adds concurrency complexity (thread safety for connection pooling) and limits throughput under the 10 emails/second rate requirement (FR-017). Rejected.
4. **`python-emails` + `aiosmtplib`**: The `python-emails` library provides a higher-level message composition API. However, the standard library's `email.mime` module is sufficient for building multipart MIME messages, and Jinja2 (R-002) handles template rendering. The extra dependency doesn't add enough value. Rejected.

---

## R-002: Email Template Engine

**Decision**: Jinja2 for HTML and plaintext email template rendering.

**Rationale**:
- Jinja2 is already a transitive dependency of the project via FastAPI/Starlette. No new dependency added.
- Rich templating features: template inheritance (base layout + per-event blocks), conditional sections (escalation urgency levels), loop constructs (resource lists, escalation history timeline), and filters (date formatting, HTML escaping).
- Built-in auto-escaping for HTML contexts, preventing XSS in email content when rendering user-supplied data (new hire names, rejection reasons).
- Industry standard for Python template rendering. Well-documented, battle-tested, excellent editor support.
- The spec requires multipart emails (HTML + plaintext per Assumptions section). Jinja2 templates can render both formats from the same data context, keeping templates co-located: `approval_request.html.j2` and `approval_request.txt.j2`.
- The `EmailTemplate` entity (spec Key Entities) maps naturally to a Jinja2 template directory structure: one template pair (HTML + text) per event type.

**Alternatives Considered**:
1. **Mako**: Capable template engine with similar features to Jinja2. Rejected because it's not already in the dependency tree, has a smaller ecosystem, and would introduce an inconsistent templating approach (the frontend already uses JSX, backend API docs use Jinja2-style rendering).
2. **`string.Template`** (standard library): No new dependency, but too limited -- no conditionals, no loops, no template inheritance. Cannot handle the escalation email's conditional urgency formatting or the resource list iteration. Rejected.
3. **MJML (via `mjml-python`)**: Email-specific markup language that compiles to responsive HTML. Produces excellent cross-client email rendering. Rejected for now -- adds a build step and a new dependency. Standard HTML templates with inline CSS are sufficient for corporate email formatting. MJML could be adopted later if email rendering issues arise across diverse email clients.

---

## R-003: Signed Token Implementation for Action Links

**Decision**: `itsdangerous` `TimedSerializer` for generating time-limited signed tokens in approve/reject action URLs.

**Rationale**:
- FR-005 requires one-click approve/reject links with 24-hour expiry and no portal login. The token must encode the approval request ID, action type, and approver identity, and be tamper-proof.
- `itsdangerous` is purpose-built for this exact use case: URL-safe signed tokens with time-based expiry. The `URLSafeTimedSerializer` generates compact, URL-safe tokens that can be embedded directly in email action links.
- Built-in expiry validation: `loads(token, max_age=86400)` raises `SignatureExpired` if the token is older than 24 hours. No manual timestamp comparison needed.
- Lightweight (~20 KB), no transitive dependencies. Created by the Pallets team (Flask/Werkzeug), well-maintained and widely used.
- No database lookup required for token validation -- the token is self-contained. The server validates the HMAC signature and expiry, then checks the current approval status (to handle the "already decided" edge case) via the existing `ApprovalManager`.
- Token payload: `{"approval_id": "...", "action": "approve|reject", "approver_email": "...", "escalation_level": N}`.
- Signing key: Reuse the existing JWT secret or introduce a dedicated `EMAIL_ACTION_TOKEN_SECRET` environment variable.

**Alternatives Considered**:
1. **PyJWT** (`python-jose` already in deps): The codebase already uses `python-jose` for REST API JWT authentication. Could reuse it for action link tokens. Rejected because JWTs are designed for bearer auth tokens (headers, claims, audience) -- they're larger, more complex to parse in URL context, and include unnecessary overhead for a simple signed-action use case. `itsdangerous` produces shorter, URL-safe tokens better suited for email links.
2. **Custom HMAC** (`hmac` + `base64` standard library): Zero dependencies, but requires implementing expiry validation, signature verification, and URL-safe encoding manually. Reinventing what `itsdangerous` provides out of the box. Rejected.
3. **Database-backed one-time tokens**: Generate a random token, store in a `pending_actions` table, look up on click. More flexible (supports revocation) but adds a database write per email sent and a lookup per action click. The spec doesn't require token revocation (expired tokens redirect to login per FR-005). Rejected for simplicity.

---

## R-004: Rate Limiting Implementation

**Decision**: Token bucket algorithm using `asyncio.Queue` as the outbound email queue, with a single consumer task enforcing the 10 emails/second rate limit.

**Rationale**:
- FR-017 requires a global rate limit of 10 emails/second with FIFO queue ordering. The rate must not cause any email to miss the 2-minute delivery SLA under normal load.
- Architecture: An `asyncio.Queue` serves as the outbound email queue. Producer coroutines (event handlers) enqueue `EmailNotification` objects. A single consumer task (`_email_sender_loop`) dequeues and sends emails, enforcing the rate limit via a token bucket.
- Token bucket implementation: Tokens replenish at 10/second. Each send consumes one token. If no tokens are available, the consumer waits (`asyncio.sleep(remaining_time)`) until the next token is available. This naturally enforces the rate without dropping or rejecting emails.
- Capacity analysis: At 10 emails/second, the system can send 600 emails in 60 seconds. The spec's worst case is 50 simultaneous escalations (Edge Cases section). At 50 emails queued, drain time is 5 seconds -- well within the 2-minute SLA.
- The queue + consumer pattern also provides a natural integration point for the circuit breaker (R-005): when the circuit is open, the consumer pauses and emails accumulate in the queue.
- The queue provides FIFO ordering as required by FR-017.

**Alternatives Considered**:
1. **`aiolimiter`** library: Async rate limiter with token bucket implementation. Clean API but adds an external dependency for a ~30 LOC implementation. The queue-consumer pattern is needed regardless (for FIFO ordering and circuit breaker integration), so the rate limiting is best co-located with the consumer. Rejected.
2. **`asyncio.Semaphore`** with timed release: Limits concurrency but doesn't enforce a *rate* (emails per second). A semaphore allows N concurrent sends but doesn't control throughput over time. Rejected.
3. **Redis-based rate limiter** (e.g., sliding window in Redis): Supports distributed rate limiting across multiple instances. Overkill for single-instance deployment (spec assumes single instance). Adds Redis dependency. Rejected but noted as the right approach if horizontal scaling is needed later.

---

## R-005: Circuit Breaker for Email Service

**Decision**: Reuse the existing `CircuitBreaker` class from `src/tools/circuit_breaker.py` with email-specific configuration (5 failures threshold, 60s recovery).

**Rationale**:
- The codebase already has a well-implemented async circuit breaker (`src/tools/circuit_breaker.py`) used by all external service integrations: IAM (`src/tools/iam_tool.py`), GitHub (`src/tools/github_tool.py`), Nexus (`src/tools/nexus_tool.py`), and Teams (`src/tools/teams_tool.py`). All use the `CircuitBreaker` class with the default config (5 failures, 60s recovery).
- The existing implementation supports three states: `CLOSED` (normal), `OPEN` (blocking calls), `HALF_OPEN` (testing recovery with a single call). This matches the spec's edge case: "after 5 consecutive failures, opens the circuit and stops attempting email delivery for 60 seconds."
- The `get_circuit_breaker(system)` factory in `src/tools/circuit_breaker.py` manages a global registry of breakers by system name. Registering `get_circuit_breaker("email_smtp")` follows the established pattern.
- When the circuit is open, the email consumer task (R-004) catches `CircuitOpenError` and either waits for recovery or routes notifications to Teams-only delivery as the fallback channel.
- Constitution I mandates: "5 consecutive failures per external system → circuit opens." Using the existing class ensures constitutional compliance without reimplementation.

**Alternatives Considered**:
1. **`pybreaker`** library: Feature-rich circuit breaker with listeners, exclusion rules, and storage backends. Rejected because it duplicates functionality already in the codebase and adds an external dependency. The existing 79-line implementation covers all needed behavior.
2. **`tenacity`** retry library: Excellent for retry-with-backoff but not a circuit breaker. `tenacity` retries individual calls; it doesn't track failure rates across calls to decide when to stop trying. The email service needs both retry (FR-007: 3 retries per email) and circuit breaking (FR-013: stop all sends after 5 consecutive failures). These are complementary, not interchangeable. Rejected as a circuit breaker substitute but may be used for per-email retry logic.
3. **Custom circuit breaker class**: No reason to write a new one when `src/tools/circuit_breaker.py` exists and is already proven across four integrations.

---

## R-006: Email Delivery Log Retention

**Decision**: Align `EmailDeliveryLog` retention with the existing audit log retention mechanism. Purge email delivery logs using the same process and schedule that purges `audit_log` records.

**Rationale**:
- FR-018 explicitly requires: "Retain email delivery log records for the same duration as the existing audit log retention policy."
- Codebase analysis: The existing `audit_log` table (`src/db/migrations/001_initial_schema.sql`) does not define a concrete retention period in application code. Retention is handled at the infrastructure level -- either via database-level TTL (e.g., PostgreSQL `pg_partman` partitioning with drop policy) or an external cron job.
- The `EmailDeliveryLog` table should include a `created_at` timestamp column (indexed) to support efficient range-based purging. A `purge_email_delivery_logs(before: datetime)` repository method mirrors whatever mechanism exists for `audit_log`.
- If no automated purge exists for `audit_log` today, the implementation should document this gap and create a shared purge task that handles both tables, ensuring consistent data governance.

**Alternatives Considered**:
1. **Application-level TTL with background task**: A periodic task (e.g., daily) runs `DELETE FROM email_delivery_log WHERE created_at < NOW() - INTERVAL '90 days'`. Simple and portable. Viable if no infrastructure-level purge exists, but should be applied to both `audit_log` and `email_delivery_log` for consistency.
2. **PostgreSQL table partitioning**: Partition `email_delivery_log` by month, drop old partitions. Efficient for large volumes but adds schema complexity. Overkill at current scale. Rejected for initial implementation.
3. **Separate retention policy for email logs**: Could justify shorter retention (email logs are operational, not compliance-critical). Rejected because FR-018 explicitly mandates matching the audit log policy.

---

## R-007: Bounce Detection

**Decision**: Handle synchronous SMTP error codes during send. 5xx responses are classified as hard bounces (permanent, no retry); 4xx responses are classified as soft bounces (transient, retry per FR-007). Asynchronous DSN (Delivery Status Notification) processing is deferred to a future iteration.

**Rationale**:
- When sending via SMTP relay, the relay returns immediate status codes: `250` (accepted), `4xx` (transient failure -- mailbox full, server temporarily unavailable), `5xx` (permanent failure -- invalid address, domain not found, policy rejection).
- `aiosmtplib` raises `SMTPResponseException` with the SMTP status code, making it straightforward to classify:
  - `code >= 500`: Hard bounce. Log as `bounce_type = 'hard'` in `EmailDeliveryLog`. Do not retry. Mark delivery as permanently failed.
  - `code >= 400 and code < 500`: Soft bounce. Log as `bounce_type = 'soft'`. Retry up to 3 times with exponential backoff (FR-007).
  - `code == 250` or `code == 251`: Success. Log as `status = 'sent'`.
- This covers the synchronous bounce case (edge case in spec: "approver's email address is invalid or the email bounces").
- Asynchronous bounces (DSN emails sent back to the sender address hours later) require monitoring a bounce mailbox or configuring webhook callbacks from the email provider. This is significantly more complex and depends on the SMTP relay's capabilities. Deferred.

**Alternatives Considered**:
1. **Webhook-based bounce processing**: Email providers (SendGrid, SES, Mailgun) offer webhook callbacks for bounces, complaints, and deliveries. Requires a provider API (violates the SMTP relay assumption) and a webhook endpoint. Best approach if the organization adopts a transactional email provider in the future. Rejected for initial implementation.
2. **Polling a bounce mailbox**: Configure a return-path address that receives DSN emails, then poll that mailbox (IMAP) for bounce notifications. Complex, fragile, and slow. Rejected.
3. **Ignoring bounces entirely**: Simpler but violates the spec's edge case requirement. The difference between hard and soft bounces matters: retrying a permanently invalid address wastes resources and can degrade sender reputation. Rejected.

---

## R-008: Idempotency for Email Sending

**Decision**: Each email notification receives an idempotency key composed of `{approval_request_id}:{event_type}:{escalation_level}`. Before sending, the system checks if a notification with this key has already been successfully delivered. If so, the duplicate is discarded.

**Rationale**:
- Constitution II mandates idempotent operations: "Every mutation MUST be idempotent." Email sending is a mutation (side effect) that must not produce duplicates.
- The existing `IdempotencyManager` (`src/saga/idempotency.py`) uses composite keys (`{session_id}:{task_type}:{target_resource}`) to prevent duplicate provisioning operations. The email idempotency key follows the same pattern.
- Duplicate scenarios that this prevents:
  - **Event bus replay**: If the event bus replays an `escalation_level_changed` event (e.g., after a crash recovery), the email handler checks the idempotency key and skips the duplicate.
  - **Retry storms**: If the retry mechanism (FR-007) overlaps with a re-trigger from the escalation service, the idempotency check prevents a second email.
  - **Concurrent processing**: If two workers (or two async tasks) process the same event simultaneously, only the first send succeeds; the second finds the key already recorded.
- The idempotency key is stored in the `EmailNotification` table (or a dedicated idempotency column). The check is performed before SMTP send, not after, to avoid the race condition of sending first and recording second.
- For digest mode (R-010), the idempotency key prevents individual events from being sent if they've already been included in a digest email.

**Alternatives Considered**:
1. **Reuse `IdempotencyManager` directly**: The existing manager in `src/saga/idempotency.py` is designed for provisioning tasks and uses the `idempotency_keys` database table. Email idempotency could use the same table with a different key prefix (e.g., `email:{approval_id}:{event}:{level}`). Viable and preferred if the existing table schema fits. This is the recommended implementation approach.
2. **Database unique constraint**: Add a `UNIQUE` constraint on `(approval_request_id, event_type, escalation_level)` in the `EmailNotification` table. Insert-or-ignore semantics prevent duplicates at the database level. Simpler but provides less control over the skip-vs-error distinction. Could be used as a safety net in addition to the application-level check.
3. **No idempotency (dedup at event source)**: Rely on the event bus to never emit duplicates. Rejected because distributed systems cannot guarantee exactly-once delivery, and the Constitution mandates receiver-side idempotency.

---

## R-009: Email Configuration

**Decision**: Create an `EmailConfig` class using `pydantic-settings` `BaseSettings`, following the established pattern in `src/tools/` (e.g., `TeamsConfig`, `NexusConfig`, `IAMConfig`). Place it in the new `src/email/config.py` module.

**Rationale**:
- Every external service integration in the codebase uses a `*Config(BaseSettings)` class with `class Config: env_file = ".env"; extra = "ignore"`. Email configuration follows this pattern exactly.
- Configuration fields:
  - `email_smtp_host: str` -- SMTP relay hostname (required)
  - `email_smtp_port: int = 587` -- SMTP port (default: 587 for STARTTLS)
  - `email_smtp_user: str = ""` -- SMTP username (optional, for authenticated relays)
  - `email_smtp_password: str = ""` -- SMTP password (optional, `SecretStr` type for masking in logs)
  - `email_smtp_tls: bool = True` -- Enable STARTTLS (default: True)
  - `email_from_address: str` -- Sender email address (required)
  - `email_from_name: str = "LaunchPad Onboarding"` -- Sender display name
  - `email_action_token_secret: str` -- HMAC secret for signed action tokens (R-003)
  - `email_rate_limit: int = 10` -- Maximum emails per second (FR-017)
  - `email_retry_max: int = 3` -- Maximum retry attempts per email (FR-007)
  - `email_digest_default_interval: int = 3600` -- Default digest interval in seconds (1 hour)
- Environment variables follow the `EMAIL_*` prefix convention, consistent with `TEAMS_*`, `NEXUS_*`, `IAM_*`, `GITHUB_*` prefixes used by other configs.
- The `email_smtp_password` field uses `SecretStr` to prevent accidental logging of credentials, per Constitution security requirements.

**Alternatives Considered**:
1. **Extend `RealtimeSettings`** (`src/events/config.py`): The real-time config manages WebSocket/SSE/Push settings. Adding SMTP settings to it conflates notification transport configuration with real-time event infrastructure. Rejected for separation of concerns.
2. **Generic `NotificationConfig`** combining Teams + Email settings: Would centralize all notification config but violates the existing pattern where each external service has its own config class. Rejected for consistency.
3. **YAML/TOML configuration file**: More flexible for complex config hierarchies. Rejected because the entire codebase uses environment variables via `pydantic-settings`, and the SMTP config is flat (no nesting needed).

---

## R-010: Digest Mode Implementation

**Decision**: Background periodic task (FastAPI lifespan-managed `asyncio` task) that runs every 60 seconds, checks for pending digest notifications grouped by user, and sends consolidated summary emails when each user's configured digest interval has elapsed.

**Rationale**:
- FR-012 requires batched email summaries at a configurable interval (default 1 hour per Assumptions section). Users opt into digest mode via `EmailPreference.digest_mode = True`.
- Architecture:
  1. When an email notification is created for a digest-mode user, it is stored in the `EmailNotification` table with `status = 'digest_pending'` instead of being immediately queued for sending.
  2. A background `_digest_processor` task runs every 60 seconds (configurable). It queries: `SELECT * FROM email_notifications WHERE status = 'digest_pending' GROUP BY recipient_email`.
  3. For each user with pending digest items, it checks if the user's digest interval has elapsed since their last digest email (tracked via `EmailPreference.last_digest_sent_at`).
  4. If the interval has elapsed, it renders a digest template (`digest_summary.html.j2`) containing all pending notifications, enqueues a single consolidated email, and marks the individual notifications as `status = 'digested'`.
- The 60-second poll interval ensures digest emails are sent within 60 seconds of the user's configured interval elapsing, which is well within acceptable tolerance for hourly digests.
- The background task is registered via FastAPI's lifespan context manager, following the same pattern as the existing event bus and WebSocket manager initialization.

**Alternatives Considered**:
1. **APScheduler periodic job**: The codebase already uses APScheduler for the approval SLA timeout checker. Could add a digest processing job. Viable, but APScheduler adds scheduling overhead for a simple periodic loop. An `asyncio.sleep(60)` loop in a lifespan task is simpler and sufficient. Rejected for simplicity, but either approach works.
2. **Per-user timer with `asyncio.call_later`**: Schedule a per-user callback that fires at each user's digest interval. More precise timing but requires managing N timers (one per digest-mode user), handling user preference changes mid-cycle, and surviving process restarts. Overly complex. Rejected.
3. **Celery Beat task**: Robust for distributed task scheduling but introduces a Redis/RabbitMQ dependency. Overkill for single-instance deployment. Rejected.
4. **Event-driven digest (accumulate-and-flush)**: Instead of polling, trigger digest evaluation whenever a new notification arrives for a digest-mode user. This couples notification creation to digest logic and doesn't handle the "interval elapsed with no new events" case cleanly. Rejected.

---

## Research Conclusions

### New Dependencies Required

| Dependency | Version | Purpose | Size |
|---|---|---|---|
| `aiosmtplib` | `>=2.0.0` | Async SMTP client for email delivery | ~15 KB |
| `itsdangerous` | `>=2.1.0` | Signed URL tokens for approve/reject action links | ~20 KB |

Jinja2 is already a transitive dependency (via FastAPI/Starlette). No other new dependencies are needed.

### Existing Codebase Reuse

| Existing Module | Reuse |
|---|---|
| `src/tools/circuit_breaker.py` | `CircuitBreaker` class + `get_circuit_breaker("email_smtp")` registry |
| `src/saga/idempotency.py` | `IdempotencyManager` pattern for email dedup keys |
| `src/tools/*_tool.py` + `*Config(BaseSettings)` | Configuration class pattern (`EmailConfig`) |
| `src/events/config.py` / `RealtimeSettings` | Architectural reference for settings dataclass placement |
| `src/db/migrations/001_initial_schema.sql` | Schema migration pattern for new email tables |
| `src/tools/teams_tool.py` | Reference implementation for a notification channel with circuit breaker |

### New Module Structure

```
src/email/
    __init__.py
    config.py          # EmailConfig(BaseSettings)
    service.py         # EmailService (queue, consumer, rate limiter, circuit breaker)
    templates.py       # Jinja2 template loader and renderer
    tokens.py          # Signed action token generation and validation
    preferences.py     # EmailPreference CRUD operations
    digest.py          # Digest mode background processor
    templates/
        base.html.j2           # Base HTML layout (header, footer, styles)
        base.txt.j2            # Base plaintext layout
        approval_request.html.j2
        approval_request.txt.j2
        escalation.html.j2
        escalation.txt.j2
        approval_decided.html.j2
        approval_decided.txt.j2
        expiration.html.j2
        expiration.txt.j2
        onboarding_complete.html.j2
        onboarding_complete.txt.j2
        digest_summary.html.j2
        digest_summary.txt.j2
```

### Implementation Gaps Identified

| # | Gap | Related Research | Priority |
|---|---|---|---|
| 1 | No email infrastructure exists -- all modules are new | R-001, R-002, R-009 | P0 |
| 2 | Audit log retention mechanism not codified in application code | R-006 | P2 |
| 3 | Asynchronous bounce (DSN) processing deferred | R-007 | P3 |
| 4 | Action link landing pages (confirm, reject-with-reason, expired-token) need frontend routes | R-003 | P1 |
| 5 | Database migration needed for `email_notifications`, `email_delivery_log`, `email_preferences` tables | All | P0 |
