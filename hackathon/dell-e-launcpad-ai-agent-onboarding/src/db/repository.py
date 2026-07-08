from __future__ import annotations

import json
import logging
import pathlib
import uuid
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse, urlunparse

import asyncpg

from src.db.models import (
    ApprovalRequest,
    AuditLog,
    EmailDeliveryLog,
    EmailNotification,
    EntitlementMatrix,
    NotificationPreference,
    OnboardingChecklistItem,
    OnboardingSession,
    ProvisioningTask,
    PushSubscription,
    SNAccessRequest,
    SNServiceCatalog,
)


logger = logging.getLogger(__name__)


async def ensure_database_exists(dsn: str) -> None:
    """Create the target database if it does not already exist.

    Connects to the ``postgres`` maintenance database, checks
    ``pg_database``, and issues ``CREATE DATABASE`` when necessary.
    """
    parsed = urlparse(dsn)
    db_name = parsed.path.lstrip("/")
    if not db_name:
        return

    # Build a DSN that points to the default 'postgres' database
    maint_dsn = urlunparse(parsed._replace(path="/postgres"))

    conn = await asyncpg.connect(maint_dsn)
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", db_name,
        )
        if not exists:
            # CREATE DATABASE cannot run inside a transaction block;
            # asyncpg raw connections use auto-commit by default.
            await conn.execute(f'CREATE DATABASE "{db_name}"')
            logger.info("Created database %r", db_name)
        else:
            logger.debug("Database %r already exists", db_name)
    finally:
        await conn.close()


class Database:
    def __init__(self, dsn: str):
        self._dsn = dsn
        self._pool: Optional[asyncpg.Pool] = None

    async def connect(self) -> None:
        self._pool = await asyncpg.create_pool(self._dsn, min_size=2, max_size=10)

    async def disconnect(self) -> None:
        if self._pool:
            await self._pool.close()

    @property
    def pool(self) -> asyncpg.Pool:
        if not self._pool:
            raise RuntimeError("Database not connected. Call connect() first.")
        return self._pool

    # ── Auto-migration ────────────────────────────────────────────

    async def ensure_schema(
        self, migrations_dir: str | pathlib.Path | None = None,
    ) -> None:
        """Run all SQL migration files that have not yet been applied.

        Creates a lightweight ``_applied_migrations`` tracking table and
        executes each ``*.sql`` file in *migrations_dir* (alphabetical
        order), skipping files already recorded as applied.  All
        migration files are expected to be idempotent (``IF NOT EXISTS``).
        """
        if migrations_dir is None:
            migrations_dir = pathlib.Path(__file__).parent / "migrations"
        else:
            migrations_dir = pathlib.Path(migrations_dir)

        if not migrations_dir.is_dir():
            logger.warning("Migrations directory not found: %s", migrations_dir)
            return

        pool = self.pool

        # Create the tracking table (idempotent)
        await pool.execute(
            """CREATE TABLE IF NOT EXISTS _applied_migrations (
                   filename VARCHAR(255) PRIMARY KEY,
                   applied_at TIMESTAMP DEFAULT NOW()
               )"""
        )

        # Determine which migrations have already been applied
        rows = await pool.fetch("SELECT filename FROM _applied_migrations")
        applied = {r["filename"] for r in rows}

        sql_files = sorted(migrations_dir.glob("*.sql"))

        for sql_file in sql_files:
            if sql_file.name in applied:
                logger.debug("Migration %s already applied, skipping", sql_file.name)
                continue

            logger.info("Applying migration: %s", sql_file.name)
            sql = sql_file.read_text(encoding="utf-8")

            async with pool.acquire() as conn:
                await conn.execute(sql)

            # Record migration as applied
            await pool.execute(
                "INSERT INTO _applied_migrations (filename) VALUES ($1) "
                "ON CONFLICT DO NOTHING",
                sql_file.name,
            )
            logger.info("Migration %s applied successfully", sql_file.name)


