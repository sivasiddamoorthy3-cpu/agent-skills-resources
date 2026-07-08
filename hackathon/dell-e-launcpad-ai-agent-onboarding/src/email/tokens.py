from __future__ import annotations

import logging
from typing import Any, Optional

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

logger = logging.getLogger(__name__)


class TokenError(Exception):
    """Base error for token operations."""


class TokenExpiredError(TokenError):
    """Raised when a signed token has exceeded its max_age."""


class TokenInvalidError(TokenError):
    """Raised when a signed token has an invalid signature or is malformed."""


class SignedTokenManager:
    """Create and verify time-limited signed tokens for email action links.

    Uses itsdangerous URLSafeTimedSerializer for URL-safe, tamper-proof tokens.
    Tokens encode: approval_id, action, approver_email, escalation_level.
    Default max_age is 24 hours (86400 seconds).
    """

    def __init__(self, secret: str, max_age: int = 86400):
        self._serializer = URLSafeTimedSerializer(secret)
        self._max_age = max_age

    def create_action_token(
        self,
        approval_id: str,
        action: str,
        approver_email: str,
        escalation_level: int = 1,
    ) -> str:
        """Create a signed token for an approve/reject action link."""
        payload = {
            "approval_id": approval_id,
            "action": action,
            "approver_email": approver_email,
            "escalation_level": escalation_level,
        }
        return self._serializer.dumps(payload)

    def create_unsubscribe_token(self, email: str) -> str:
        """Create a signed token for the unsubscribe link."""
        return self._serializer.dumps({"email": email, "action": "unsubscribe"})

    def verify_token(self, token: str, max_age: Optional[int] = None) -> dict[str, Any]:
        """Verify and decode a signed token.

        Raises:
            TokenExpiredError: if the token has exceeded max_age.
            TokenInvalidError: if the token is malformed or tampered with.
        """
        age = max_age if max_age is not None else self._max_age
        try:
            return self._serializer.loads(token, max_age=age)
        except SignatureExpired as exc:
            logger.warning("Token expired: %s", exc)
            raise TokenExpiredError("Action link has expired") from exc
        except BadSignature as exc:
            logger.warning("Invalid token: %s", exc)
            raise TokenInvalidError("Action link is invalid") from exc
