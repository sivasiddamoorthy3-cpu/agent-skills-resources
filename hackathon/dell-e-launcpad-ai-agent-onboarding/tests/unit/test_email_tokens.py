"""Unit tests for SignedTokenManager (src/email/tokens.py)."""

import re
import time

import pytest

from src.email.tokens import SignedTokenManager, TokenExpiredError, TokenInvalidError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def manager() -> SignedTokenManager:
    """Return a SignedTokenManager with a fixed test secret."""
    return SignedTokenManager(secret="test-secret-key-for-unit-tests")


@pytest.fixture
def sample_payload() -> dict:
    """Standard payload used across several tests."""
    return {
        "approval_id": "apr-001",
        "action": "approve",
        "approver_email": "alice@example.com",
        "escalation_level": 2,
    }


# ---------------------------------------------------------------------------
# 1. create_action_token — produces a non-empty, URL-safe string
# ---------------------------------------------------------------------------

class TestCreateActionToken:
    def test_returns_non_empty_string(self, manager: SignedTokenManager) -> None:
        token = manager.create_action_token(
            approval_id="apr-001",
            action="approve",
            approver_email="alice@example.com",
            escalation_level=1,
        )
        assert isinstance(token, str)
        assert len(token) > 0

    def test_returns_url_safe_string(self, manager: SignedTokenManager) -> None:
        token = manager.create_action_token(
            approval_id="apr-001",
            action="reject",
            approver_email="bob@example.com",
        )
        # URLSafeTimedSerializer produces base64url with dots as separators
        assert re.fullmatch(r"[A-Za-z0-9\-_.]+", token), (
            f"Token contains non-URL-safe characters: {token}"
        )

    def test_default_escalation_level_is_one(self, manager: SignedTokenManager) -> None:
        token = manager.create_action_token(
            approval_id="apr-002",
            action="approve",
            approver_email="carol@example.com",
        )
        payload = manager.verify_token(token)
        assert payload["escalation_level"] == 1


# ---------------------------------------------------------------------------
# 2. verify_token — round-trip: create → verify → correct payload
# ---------------------------------------------------------------------------

class TestVerifyTokenRoundTrip:
    def test_round_trip_returns_correct_payload(
        self, manager: SignedTokenManager, sample_payload: dict
    ) -> None:
        token = manager.create_action_token(**sample_payload)
        decoded = manager.verify_token(token)

        assert decoded["approval_id"] == sample_payload["approval_id"]
        assert decoded["action"] == sample_payload["action"]
        assert decoded["approver_email"] == sample_payload["approver_email"]
        assert decoded["escalation_level"] == sample_payload["escalation_level"]

    def test_round_trip_all_keys_present(
        self, manager: SignedTokenManager, sample_payload: dict
    ) -> None:
        token = manager.create_action_token(**sample_payload)
        decoded = manager.verify_token(token)

        expected_keys = {"approval_id", "action", "approver_email", "escalation_level"}
        assert expected_keys == set(decoded.keys())

    def test_different_payloads_produce_different_tokens(
        self, manager: SignedTokenManager
    ) -> None:
        token_a = manager.create_action_token(
            approval_id="apr-A", action="approve", approver_email="a@x.com"
        )
        token_b = manager.create_action_token(
            approval_id="apr-B", action="reject", approver_email="b@x.com"
        )
        assert token_a != token_b


# ---------------------------------------------------------------------------
# 3. Expired token — verify_token with max_age=0 raises TokenExpiredError
# ---------------------------------------------------------------------------

class TestExpiredToken:
    def test_expired_token_raises_token_expired_error(
        self, manager: SignedTokenManager
    ) -> None:
        token = manager.create_action_token(
            approval_id="apr-exp",
            action="approve",
            approver_email="expired@example.com",
        )
        # Wait just over a second so the token age > 0
        time.sleep(1)

        with pytest.raises(TokenExpiredError):
            manager.verify_token(token, max_age=0)


# ---------------------------------------------------------------------------
# 4. Tampered token — modifying a valid token raises TokenInvalidError
# ---------------------------------------------------------------------------