class EntitlementRepository:
    def __init__(self, db: Database):
        self._db = db

    async def get_by_role_bu_team(
        self, role: str, business_unit: str, team: Optional[str]
    ) -> list[EntitlementMatrix]:
        query = """
            SELECT * FROM entitlement_matrix
            WHERE role = $1 AND business_unit = $2
              AND (team = $3 OR team IS NULL)
              AND is_active = TRUE
            ORDER BY approval_required ASC
        """
        rows = await self._db.pool.fetch(query, role, business_unit, team)
        return [EntitlementMatrix(**dict(r)) for r in rows]

    async def list_all(
        self,
        role: Optional[str] = None,
        business_unit: Optional[str] = None,
        team: Optional[str] = None,
    ) -> list[EntitlementMatrix]:
        conditions = ["is_active = TRUE"]
        params: list = []
        idx = 1
        if role:
            conditions.append(f"role = ${idx}")
            params.append(role)
            idx += 1
        if business_unit:
            conditions.append(f"business_unit = ${idx}")
            params.append(business_unit)
            idx += 1
        if team:
            conditions.append(f"(team = ${idx} OR team IS NULL)")
            params.append(team)
            idx += 1
        where = " AND ".join(conditions)
        query = f"SELECT * FROM entitlement_matrix WHERE {where} ORDER BY role, business_unit, team"
        rows = await self._db.pool.fetch(query, *params)
        return [EntitlementMatrix(**dict(r)) for r in rows]

    async def create(self, entry: EntitlementMatrix) -> EntitlementMatrix:
        query = """
            INSERT INTO entitlement_matrix
              (role, business_unit, team, resource_type, resource_id,
               access_level, approval_required, duration_days, is_active)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            RETURNING *
        """
        row = await self._db.pool.fetchrow(
            query,
            entry.role, entry.business_unit, entry.team,
            entry.resource_type, entry.resource_id, entry.access_level,
            entry.approval_required, entry.duration_days, entry.is_active,
        )
        return EntitlementMatrix(**dict(row))

    async def deactivate(self, entry_id: int) -> None:
        await self._db.pool.execute(
            "UPDATE entitlement_matrix SET is_active=FALSE, updated_at=NOW() WHERE id=$1",
            entry_id,
        )


