"""Email notification system for approval workflow escalations (Feature 004)."""

from src.email.config import EmailSettings
from src.email.service import EmailNotificationService

__all__ = [
    "EmailSettings",
    "EmailNotificationService",
]
