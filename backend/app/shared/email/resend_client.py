import html
from typing import Protocol

import httpx


class EmailDeliveryError(RuntimeError):
    """Raised when an outbound transactional email fails to send."""


class EmailServiceProtocol(Protocol):
    def send_login_otp(
        self,
        *,
        to_email: str,
        full_name: str,
        otp_code: str,
        expires_in_minutes: int,
    ) -> str | None: ...

    def send_password_reset(
        self,
        *,
        to_email: str,
        full_name: str,
        reset_token: str,
        expires_in_minutes: int,
    ) -> str | None: ...


class ResendEmailService:
    """Transactional email sender backed by the Resend REST API."""

    def __init__(self, *, api_key: str, from_email: str) -> None:
        self._api_key = api_key.strip()
        self._from_email = from_email.strip()

    def _send_email(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        purpose: str,
    ) -> str | None:
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": self._from_email,
                    "to": [to_email],
                    "subject": subject,
                    "html": html_body,
                    "text": text_body,
                },
                timeout=15.0,
            )
        except httpx.HTTPError as exc:
            raise EmailDeliveryError(f"Resend network failure: {exc}") from exc

        if resp.status_code >= 400:
            raise EmailDeliveryError(
                f"Resend API rejected {purpose} email ({resp.status_code}): {resp.text[:240]}"
            )
        try:
            payload = resp.json()
            return str(payload.get("id")) if payload.get("id") else None
        except ValueError:
            return None

    def send_login_otp(
        self,
        *,
        to_email: str,
        full_name: str,
        otp_code: str,
        expires_in_minutes: int,
    ) -> str | None:
        safe_name = html.escape(full_name or "Bidder")
        safe_code = html.escape(otp_code)
        html_body = (
            "<div style='font-family:Arial,sans-serif;max-width:480px;margin:0 auto;"
            "padding:24px;border:1px solid #e2e8f0;border-radius:12px;'>"
            "<h2 style='color:#0a6e62;margin:0 0 12px;'>Tender Intelligence Login OTP</h2>"
            f"<p>Hi {safe_name},</p>"
            "<p>Use the one-time verification code below to finish signing in:</p>"
            f"<div style='font-size:28px;font-weight:700;letter-spacing:6px;"
            f"background:#f1f5f9;padding:14px 18px;border-radius:8px;text-align:center;"
            f"color:#0f172a;margin:16px 0;'>{safe_code}</div>"
            f"<p style='color:#475569;font-size:13px;'>This code expires in "
            f"{expires_in_minutes} minutes and allows up to 3 attempts.</p>"
            "</div>"
        )
        text_body = (
            f"Hi {full_name or 'Bidder'},\n\n"
            f"Your Tender Intelligence login OTP is: {otp_code}\n"
            f"It expires in {expires_in_minutes} minutes.\n"
        )
        return self._send_email(
            to_email=to_email,
            subject=f"{otp_code} is your Tender Intelligence login code",
            html_body=html_body,
            text_body=text_body,
            purpose="OTP",
        )

    def send_password_reset(
        self,
        *,
        to_email: str,
        full_name: str,
        reset_token: str,
        expires_in_minutes: int,
    ) -> str | None:
        safe_name = html.escape(full_name or "Bidder")
        safe_token = html.escape(reset_token)
        html_body = (
            "<div style='font-family:Arial,sans-serif;max-width:480px;margin:0 auto;"
            "padding:24px;border:1px solid #e2e8f0;border-radius:12px;'>"
            "<h2 style='color:#0a6e62;margin:0 0 12px;'>Reset Your Password</h2>"
            f"<p>Hi {safe_name},</p>"
            "<p>Use this single-use reset token on the sign-in screen to set a new password:</p>"
            f"<div style='font-size:13px;font-family:monospace;word-break:break-all;"
            f"background:#f1f5f9;padding:12px 14px;border-radius:8px;"
            f"color:#0f172a;margin:16px 0;'>{safe_token}</div>"
            f"<p style='color:#475569;font-size:13px;'>This token expires in "
            f"{expires_in_minutes} minutes and can only be used once. "
            "If you didn't request this, you can safely ignore this email.</p>"
            "</div>"
        )
        text_body = (
            f"Hi {full_name or 'Bidder'},\n\n"
            "Use this single-use token to reset your Tender Intelligence password:\n\n"
            f"{reset_token}\n\n"
            f"This token expires in {expires_in_minutes} minutes.\n"
        )
        return self._send_email(
            to_email=to_email,
            subject="Reset your Tender Intelligence password",
            html_body=html_body,
            text_body=text_body,
            purpose="password reset",
        )


class NoOpEmailService:
    """Fallback test/local sender when no Resend key is configured."""

    def __init__(self) -> None:
        self.sent_otps: list[tuple[str, str]] = []
        self.sent_resets: list[tuple[str, str]] = []

    def send_login_otp(
        self,
        *,
        to_email: str,
        full_name: str,
        otp_code: str,
        expires_in_minutes: int,
    ) -> str | None:
        _ = (full_name, expires_in_minutes)
        self.sent_otps.append((to_email, otp_code))
        return f"noop-{len(self.sent_otps)}"

    def send_password_reset(
        self,
        *,
        to_email: str,
        full_name: str,
        reset_token: str,
        expires_in_minutes: int,
    ) -> str | None:
        _ = (full_name, expires_in_minutes)
        self.sent_resets.append((to_email, reset_token))
        return f"noop-reset-{len(self.sent_resets)}"