class SessionRepository:
    def __init__(self, db: Database):
        self._db = db

    async def create(self, session: OnboardingSession) -> OnboardingSession:
        query = """
            INSERT INTO onboarding_sessions
              (employee_id, email, role, business_unit, team, status,
               dry_run, correlation_id, created_by)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            RETURNING *
        """
        row = await self._db.pool.fetchrow(
            query,
            session.employee_id, session.email, session.role,
            session.business_unit, session.team, session.status,
            session.dry_run, session.correlation_id or uuid.uuid4(),
            session.created_by,
        )
        return OnboardingSession(**dict(row))

    async def get_by_id(self, session_id: uuid.UUID) -> Optional[OnboardingSession]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM onboarding_sessions WHERE id=$1", session_id
        )
        return OnboardingSession(**dict(row)) if row else None

    async def get_active_by_employee(self, employee_id: str) -> Optional[OnboardingSession]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM onboarding_sessions WHERE employee_id=$1 AND archived=FALSE ORDER BY started_at DESC LIMIT 1",
            employee_id,
        )
        return OnboardingSession(**dict(row)) if row else None

    async def update_status(self, session_id: uuid.UUID, status: str) -> None:
        completed_at = datetime.now(timezone.utc) if status in ("COMPLETED", "FAILED", "PARTIALLY_COMPLETED") else None
        await self._db.pool.execute(
            "UPDATE onboarding_sessions SET status=$1, completed_at=$2 WHERE id=$3",
            status, completed_at, session_id,
        )

    async def archive(self, session_id: uuid.UUID) -> None:
        await self._db.pool.execute(
            "UPDATE onboarding_sessions SET archived=TRUE WHERE id=$1", session_id
        )

    async def list_all(
        self,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[OnboardingSession]:
        conditions = ["archived = FALSE"]
        params: list = []
        idx = 1
        if status:
            conditions.append(f"status = ${idx}")
            params.append(status)
            idx += 1
        where = " AND ".join(conditions)
        params.extend([limit, offset])
        query = f"""
            SELECT * FROM onboarding_sessions
            WHERE {where}
            ORDER BY started_at DESC
            LIMIT ${idx} OFFSET ${idx + 1}
        """
        rows = await self._db.pool.fetch(query, *params)
        return [OnboardingSession(**dict(r)) for r in rows]


class AuditRepository:
    def __init__(self, db: Database):
        self._db = db

    async def log(self, entry: AuditLog) -> AuditLog:
        query = """
            INSERT INTO audit_log
              (session_id, action, actor, actor_type, target_resource,
               target_system, status, details, rollback_ref, correlation_id)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
            RETURNING *
        """
        row = await self._db.pool.fetchrow(
            query,
            entry.session_id, entry.action, entry.actor, entry.actor_type,
            entry.target_resource, entry.target_system, entry.status,
            json.dumps(entry.details) if entry.details is not None else None,
            entry.rollback_ref, entry.correlation_id,
        )
        data = dict(row)
        if data.get("details") and isinstance(data["details"], str):
            data["details"] = json.loads(data["details"])
        return AuditLog(**data)

    async def get_by_session(self, session_id: uuid.UUID) -> list[AuditLog]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM audit_log WHERE session_id=$1 ORDER BY created_at ASC",
            session_id,
        )
        return [self._deserialize_audit(r) for r in rows]

    async def get_by_correlation(self, correlation_id: uuid.UUID) -> list[AuditLog]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM audit_log WHERE correlation_id=$1 ORDER BY created_at ASC",
            correlation_id,
        )
        return [self._deserialize_audit(r) for r in rows]

    async def get_successful_by_session(self, session_id: uuid.UUID) -> list[AuditLog]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM audit_log WHERE session_id=$1 AND status='success' ORDER BY created_at DESC",
            session_id,
        )
        return [self._deserialize_audit(r) for r in rows]

    @staticmethod
    def _deserialize_audit(row: Any) -> AuditLog:
        data = dict(row)
        if data.get("details") and isinstance(data["details"], str):
            data["details"] = json.loads(data["details"])
        return AuditLog(**data)


class ApprovalRepository:
    def __init__(self, db: Database):
        self._db = db

    async def create(self, request: ApprovalRequest) -> ApprovalRequest:
        query = """
            INSERT INTO approval_requests
              (session_id, resource_type, resource_id, access_level,
               justification, approver_email, escalation_level, status, expires_at)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            RETURNING *
        """
        row = await self._db.pool.fetchrow(
            query,
            request.session_id, request.resource_type, request.resource_id,
            request.access_level, request.justification, request.approver_email,
            request.escalation_level, request.status, request.expires_at,
        )
        return ApprovalRequest(**dict(row))

    async def get_by_id(self, request_id: uuid.UUID) -> Optional[ApprovalRequest]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM approval_requests WHERE id=$1", request_id
        )
        return ApprovalRequest(**dict(row)) if row else None

    async def get_pending_by_session(self, session_id: uuid.UUID) -> list[ApprovalRequest]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM approval_requests WHERE session_id=$1 AND status='pending' ORDER BY created_at ASC",
            session_id,
        )
        return [ApprovalRequest(**dict(r)) for r in rows]

    async def get_pending_by_approver(self, approver_email: str) -> list[ApprovalRequest]:
        rows = await self._db.pool.fetch(
            """SELECT * FROM approval_requests WHERE approver_email=$1
               AND status='pending' ORDER BY escalation_level DESC, created_at ASC""",
            approver_email,
        )
        return [ApprovalRequest(**dict(r)) for r in rows]

    async def get_sla_breached(self) -> list[ApprovalRequest]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM approval_requests WHERE status='pending' AND expires_at < NOW()"
        )
        return [ApprovalRequest(**dict(r)) for r in rows]

    async def decide(
        self, request_id: uuid.UUID, status: str, note: Optional[str] = None
    ) -> None:
        await self._db.pool.execute(
            "UPDATE approval_requests SET status=$1, decided_at=NOW(), decision_note=$2 WHERE id=$3",
            status, note, request_id,
        )

    async def escalate(self, request_id: uuid.UUID, new_level: int, new_approver: str) -> None:
        await self._db.pool.execute(
            "UPDATE approval_requests SET escalation_level=$1, approver_email=$2, status='escalated' WHERE id=$3",
            new_level, new_approver, request_id,
        )


