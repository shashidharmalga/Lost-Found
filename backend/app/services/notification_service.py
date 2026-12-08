import logging
import smtplib
import uuid
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import NotificationType
from app.models.notification import Notification
from app.models.user import User

logger = logging.getLogger(__name__)


def is_smtp_configured() -> bool:
    settings = get_settings()
    return bool(settings.SMTP_HOST and settings.SMTP_FROM_EMAIL)


def send_email_if_configured(
    *, to_email: str, subject: str, body: str, reply_to: str | None = None
) -> bool:
    """Send an email only when SMTP is explicitly configured; never fabricate delivery."""
    settings = get_settings()
    if not is_smtp_configured():
        logger.debug("SMTP not configured; skipping email dispatch", extra={"extra_data": {"subject": subject}})
        return False

    msg = EmailMessage()
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = to_email
    msg["Subject"] = subject
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("Failed to send SMTP notification", extra={"extra_data": {"error": str(exc)}})
        return False


def create_notification(
    db: Session,
    *,
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
    title: str,
    message: str,
    notification_type: NotificationType,
    related_entity_type: str | None = None,
    related_entity_id: uuid.UUID | None = None,
) -> Notification:
    notification = Notification(
        user_id=user_id,
        organization_id=organization_id,
        title=title,
        message=message,
        notification_type=notification_type,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )
    db.add(notification)

    user = db.scalar(select(User).where(User.id == user_id))
    if user and (user.notification_preferences or {}).get("email", True):
        send_email_if_configured(to_email=user.email, subject=f"[Lost & Found] {title}", body=message)

    return notification
