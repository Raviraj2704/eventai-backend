# ============================================================================
# Email Utilities
# ============================================================================
# File: app/utils/email.py
# Purpose: Email sending via Brevo HTTPS API
# Status: Production-Ready

import logging
import os
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

DEFAULT_FRONTEND_URL = "https://frontend-livid-two-96gqet7oy4.vercel.app"


def _get_sender_email() -> str:
    return (
        os.getenv("SENDER_EMAIL")
        or os.getenv("BREVO_SENDER_EMAIL")
        or os.getenv("FROM_EMAIL")
        or getattr(settings, "mailgun_from_email", "")
    )


def _get_sender_name() -> str:
    return os.getenv("SENDER_NAME") or getattr(settings, "mailgun_from_name", "EventAI")


# ============================================================================
# EMAIL TEMPLATES
# ============================================================================

def get_welcome_email_body(username: str) -> tuple:
    """Get welcome email template."""
    subject = "Welcome to EventAI Platform!"
    support_email = _get_sender_email() or "support@eventai.app"

    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <h1>Welcome to EventAI, {username}!</h1>

            <p>We're excited to have you join our community of event enthusiasts, speakers, and learners.</p>

            <h2>Get Started:</h2>
            <ul>
                <li>Complete your profile to help others get to know you</li>
                <li>Browse upcoming sessions and events</li>
                <li>Connect with speakers and fellow attendees</li>
                <li>Explore learning paths and challenges</li>
            </ul>

            <p>If you have any questions, feel free to contact us at {support_email}</p>

            <p>Happy learning!</p>
            <p>The EventAI Team</p>
        </body>
    </html>
    """

    return subject, html_body


def get_verification_email_body(username: str, verification_code: str) -> tuple:
    """Get email verification template."""
    subject = "Verify Your Email Address - EventAI"

    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <h1>Email Verification Required</h1>

            <p>Hi {username},</p>

            <p>To complete your registration on EventAI, please verify your email address by entering the following code:</p>

            <div style="text-align: center; margin: 30px 0;">
                <h2 style="letter-spacing: 5px; color: #111827;">{verification_code}</h2>
            </div>

            <p>This code will expire in 15 minutes.</p>

            <p>If you didn't create this account, please ignore this email.</p>

            <p>The EventAI Team</p>
        </body>
    </html>
    """

    return subject, html_body


def get_password_reset_email_body(username: str, reset_token: str, reset_url: str) -> tuple:
    """Get password reset template."""
    subject = "Reset Your Password - EventAI"

    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <h1>Password Reset Request</h1>

            <p>Hi {username},</p>

            <p>We received a request to reset your password. Click the link below to proceed:</p>

            <p style="margin: 30px 0;">
                <a href="{reset_url}" style="background-color: #111827; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">
                    Reset Password
                </a>
            </p>

            <p>This link will expire in 1 hour.</p>

            <p>If you didn't request this reset, please ignore this email.</p>

            <p>The EventAI Team</p>
        </body>
    </html>
    """

    return subject, html_body


def get_announcement_email_body(title: str, content: str) -> tuple:
    """Get announcement email template."""
    subject = f"{title} - EventAI"

    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <h1>{title}</h1>

            <div style="background-color: #f8f9fa; padding: 20px; border-radius: 5px;">
                {content}
            </div>

            <p>Log in to EventAI to see more details.</p>

            <p>The EventAI Team</p>
        </body>
    </html>
    """

    return subject, html_body


def get_session_reminder_email_body(username: str, session_title: str, start_time: str) -> tuple:
    """Get session reminder template."""
    subject = f"Reminder: {session_title} starts soon!"

    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <h1>Session Reminder</h1>

            <p>Hi {username},</p>

            <p>Don't forget! Your registered session is starting soon:</p>

            <div style="background-color: #f3f4f6; padding: 20px; border-radius: 5px; margin: 20px 0;">
                <h3>{session_title}</h3>
                <p><strong>Start Time:</strong> {start_time}</p>
            </div>

            <p>Log in to EventAI to join the session.</p>

            <p>The EventAI Team</p>
        </body>
    </html>
    """

    return subject, html_body


def get_badge_earned_email_body(username: str, badge_name: str) -> tuple:
    """Get badge earned template."""
    subject = f"Congratulations! You earned the {badge_name} badge!"

    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
            <h1>Achievement Unlocked!</h1>

            <p>Hi {username},</p>

            <p>Congratulations! You've earned the <strong>{badge_name}</strong> badge for your participation and engagement on EventAI.</p>

            <p>Keep up the great work and earn more badges!</p>

            <p>The EventAI Team</p>
        </body>
    </html>
    """

    return subject, html_body


# ============================================================================
# EMAIL SENDING (BREVO HTTPS API)
# ============================================================================

def send_email(
    to_email: str,
    subject: str,
    html_body: str,
    text_body: Optional[str] = None,
    reply_to: Optional[str] = None,
) -> bool:
    """Send email via Brevo HTTPS API (works on Render free tier)."""
    api_key = os.getenv("BREVO_API_KEY")
    sender_email = _get_sender_email()
    sender_name = _get_sender_name()

    if not api_key or not sender_email:
        logger.error("Brevo send failed: BREVO_API_KEY or sender email env var is missing.")
        return False

    payload = {
        "sender": {"name": sender_name, "email": sender_email},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html_body,
        "textContent": text_body or subject,
    }

    if reply_to:
        payload["replyTo"] = {"email": reply_to}

    try:
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json=payload,
            timeout=15.0,
        )

        if response.status_code in (200, 201, 202):
            logger.info(f"Email sent successfully to {to_email}")
            return True

        logger.error(f"Brevo send failed: {response.status_code} - {response.text}")
        return False

    except Exception as e:
        logger.error(f"Error sending email to {to_email}: {e}")
        return False


# ============================================================================
# CONVENIENCE HELPERS
# ============================================================================

def send_welcome_email(user_email: str, username: str) -> bool:
    """Send welcome email."""
    subject, html_body = get_welcome_email_body(username)
    return send_email(user_email, subject, html_body)


def send_verification_email(user_email: str, username: str, verification_code: str) -> bool:
    """Send email verification code."""
    subject, html_body = get_verification_email_body(username, verification_code)
    return send_email(user_email, subject, html_body)


def send_password_reset_email(
    user_email: str,
    username: str,
    reset_token: str,
    frontend_url: Optional[str] = None,
) -> bool:
    """Send password reset email."""
    base_url = (
        frontend_url
        or os.getenv("FRONTEND_URL")
        or DEFAULT_FRONTEND_URL
    ).rstrip("/")
    reset_url = f"{base_url}/auth/reset-password?token={reset_token}"
    subject, html_body = get_password_reset_email_body(username, reset_token, reset_url)
    return send_email(user_email, subject, html_body)


def send_announcement_email(
    user_email: str,
    title: str,
    content: str,
) -> bool:
    """Send announcement email."""
    subject, html_body = get_announcement_email_body(title, content)
    return send_email(user_email, subject, html_body)


def send_session_reminder_email(
    user_email: str,
    username: str,
    session_title: str,
    start_time: str,
) -> bool:
    """Send session reminder email."""
    subject, html_body = get_session_reminder_email_body(username, session_title, start_time)
    return send_email(user_email, subject, html_body)


def send_badge_earned_email(
    user_email: str,
    username: str,
    badge_name: str,
) -> bool:
    """Send badge earned email."""
    subject, html_body = get_badge_earned_email_body(username, badge_name)
    return send_email(user_email, subject, html_body)