class TaskRepository:
    def __init__(self, db: Database):
        self._db = db

    async def create(self, task: ProvisioningTask) -> ProvisioningTask:
        query = """
            INSERT INTO provisioning_tasks
              (session_id, task_type, target_system, target_resource,
               status, is_critical, idempotency_key, max_retries, compensation_action)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            RETURNING *
        """
        row = await self._db.pool.fetchrow(
            query,
            task.session_id, task.task_type, task.target_system,
            task.target_resource, task.status, task.is_critical,
            task.idempotency_key, task.max_retries,
            json.dumps(task.compensation_action) if task.compensation_action is not None else None,
        )
        return self._deserialize_task(row)

    async def get_by_idempotency_key(self, key: str) -> Optional[ProvisioningTask]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM provisioning_tasks WHERE idempotency_key=$1", key
        )
        return self._deserialize_task(row) if row else None

    async def get_by_session(self, session_id: uuid.UUID) -> list[ProvisioningTask]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM provisioning_tasks WHERE session_id=$1 ORDER BY created_at ASC",
            session_id,
        )
        return [self._deserialize_task(r) for r in rows]

    async def update_status(
        self,
        task_id: uuid.UUID,
        status: str,
        result: Optional[dict[str, Any]] = None,
        error_message: Optional[str] = None,
    ) -> None:
        completed_at = datetime.now(timezone.utc) if status in ("completed", "failed", "rolled_back") else None
        started_at_clause = "started_at=NOW()," if status == "in_progress" else ""
        await self._db.pool.execute(
            f"""UPDATE provisioning_tasks
                SET status=$1, {started_at_clause} completed_at=$2,
                    result=$3, error_message=$4
                WHERE id=$5""",
            status, completed_at,
            json.dumps(result) if result is not None else None,
            error_message, task_id,
        )

    async def increment_retry(self, task_id: uuid.UUID) -> None:
        await self._db.pool.execute(
            "UPDATE provisioning_tasks SET retry_count=retry_count+1 WHERE id=$1",
            task_id,
        )

    async def update_compensation_action(
        self, task_id: uuid.UUID, compensation_action: dict[str, Any]
    ) -> None:
        await self._db.pool.execute(
            "UPDATE provisioning_tasks SET compensation_action=$1 WHERE id=$2",
            json.dumps(compensation_action) if compensation_action is not None else None,
            task_id,
        )

    async def get_completed_by_session(self, session_id: uuid.UUID) -> list[ProvisioningTask]:
        rows = await self._db.pool.fetch(
            """SELECT * FROM provisioning_tasks
               WHERE session_id=$1 AND status='completed'
               ORDER BY created_at DESC""",
            session_id,
        )
        return [self._deserialize_task(r) for r in rows]

    @staticmethod
    def _deserialize_task(row: Any) -> ProvisioningTask:
        data = dict(row)
        for field in ("result", "compensation_action"):
            if data.get(field) and isinstance(data[field], str):
                data[field] = json.loads(data[field])
        return ProvisioningTask(**data)


