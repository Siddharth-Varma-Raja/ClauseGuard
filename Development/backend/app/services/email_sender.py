import logging
import os
import smtplib
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def send_password_reset_email(to_email: str, reset_link: str) -> None:
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ["SMTP_USER"]
    smtp_password = os.environ["SMTP_PASSWORD"]  # Store in GCP Secret Manager
    from_email = os.environ.get("SMTP_FROM", smtp_user)

    msg = EmailMessage()
    msg["Subject"] = "Reset your ClauseGuard password"
    msg["From"] = f"ClauseGuard <{from_email}>"
    msg["To"] = to_email
    msg.set_content(
        f"Hello,\n\n"
        f"Follow this link to reset your ClauseGuard password:\n\n"
        f"{reset_link}\n\n"
        f"If you didn't ask to reset your password, you can ignore this email.\n\n"
        f"Thanks,\nThe ClauseGuard Team"
    )

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
    except Exception as e:
        logger.error(f"Failed to send password reset email to {to_email}: {e}")