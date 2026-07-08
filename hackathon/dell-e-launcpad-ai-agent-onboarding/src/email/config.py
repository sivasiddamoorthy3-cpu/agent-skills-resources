from __future__ import annotations

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class EmailSettings(BaseSettings):
    """Email notification configuration.

    Reads from environment variables / .env file.
    Follows the same pattern as TeamsConfig and RealtimeSettings.
    """

    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "noreply@example.com"
    smtp_tls: bool = True

    email_from_name: str = "LaunchPad AI"
    email_action_token_secret: str = "change-me-in-production-min-32-chars!!"
    email_action_token_max_age: int = 86400  # 24 hours in seconds
    email_rate_limit_per_second: int = 10
    email_retry_max: int = 3
    email_digest_default_interval: int = 3600  # 1 hour in seconds

    model_config = {"env_file": ".env", "extra": "ignore"}