class ChecklistRepository:
    def __init__(self, db: Database):
        self._db = db

    async def create_bulk(self, items: list[OnboardingChecklistItem]) -> list[OnboardingChecklistItem]:
        created = []
        for item in items:
            query = """
                INSERT INTO onboarding_checklist
                  (session_id, item_name, category, is_required, is_auto_verifiable, status)
                VALUES ($1,$2,$3,$4,$5,$6)
                RETURNING *
            """
            row = await self._db.pool.fetchrow(
                query,
                item.session_id, item.item_name, item.category,
                item.is_required, item.is_auto_verifiable, item.status,
            )
            created.append(OnboardingChecklistItem(**dict(row)))
        return created

    async def get_by_session(self, session_id: uuid.UUID) -> list[OnboardingChecklistItem]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM onboarding_checklist WHERE session_id=$1 ORDER BY id ASC",
            session_id,
        )
        return [OnboardingChecklistItem(**dict(r)) for r in rows]

    async def complete_item(
        self, item_id: int, verified_by: str, notes: Optional[str] = None
    ) -> None:
        await self._db.pool.execute(
            """UPDATE onboarding_checklist
               SET status='completed', verified_by=$1, verified_at=NOW(), notes=$2
               WHERE id=$3""",
            verified_by, notes, item_id,
        )

    async def get_progress(self, session_id: uuid.UUID) -> dict[str, int]:
        row = await self._db.pool.fetchrow(
            """SELECT
                COUNT(*) FILTER (WHERE is_required) AS total_required,
                COUNT(*) FILTER (WHERE is_required AND status='completed') AS completed_required
               FROM onboarding_checklist WHERE session_id=$1""",
            session_id,
        )
        total = row["total_required"] or 0
        completed = row["completed_required"] or 0
        return {
            "total": total,
            "completed": completed,
            "percentage": int((completed / total * 100) if total > 0 else 0),
        }


# ── Feature 003: Real-Time Status Updates ─────────────────────────


class PushSubscriptionRepository:
    """CRUD for browser push notification subscriptions."""

    def __init__(self, db: Database):
        self._db = db

    async def create(self, sub: PushSubscription) -> PushSubscription:
        row = await self._db.pool.fetchrow(
            """INSERT INTO push_subscriptions (user_id, endpoint, p256dh_key, auth_key, user_agent)
               VALUES ($1, $2, $3, $4, $5)
               RETURNING id, created_at""",
            sub.user_id, sub.endpoint, sub.p256dh_key, sub.auth_key, sub.user_agent,
        )
        sub.id = row["id"]
        sub.created_at = row["created_at"]
        return sub

    async def get_by_user(self, user_id: str, active_only: bool = True) -> list[PushSubscription]:
        query = "SELECT * FROM push_subscriptions WHERE user_id=$1"
        if active_only:
            query += " AND is_active=TRUE"
        rows = await self._db.pool.fetch(query, user_id)
        return [PushSubscription(**dict(r)) for r in rows]

    async def get_by_endpoint(self, endpoint: str) -> Optional[PushSubscription]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM push_subscriptions WHERE endpoint=$1", endpoint,
        )
        return PushSubscription(**dict(row)) if row else None

    async def deactivate(self, endpoint: str) -> None:
        await self._db.pool.execute(
            "UPDATE push_subscriptions SET is_active=FALSE WHERE endpoint=$1", endpoint,
        )

    async def delete_by_endpoint(self, endpoint: str) -> None:
        await self._db.pool.execute(
            "DELETE FROM push_subscriptions WHERE endpoint=$1", endpoint,
        )


