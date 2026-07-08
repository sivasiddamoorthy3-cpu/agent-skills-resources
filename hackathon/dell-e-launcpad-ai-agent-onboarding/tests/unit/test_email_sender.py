"""Unit tests for AsyncSMTPSender (email sending with circuit breaker + retry)."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from src.email.sender import AsyncSMTPSender, EmailSendError
from src.email.config import EmailSettings
from src.tools.circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def settings():
    """Minimal EmailSettings with deterministic values for testing."""
    return EmailSettings(
        smtp_host="smtp.test.local",
        smtp_port=587,
        smtp_user="testuser",
        smtp_password="testpass",
        smtp_from="sender@test.local",
        smtp_tls=False,
        email_from_name="Test Sender",
    )


@pytest.fixture
def fresh_cb():
    """Return a fresh CircuitBreaker (not shared via the module-level cache)."""
    return CircuitBreaker(system="email_smtp_test", failure_threshold=5, recovery_timeout=60.0)


@pytest.fixture
def sender(settings, fresh_cb):
    """AsyncSMTPSender wired to a fresh circuit breaker with zero-delay backoff."""
    with patch("src.email.sender.get_circuit_breaker", return_value=fresh_cb):
        s = AsyncSMTPSender(settings)
    s.BACKOFF_DELAYS = [0, 0, 0]
    return s


# ---------------------------------------------------------------------------
# 1. Successful email send
# ---------------------------------------------------------------------------

class TestSuccessfulSend:
    """Verify happy-path email delivery."""

    @pytest.mark.asyncio
    async def test_send_returns_success_tuple(self, sender):
        """aiosmtplib.send called once and returns (True, 250, None)."""
        mock_responses = {"recipient@test.local": (250, "2.0.0 OK")}
        with patch("aiosmtplib.send", new_callable=AsyncMock, return_value=(mock_responses, "OK")):
            success, code, error = await sender.send(
                recipient="recipient@test.local",
                subject="Hello",
                body_html="<p>Hi</p>",
                body_text="Hi",
            )

        assert success is True
        assert code == 250
        assert error is None

    @pytest.mark.asyncio
    async def test_aiosmtplib_send_called_with_correct_kwargs(self, sender, settings):
        """Verify hostname, port, credentials passed to aiosmtplib.send."""
        mock_responses = {"r@t.com": (250, "OK")}
        with patch("aiosmtplib.send", new_callable=AsyncMock, return_value=(mock_responses, "OK")) as mock_send:
            await sender.send("r@t.com", "Sub", "<b>body</b>", "body")

        _, kwargs = mock_send.call_args
        assert kwargs["hostname"] == "smtp.test.local"
        assert kwargs["port"] == 587
        assert kwargs["username"] == "testuser"
        assert kwargs["password"] == "testpass"
        # smtp_tls=False  so start_tls should NOT be present
        assert "start_tls" not in kwargs

    @pytest.mark.asyncio
    async def test_tls_kwarg_present_when_enabled(self, fresh_cb):
        """When smtp_tls=True, start_tls=True is passed."""
        tls_settings = EmailSettings(
            smtp_host="smtp.test.local",
            smtp_port=465,
            smtp_tls=True,
            smtp_user="u",
            smtp_password="p",
            smtp_from="a@b.com",
        )
        with patch("src.email.sender.get_circuit_breaker", return_value=fresh_cb):
            s = AsyncSMTPSender(tls_settings)
        s.BACKOFF_DELAYS = [0, 0, 0]

        mock_responses = {"r@t.com": (250, "OK")}
        with patch("aiosmtplib.send", new_callable=AsyncMock, return_value=(mock_responses, "OK")) as mock_send:
            await s.send("r@t.com", "Sub", "<b>hi</b>", "hi")

        _, kwargs = mock_send.call_args
        assert kwargs["start_tls"] is True


# ---------------------------------------------------------------------------
# 2. Circuit breaker open -> no SMTP attempt
# ---------------------------------------------------------------------------

class TestCircuitBreakerOpen:
    """When circuit breaker is OPEN, SMTP is never contacted."""

    @pytest.mark.asyncio
    async def test_returns_circuit_breaker_open_immediately(self, sender):
        """Should return (False, None, 'circuit_breaker_open')."""
        # Force the circuit breaker into OPEN state and pin last_failure_time
        # so the state property doesn't auto-transition to HALF_OPEN.
        import time
        sender._cb._state = CircuitState.OPEN
        sender._cb._failure_count = sender._cb._failure_threshold
        sender._cb._last_failure_time = time.monotonic()

        with patch("aiosmtplib.send", new_callable=AsyncMock) as mock_send:
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi",
            )

        assert success is False
        assert code is None
        assert error == "circuit_breaker_open"
        mock_send.assert_not_called()


# ---------------------------------------------------------------------------
# 3. SMTP transient failure (4xx) -> retries with backoff, then fails
# ---------------------------------------------------------------------------

class TestTransientFailure:
    """4xx SMTP response triggers retries."""

    @pytest.mark.asyncio
    async def test_retries_on_4xx_then_fails(self, sender):
        """All attempts fail with 450 -> returns (False, 450, error_msg)."""
        mock_responses = {"r@t.com": (450, "4.7.1 Try again later")}

        with patch("aiosmtplib.send", new_callable=AsyncMock, return_value=(mock_responses, "")) as mock_send:
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi", max_retries=3,
            )

        assert success is False
        assert code == 450
        assert "transient" in error.lower()
        # initial attempt + 3 retries = 4 calls
        assert mock_send.call_count == 4

    @pytest.mark.asyncio
    async def test_transient_then_success(self, sender):
        """First attempt 450, second attempt 250 -> succeeds."""
        fail_resp = ({"r@t.com": (450, "Try later")}, "")
        ok_resp = ({"r@t.com": (250, "OK")}, "OK")

        with patch("aiosmtplib.send", new_callable=AsyncMock, side_effect=[fail_resp, ok_resp]):
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi", max_retries=3,
            )

        assert success is True
        assert code == 250
        assert error is None


# ---------------------------------------------------------------------------
# 4. SMTP permanent failure (5xx) -> no retry
# ---------------------------------------------------------------------------

class TestPermanentFailure:
    """5xx SMTP response stops immediately with is_permanent flag."""

    @pytest.mark.asyncio
    async def test_no_retry_on_5xx(self, sender):
        """550 response -> returns immediately, only 1 SMTP call."""
        mock_responses = {"r@t.com": (550, "5.1.1 User unknown")}

        with patch("aiosmtplib.send", new_callable=AsyncMock, return_value=(mock_responses, "")) as mock_send:
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi", max_retries=3,
            )

        assert success is False
        assert code == 550
        assert "permanent" in error.lower()
        # Must not retry - only 1 call
        assert mock_send.call_count == 1

    @pytest.mark.asyncio
    async def test_smtp_response_exception_5xx(self, sender):
        """aiosmtplib.SMTPResponseException with code >= 500 -> permanent, no retry."""
        import aiosmtplib

        exc = aiosmtplib.SMTPResponseException(550, "Mailbox not found")

        with patch("aiosmtplib.send", new_callable=AsyncMock, side_effect=exc) as mock_send:
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi", max_retries=3,
            )

        assert success is False
        assert code == 550
        assert mock_send.call_count == 1


# ---------------------------------------------------------------------------
# 5. Connection error (OSError) -> retries then fails
# ---------------------------------------------------------------------------

class TestConnectionError:
    """OSError during SMTP connection triggers retry logic."""

    @pytest.mark.asyncio
    async def test_oserror_retries_then_fails(self, sender):
        """OSError on every attempt -> exhausts retries."""
        with patch(
            "aiosmtplib.send",
            new_callable=AsyncMock,
            side_effect=OSError("Connection refused"),
        ) as mock_send:
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi", max_retries=2,
            )

        assert success is False
        assert code is None
        assert "connection" in error.lower()
        # initial + 2 retries = 3
        assert mock_send.call_count == 3

    @pytest.mark.asyncio
    async def test_oserror_then_success(self, sender):
        """First call raises OSError, second succeeds."""
        ok_resp = ({"r@t.com": (250, "OK")}, "OK")

        with patch(
            "aiosmtplib.send",
            new_callable=AsyncMock,
            side_effect=[OSError("Timeout"), ok_resp],
        ):
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi", max_retries=3,
            )

        assert success is True
        assert code == 250
        assert error is None

    @pytest.mark.asyncio
    async def test_timeout_error_retries(self, sender):
        """asyncio.TimeoutError also triggers retries."""
        import asyncio as aio

        with patch(
            "aiosmtplib.send",
            new_callable=AsyncMock,
            side_effect=aio.TimeoutError(),
        ) as mock_send:
            success, code, error = await sender.send(
                "r@t.com", "Sub", "<p>hi</p>", "hi", max_retries=1,
            )

        assert success is False
        assert mock_send.call_count == 2  # initial + 1 retry


# ---------------------------------------------------------------------------
# 6. Circuit breaker state property
# ---------------------------------------------------------------------------

class TestCircuitBreakerStateProperty:
    """The .circuit_breaker_state property reflects underlying CB state."""

    def test_initial_state_is_closed(self, sender):
        assert sender.circuit_breaker_state == "closed"

    def test_state_reflects_open(self, sender):
        sender._cb._state = CircuitState.OPEN
        sender._cb._last_failure_time = float("inf")  # prevent auto half-open
        assert sender.circuit_breaker_state == "open"

    def test_state_reflects_half_open(self, sender):
        sender._cb._state = CircuitState.HALF_OPEN
        assert sender.circuit_breaker_state == "half_open"

    @pytest.mark.asyncio
    async def test_state_closed_after_successful_send(self, sender):
        mock_responses = {"r@t.com": (250, "OK")}
        with patch("aiosmtplib.send", new_callable=AsyncMock, return_value=(mock_responses, "OK")):
            await sender.send("r@t.com", "Sub", "<b>x</b>", "x")
        assert sender.circuit_breaker_state == "closed"


# ---------------------------------------------------------------------------
# 7. Message building: From, To, Subject, HTML + plaintext parts
# ---------------------------------------------------------------------------

class TestMessageBuilding:
    """Verify _build_message produces correct MIME structure."""

    def test_from_header(self, sender):
        msg = sender._build_message("a@b.com", "Subj", "<p>html</p>", "text")
        assert msg["From"] == "Test Sender <sender@test.local>"

    def test_to_header(self, sender):
        msg = sender._build_message("recipient@example.com", "S", "<p>h</p>", "t")
        assert msg["To"] == "recipient@example.com"

    def test_subject_header(self, sender):
        msg = sender._build_message("a@b.com", "Welcome!", "<p>h</p>", "t")
        assert msg["Subject"] == "Welcome!"

    def test_multipart_alternative(self, sender):
        msg = sender._build_message("a@b.com", "S", "<p>html</p>", "plain text")
        assert msg.get_content_type() == "multipart/alternative"

    def test_plaintext_part(self, sender):
        msg = sender._build_message("a@b.com", "S", "<p>html</p>", "plain text body")
        parts = msg.get_payload()
        text_part = parts[0]
        assert text_part.get_content_type() == "text/plain"
        assert "plain text body" in text_part.get_payload(decode=True).decode("utf-8")

    def test_html_part(self, sender):
        msg = sender._build_message("a@b.com", "S", "<p>html body</p>", "text")
        parts = msg.get_payload()
        html_part = parts[1]
        assert html_part.get_content_type() == "text/html"
        assert "<p>html body</p>" in html_part.get_payload(decode=True).decode("utf-8")

    def test_part_order_text_then_html(self, sender):
        """RFC 2046: last part is preferred, so HTML should be second."""
        msg = sender._build_message("a@b.com", "S", "<p>h</p>", "t")
        parts = msg.get_payload()
        assert len(parts) == 2
        assert parts[0].get_content_type() == "text/plain"
        assert parts[1].get_content_type() == "text/html"

    @pytest.mark.asyncio
    async def test_message_passed_to_aiosmtplib(self, sender):
        """The MIMEMultipart built by _build_message is what gets sent."""
        mock_responses = {"r@t.com": (250, "OK")}
        with patch("aiosmtplib.send", new_callable=AsyncMock, return_value=(mock_responses, "OK")) as mock_send:
            await sender.send("r@t.com", "Hello", "<b>hi</b>", "hi")

        sent_msg = mock_send.call_args[0][0]
        assert sent_msg["Subject"] == "Hello"
        assert sent_msg["To"] == "r@t.com"
