from __future__ import annotations

import asyncio
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import aiosmtplib
from opentelemetry import trace

from src.email.config import EmailSettings
from src.tools.circuit_breaker import CircuitOpenError, get_circuit_breaker

logger = logging.getLogger(__name__)
tracer = trace.get_tracer("email.sender")


class EmailSendError(Exception):
    """Raised when email delivery fails."""

    def __init__(self, message: str, smtp_code: Optional[int] = None, is_permanent: bool = False):
        super().__init__(message)
        self.smtp_code = smtp_code
        self.is_permanent = is_permanent


class AsyncSMTPSender:
    """Send emails via SMTP with circuit breaker and retry.

    Wraps aiosmtplib for async sending. Uses the project's existing
    CircuitBreaker (registered as 'email_smtp') and exponential backoff retry.
    """

    BACKOFF_DELAYS = [1.0, 4.0, 16.0]

    def __init__(self, settings: EmailSettings):
        self._settings = settings
        self._cb = get_circuit_breaker("email_smtp")

    @property
    def circuit_breaker_state(self) -> str:
        return self._cb.state.value

    async def send(
        self,
        recipient: str,
        subject: str,
        body_html: str,
        body_text: str,
        max_retries: int = 3,
    ) -> tuple[bool, Optional[int], Optional[str]]:
        """Send an email via SMTP with circuit breaker and retry.

        Returns:
            (success, smtp_code, error_message)
        """
        with tracer.start_as_current_span("email.send", attributes={
            "email.recipient": recipient,
            "email.subject": subject[:100],
            "email.max_retries": max_retries,
        }) as span:
            msg = self._build_message(recipient, subject, body_html, body_text)

            last_error: Optional[str] = None
            last_code: Optional[int] = None

            for attempt in range(max_retries + 1):
                try:
                    code, error = await self._send_with_circuit_breaker(msg)
                    span.set_attribute("email.success", True)
                    span.set_attribute("email.smtp_code", code)
                    span.set_attribute("email.attempts", attempt + 1)
                    return True, code, None
                except CircuitOpenError:
                    logger.warning("Email circuit breaker OPEN, skipping send to %s", recipient)
                    span.set_attribute("email.success", False)
                    span.set_attribute("email.circuit_breaker_open", True)
                    span.add_event("email.circuit_breaker_tripped")
                    return False, None, "circuit_breaker_open"
                except EmailSendError as exc:
                    last_error = str(exc)
                    last_code = exc.smtp_code
                    if exc.is_permanent:
                        logger.error("Permanent email failure to %s: %s (code=%s)", recipient, exc, exc.smtp_code)
                        span.set_attribute("email.success", False)
                        span.set_attribute("email.smtp_code", exc.smtp_code or 0)
                        span.set_attribute("email.permanent_failure", True)
                        span.add_event("email.bounce", {"smtp_code": exc.smtp_code or 0, "error": str(exc)})
                        return False, exc.smtp_code, last_error
                    if attempt < max_retries:
                        delay = self.BACKOFF_DELAYS[min(attempt, len(self.BACKOFF_DELAYS) - 1)]
                        logger.warning(
                            "Email send attempt %d/%d failed for %s, retrying in %.1fs: %s",
                            attempt + 1, max_retries, recipient, delay, exc,
                        )
                        span.add_event("email.retry", {
                            "attempt": attempt + 1,
                            "delay_seconds": delay,
                            "error": str(exc),
                        })
                        await asyncio.sleep(delay)
                    else:
                        logger.error("All %d email retries exhausted for %s: %s", max_retries, recipient, exc)
                except Exception as exc:
                    last_error = str(exc)
                    if attempt < max_retries:
                        delay = self.BACKOFF_DELAYS[min(attempt, len(self.BACKOFF_DELAYS) - 1)]
                        logger.warning(
                            "Email send attempt %d/%d unexpected error for %s, retrying in %.1fs: %s",
                            attempt + 1, max_retries, recipient, delay, exc,
                        )
                        span.add_event("email.retry", {
                            "attempt": attempt + 1,
                            "delay_seconds": delay,
                            "error": str(exc),
                        })
                        await asyncio.sleep(delay)
                    else:
                        logger.error("All %d email retries exhausted for %s: %s", max_retries, recipient, exc)

            span.set_attribute("email.success", False)
            span.set_attribute("email.attempts", max_retries + 1)
            if last_code:
                span.set_attribute("email.smtp_code", last_code)
            return False, last_code, last_error

    async def _send_with_circuit_breaker(self, msg: MIMEMultipart) -> tuple[int, str]:
        """Send through circuit breaker, raising EmailSendError on SMTP failure."""

        async def _do_send() -> tuple[int, str]:
            return await self._smtp_send(msg)

        return await self._cb.call(_do_send)

    async def _smtp_send(self, msg: MIMEMultipart) -> tuple[int, str]:
        """Perform the actual SMTP send via aiosmtplib."""
        try:
            kwargs = {
                "hostname": self._settings.smtp_host,
                "port": self._settings.smtp_port,
            }
            if self._settings.smtp_tls:
                kwargs["start_tls"] = True

            responses, _ = await aiosmtplib.send(
                msg,
                **kwargs,
                username=self._settings.smtp_user or None,
                password=self._settings.smtp_password.get_secret_value() or None,
            )
            # aiosmtplib.send returns dict of {recipient: (code, message)}
            for recipient, (code, message) in responses.items():
                if code >= 500:
                    raise EmailSendError(
                        f"SMTP permanent failure: {code} {message}",
                        smtp_code=code,
                        is_permanent=True,
                    )
                if code >= 400:
                    raise EmailSendError(
                        f"SMTP transient failure: {code} {message}",
                        smtp_code=code,
                        is_permanent=False,
                    )
            return 250, "OK"
        except aiosmtplib.SMTPResponseException as exc:
            is_perm = exc.code >= 500 if hasattr(exc, "code") else False
            raise EmailSendError(
                f"SMTP error: {exc}",
                smtp_code=getattr(exc, "code", None),
                is_permanent=is_perm,
            ) from exc
        except (aiosmtplib.SMTPException, OSError, asyncio.TimeoutError) as exc:
            raise EmailSendError(f"SMTP connection error: {exc}", is_permanent=False) from exc

    def _build_message(
        self, recipient: str, subject: str, body_html: str, body_text: str
    ) -> MIMEMultipart:
        """Build a multipart MIME message (HTML + plaintext)."""
        msg = MIMEMultipart("alternative")
        msg["From"] = f"{self._settings.email_from_name} <{self._settings.smtp_from}>"
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.attach(MIMEText(body_text, "plain", "utf-8"))
        msg.attach(MIMEText(body_html, "html", "utf-8"))
        return msg