class NotificationPreferenceRepository:
    """CRUD for per-user notification preferences."""

    def __init__(self, db: Database):
        self._db = db

    async def get_or_create(self, user_id: str) -> NotificationPreference:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM notification_preferences WHERE user_id=$1", user_id,
        )
        if row:
            return NotificationPreference(**dict(row))
        row = await self._db.pool.fetchrow(
            """INSERT INTO notification_preferences (user_id)
               VALUES ($1)
               RETURNING *""",
            user_id,
        )
        return NotificationPreference(**dict(row))

    async def update(
        self,
        user_id: str,
        push_enabled: Optional[bool] = None,
        push_declined: Optional[bool] = None,
        email_enabled: Optional[bool] = None,
        email_declined: Optional[bool] = None,
        email_event_types: Optional[dict] = None,
        email_digest_enabled: Optional[bool] = None,
        email_digest_interval_minutes: Optional[int] = None,
    ) -> NotificationPreference:
        pref = await self.get_or_create(user_id)
        updates = []
        params = []
        idx = 1
        if push_enabled is not None:
            updates.append(f"push_enabled=${idx}")
            params.append(push_enabled)
            idx += 1
        if push_declined is not None:
            updates.append(f"push_declined=${idx}")
            params.append(push_declined)
            idx += 1
        if push_enabled is True:
            updates.append(f"push_prompted_at=NOW()")
        if email_enabled is not None:
            updates.append(f"email_enabled=${idx}")
            params.append(email_enabled)
            idx += 1
        if email_declined is not None:
            updates.append(f"email_declined=${idx}")
            params.append(email_declined)
            idx += 1
        if email_event_types is not None:
            updates.append(f"email_event_types=${idx}")
            params.append(json.dumps(email_event_types))
            idx += 1
        if email_digest_enabled is not None:
            updates.append(f"email_digest_enabled=${idx}")
            params.append(email_digest_enabled)
            idx += 1
        if email_digest_interval_minutes is not None:
            updates.append(f"email_digest_interval_minutes=${idx}")
            params.append(email_digest_interval_minutes)
            idx += 1
        updates.append("updated_at=NOW()")
        params.append(user_id)
        set_clause = ", ".join(updates)
        await self._db.pool.execute(
            f"UPDATE notification_preferences SET {set_clause} WHERE user_id=${idx}",
            *params,
        )
        return await self.get_or_create(user_id)