class TestTamperedToken:
    def test_tampered_token_raises_token_invalid_error(
        self, manager: SignedTokenManager
    ) -> None:
        token = manager.create_action_token(
            approval_id="apr-tamper",
            action="approve",
            approver_email="tamper@example.com",
        )
        # Flip a character in the middle of the token to simulate tampering
        mid = len(token) // 2
        flipped = "X" if token[mid] != "X" else "Y"
        tampered_token = token[:mid] + flipped + token[mid + 1:]

        with pytest.raises(TokenInvalidError):
            manager.verify_token(tampered_token)

    def test_completely_bogus_token_raises_token_invalid_error(
        self, manager: SignedTokenManager
    ) -> None:
        with pytest.raises(TokenInvalidError):
            manager.verify_token("not-a-real-token")

    def test_empty_token_raises_token_invalid_error(
        self, manager: SignedTokenManager
    ) -> None:
        with pytest.raises(TokenInvalidError):
            manager.verify_token("")

    def test_truncated_token_raises_token_invalid_error(
        self, manager: SignedTokenManager
    ) -> None:
        token = manager.create_action_token(
            approval_id="apr-trunc",
            action="approve",
            approver_email="trunc@example.com",
        )
        truncated = token[: len(token) // 2]

        with pytest.raises(TokenInvalidError):
            manager.verify_token(truncated)


# ---------------------------------------------------------------------------
# 5. create_unsubscribe_token — round-trip produces {email, action: "unsubscribe"}
# ---------------------------------------------------------------------------

class TestUnsubscribeToken:
    def test_round_trip_unsubscribe(self, manager: SignedTokenManager) -> None:
        email = "unsub@example.com"
        token = manager.create_unsubscribe_token(email)
        decoded = manager.verify_token(token)

        assert decoded["email"] == email
        assert decoded["action"] == "unsubscribe"

    def test_unsubscribe_token_is_url_safe(self, manager: SignedTokenManager) -> None:
        token = manager.create_unsubscribe_token("test@example.com")
        assert re.fullmatch(r"[A-Za-z0-9\-_.]+", token), (
            f"Unsubscribe token contains non-URL-safe characters: {token}"
        )

    def test_unsubscribe_token_only_has_expected_keys(
        self, manager: SignedTokenManager
    ) -> None:
        token = manager.create_unsubscribe_token("keys@example.com")
        decoded = manager.verify_token(token)
        assert set(decoded.keys()) == {"email", "action"}


# ---------------------------------------------------------------------------
# 6. URL-safe encoding — tokens contain only URL-safe characters
# ---------------------------------------------------------------------------

class TestURLSafeEncoding:
    """Verify tokens produced by both factory methods are URL-safe."""

    _url_safe_pattern = re.compile(r"^[A-Za-z0-9\-_.]+$")

    def test_action_token_url_safe(self, manager: SignedTokenManager) -> None:
        token = manager.create_action_token(
            approval_id="apr-url",
            action="approve",
            approver_email="url@example.com",
        )
        assert self._url_safe_pattern.match(token), (
            f"Action token is not URL-safe: {token}"
        )

    def test_unsubscribe_token_url_safe(self, manager: SignedTokenManager) -> None:
        token = manager.create_unsubscribe_token("urlsafe@example.com")
        assert self._url_safe_pattern.match(token), (
            f"Unsubscribe token is not URL-safe: {token}"
        )

    def test_special_chars_in_payload_still_url_safe(
        self, manager: SignedTokenManager
    ) -> None:
        """Even when the payload contains special characters, the token is URL-safe."""
        token = manager.create_action_token(
            approval_id="apr/special?id=1&x=2",
            action="approve+confirm",
            approver_email="user+tag@example.com",
            escalation_level=3,
        )
        assert self._url_safe_pattern.match(token), (
            f"Token with special payload chars is not URL-safe: {token}"
        )


# ---------------------------------------------------------------------------
# 7. Different secrets produce different tokens for the same payload
# ---------------------------------------------------------------------------

class TestDifferentSecrets:
    def test_different_secrets_produce_different_tokens(self) -> None:
        manager_a = SignedTokenManager(secret="secret-alpha")
        manager_b = SignedTokenManager(secret="secret-beta")

        kwargs = {
            "approval_id": "apr-sec",
            "action": "approve",
            "approver_email": "sec@example.com",
            "escalation_level": 1,
        }

        token_a = manager_a.create_action_token(**kwargs)
        token_b = manager_b.create_action_token(**kwargs)

        assert token_a != token_b

    def test_token_from_wrong_secret_fails_verification(self) -> None:
        manager_a = SignedTokenManager(secret="secret-alpha")
        manager_b = SignedTokenManager(secret="secret-beta")

        token = manager_a.create_action_token(
            approval_id="apr-wrong",
            action="approve",
            approver_email="wrong@example.com",
        )

        with pytest.raises(TokenInvalidError):
            manager_b.verify_token(token)
