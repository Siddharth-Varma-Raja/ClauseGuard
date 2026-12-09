import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def _send_email(to_email: str, subject: str, body: str, *, require_config: bool) -> None:
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")  # Store in GCP Secret Manager
    if not smtp_user or not smtp_password:
        if require_config:
            raise KeyError("SMTP_USER and SMTP_PASSWORD must be configured")
        logger.info("SMTP not configured; skipping email '%s' to %s", subject, to_email)
        return
    from_email = os.environ.get("SMTP_FROM", smtp_user)

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"ClauseGuard <{from_email}>"
    msg["To"] = to_email
    msg.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
    except Exception as e:
        logger.error(f"Failed to send email '{subject}' to {to_email}: {e}")


def send_password_reset_email(to_email: str, reset_link: str) -> None:
    _send_email(
        to_email,
        "Reset your ClauseGuard password",
        (
            f"Hello,\n\n"
            f"Follow this link to reset your ClauseGuard password:\n\n"
            f"{reset_link}\n\n"
            f"If you didn't ask to reset your password, you can ignore this email.\n\n"
            f"Thanks,\nThe ClauseGuard Team"
        ),
        require_config=True,
    )


def send_account_deleted_email(to_email: str) -> None:
    """Send an optional confirmation email after account deletion."""
    _send_email(
        to_email,
        "Your ClauseGuard account has been deleted",
        (
            "Hello,\n\n"
            "This is a confirmation that your ClauseGuard account and all associated "
            "leases, notices, reports, chats, and preferences have been permanently deleted.\n\n"
            "If you ever want to use ClauseGuard again, you're welcome to create a new account anytime.\n\n"
            "Thanks,\nThe ClauseGuard Team"
        ),
        require_config=False,
    )