class EmailRepository:
    """CRUD for email_notifications and email_delivery_log tables."""

    def __init__(self, db: Database):
        self._db = db

    # ── email_notifications ──────────────────────────────────────

    async def create_notification(
        self,
        idempotency_key: str,
        recipient_email: str,
        subject: str,
        body_html: str,
        body_text: str,
        template_id: str,
        event_type: str,
        correlation_id: uuid.UUID,
        approval_request_id: Optional[uuid.UUID] = None,
        session_id: Optional[uuid.UUID] = None,
        status: str = "queued",
        scheduled_at: Optional[datetime] = None,
    ) -> EmailNotification:
        """Insert a new email notification row. Returns None on idempotency conflict."""
        try:
            row = await self._db.pool.fetchrow(
                """INSERT INTO email_notifications
                    (idempotency_key, recipient_email, subject, body_html, body_text,
                     template_id, event_type, approval_request_id, session_id,
                     status, correlation_id, scheduled_at)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11, COALESCE($12, NOW()))
                   ON CONFLICT (idempotency_key) DO NOTHING
                   RETURNING *""",
                idempotency_key, recipient_email, subject, body_html, body_text,
                template_id, event_type, approval_request_id, session_id,
                status, correlation_id, scheduled_at,
            )
        except asyncpg.ForeignKeyViolationError:
            return None
        if row is None:
            return None
        return EmailNotification(**dict(row))

    async def get_notification(self, notification_id: uuid.UUID) -> Optional[EmailNotification]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM email_notifications WHERE id=$1", notification_id,
        )
        return EmailNotification(**dict(row)) if row else None

    async def get_by_idempotency_key(self, key: str) -> Optional[EmailNotification]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM email_notifications WHERE idempotency_key=$1", key,
        )
        return EmailNotification(**dict(row)) if row else None

    async def update_status(
        self,
        notification_id: uuid.UUID,
        status: str,
        sent_at: Optional[datetime] = None,
    ) -> Optional[EmailNotification]:
        """Transition notification to a new status."""
        parts = ["status=$1"]
        params: list[Any] = [status]
        idx = 2
        if sent_at is not None:
            parts.append(f"sent_at=${idx}")
            params.append(sent_at)
            idx += 1
        params.append(notification_id)
        set_clause = ", ".join(parts)
        row = await self._db.pool.fetchrow(
            f"UPDATE email_notifications SET {set_clause} WHERE id=${idx} RETURNING *",
            *params,
        )
        return EmailNotification(**dict(row)) if row else None

    async def increment_retry(self, notification_id: uuid.UUID) -> None:
        await self._db.pool.execute(
            "UPDATE email_notifications SET retry_count = retry_count + 1 WHERE id=$1",
            notification_id,
        )

    async def list_queued(self, limit: int = 100) -> list[EmailNotification]:
        """Fetch emails that are ready to send (queued and scheduled_at <= NOW)."""
        rows = await self._db.pool.fetch(
            """SELECT * FROM email_notifications
               WHERE status='queued' AND scheduled_at <= NOW()
               ORDER BY created_at ASC
               LIMIT $1""",
            limit,
        )
        return [EmailNotification(**dict(r)) for r in rows]

    async def list_digest_pending(
        self, recipient_email: str, limit: int = 200,
    ) -> list[EmailNotification]:
        rows = await self._db.pool.fetch(
            """SELECT * FROM email_notifications
               WHERE status='digest_pending' AND recipient_email=$1
               ORDER BY created_at ASC
               LIMIT $2""",
            recipient_email, limit,
        )
        return [EmailNotification(**dict(r)) for r in rows]

    async def mark_digest_batch(self, ids: list[uuid.UUID], status: str = "queued") -> int:
        """Transition a batch of digest_pending notifications to queued."""
        result = await self._db.pool.execute(
            "UPDATE email_notifications SET status=$1 WHERE id = ANY($2::uuid[])",
            status, ids,
        )
        return int(result.split()[-1])

    # ── email_delivery_log ───────────────────────────────────────

    async def create_delivery_log(
        self,
        notification_id: uuid.UUID,
        attempt_number: int,
        status: str,
        smtp_response_code: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> EmailDeliveryLog:
        row = await self._db.pool.fetchrow(
            """INSERT INTO email_delivery_log
                (notification_id, attempt_number, status, smtp_response_code, error_message)
               VALUES ($1,$2,$3,$4,$5)
               RETURNING *""",
            notification_id, attempt_number, status, smtp_response_code, error_message,
        )
        return EmailDeliveryLog(**dict(row))

    async def get_delivery_logs(
        self, notification_id: uuid.UUID,
    ) -> list[EmailDeliveryLog]:
        rows = await self._db.pool.fetch(
            """SELECT * FROM email_delivery_log
               WHERE notification_id=$1
               ORDER BY attempt_number ASC""",
            notification_id,
        )
        return [EmailDeliveryLog(**dict(r)) for r in rows]

    # ── Metrics ──────────────────────────────────────────────────

    async def count_by_status_24h(self) -> dict[str, int]:
        """Count email notifications by status in the last 24 hours."""
        rows = await self._db.pool.fetch(
            """SELECT status, COUNT(*)::int AS cnt
               FROM email_notifications
               WHERE created_at >= NOW() - INTERVAL '24 hours'
               GROUP BY status""",
        )
        return {r["status"]: r["cnt"] for r in rows}

    async def count_queued(self) -> int:
        row = await self._db.pool.fetchrow(
            "SELECT COUNT(*)::int AS cnt FROM email_notifications WHERE status='queued'",
        )
        return row["cnt"] if row else 0

    async def count_digest_pending(self) -> int:
        row = await self._db.pool.fetchrow(
            "SELECT COUNT(*)::int AS cnt FROM email_notifications WHERE status='digest_pending'",
        )
        return row["cnt"] if row else 0

    async def avg_delivery_time_24h(self) -> float:
        """Average delivery time (created_at → sent_at) in ms for the last 24h."""
        row = await self._db.pool.fetchrow(
            """SELECT AVG(EXTRACT(EPOCH FROM (sent_at - created_at)) * 1000)::float AS avg_ms
               FROM email_notifications
               WHERE status='sent' AND sent_at IS NOT NULL
                 AND created_at >= NOW() - INTERVAL '24 hours'""",
        )
        return round(row["avg_ms"], 1) if row and row["avg_ms"] is not None else 0.0

    async def count_suppressed_24h(self) -> int:
        """Count suppressed emails from audit log in the last 24h."""
        row = await self._db.pool.fetchrow(
            """SELECT COUNT(*)::int AS cnt FROM audit_log
               WHERE action='email_suppressed'
                 AND created_at >= NOW() - INTERVAL '24 hours'""",
        )
        return row["cnt"] if row else 0


# ── Feature 005: ServiceNow Service Catalog ─────────────────────────


class SNServiceCatalogRepository:
    """CRUD for sn_service_catalog table."""

    def __init__(self, db: Database):
        self._db = db

    async def list_active(self) -> list[SNServiceCatalog]:
        rows = await self._db.pool.fetch(
            "SELECT * FROM sn_service_catalog WHERE active=TRUE ORDER BY name"
        )
        result = []
        for r in rows:
            data = dict(r)
            if data.get("request_template") and isinstance(data["request_template"], str):
                data["request_template"] = json.loads(data["request_template"])
            result.append(SNServiceCatalog(**data))
        return result

    async def get_by_id(self, service_id: int) -> Optional[SNServiceCatalog]:
        row = await self._db.pool.fetchrow(
            "SELECT * FROM sn_service_catalog WHERE id=$1", service_id
        )
        if not row:
            return None
        data = dict(row)
        if data.get("request_template") and isinstance(data["request_template"], str):
            data["request_template"] = json.loads(data["request_template"])
        return SNServiceCatalog(**data)


class SNAccessRequestRepository:
    """CRUD for sn_access_requests table."""

    def __init__(self, db: Database):
        self._db = db

    async def create(
        self,
        requester_id: str,
        service_id: int,
        ticket_id: Optional[str] = None,
        ritm_id: Optional[str] = None,
        status: str = "requested",
        servicenow_state: Optional[str] = None,
        request_payload: Optional[dict] = None,
        response_payload: Optional[dict] = None,
    ) -> SNAccessRequest:
        row = await self._db.pool.fetchrow(
            """INSERT INTO sn_access_requests
                (requester_id, service_id, ticket_id, ritm_id, status,
                 servicenow_state, request_payload, response_payload)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
               RETURNING *""",
            requester_id, service_id, ticket_id, ritm_id, status,
            servicenow_state,
            json.dumps(request_payload) if request_payload else None,
            json.dumps(response_payload) if response_payload else None,
        )
        return SNAccessRequest(**dict(row))

    async def get_by_requester(self, requester_id: str) -> list[SNAccessRequest]:
        rows = await self._db.pool.fetch(
            """SELECT r.*, s.name as service_name
               FROM sn_access_requests r
               JOIN sn_service_catalog s ON r.service_id = s.id
               WHERE r.requester_id=$1
               ORDER BY r.created_at DESC""",
            requester_id,
        )
        return [SNAccessRequest(**dict(r)) for r in rows]

    async def get_pending_for_service(
        self, requester_id: str, service_id: int,
    ) -> Optional[SNAccessRequest]:
        row = await self._db.pool.fetchrow(
            """SELECT * FROM sn_access_requests
               WHERE requester_id=$1 AND service_id=$2
                 AND status IN ('requested', 'in_progress')
               LIMIT 1""",
            requester_id, service_id,
        )
        return SNAccessRequest(**dict(row)) if row else None

    async def update_status(
        self, request_id: int, status: str, servicenow_state: Optional[str] = None,
    ) -> None:
        await self._db.pool.execute(
            "UPDATE sn_access_requests SET status=$1, servicenow_state=$2, updated_at=NOW() WHERE id=$3",
            status, servicenow_state, request_id,
        )
