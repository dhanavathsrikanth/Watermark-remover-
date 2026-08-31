"""
Invite and notification emails.
Providers:
  - RESEND_API_KEY → Resend HTTP API
  - SMTP_* → basic SMTP
  - else → log-only (dev)
"""

from __future__ import annotations

import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

import httpx

logger = logging.getLogger("sanstrace.email")

from app.core.email_templates import org_invite_template, billing_receipt_template
from app.core.email_metrics import record_send_attempt


def _from_address() -> str:
    return os.getenv("EMAIL_FROM") or os.getenv("RESEND_FROM") or "SansTrace <noreply@sanstrace.app>"


def _app_base_url() -> str:
    return (os.getenv("APP_BASE_URL") or os.getenv("NEXT_PUBLIC_APP_URL") or "http://localhost:3000").rstrip("/")


async def send_email(*, to: str, subject: str, html: str, text: Optional[str] = None) -> dict:
    to = to.strip().lower()
    resend_key = os.getenv("RESEND_API_KEY")
    if resend_key:
        return await _send_resend(resend_key, to, subject, html, text)
    if os.getenv("SMTP_HOST"):
        return _send_smtp(to, subject, html, text)
    logger.info("EMAIL_DEV to=%s subject=%s", to, subject)
    record_send_attempt(to_email=to, provider="log", ok=True)
    return {"ok": True, "provider": "log", "to": to}


async def _send_resend(api_key: str, to: str, subject: str, html: str, text: Optional[str]) -> dict:
    payload = {
        "from": _from_address(),
        "to": [to],
        "subject": subject,
        "html": html,
    }
    if text:
        payload["text"] = text
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
        )
        if resp.status_code >= 400:
            logger.error("Resend error %s %s", resp.status_code, resp.text)
            record_send_attempt(to_email=to, provider="resend", ok=False, error=resp.text)
            return {"ok": False, "provider": "resend", "error": resp.text}
        result = resp.json()
        record_send_attempt(
            to_email=to,
            provider="resend",
            ok=True,
            provider_id=(result.get("id") if isinstance(result, dict) else None),
        )
        return {"ok": True, "provider": "resend", "result": result}


def _send_smtp(to: str, subject: str, html: str, text: Optional[str]) -> dict:
    host = os.getenv("SMTP_HOST", "")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "")
    password = os.getenv("SMTP_PASSWORD", "")
    use_tls = os.getenv("SMTP_TLS", "1") != "0"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = _from_address()
    msg["To"] = to
    msg.attach(MIMEText(text or "Open the HTML version of this email.", "plain"))
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(host, port, timeout=30) as smtp:
        if use_tls:
            smtp.starttls()
        if user:
            smtp.login(user, password)
        smtp.sendmail(msg["From"], [to], msg.as_string())
    record_send_attempt(to_email=to, provider="smtp", ok=True)
    return {"ok": True, "provider": "smtp", "to": to}


async def send_org_invite_email(
    *,
    to_email: str,
    org_name: str,
    inviter_email: Optional[str],
    role: str,
    accept_token: str,
) -> dict:
    base = _app_base_url()
    link = f"{base}/org/accept?token={accept_token}"
    inviter = inviter_email or "A teammate"
    subject, html, text_body = org_invite_template(
        org_name=org_name,
        inviter=inviter,
        role=role,
        accept_url=link,
    )
    return await send_email(to=to_email, subject=subject, html=html, text=text_body)


async def send_billing_receipt_email(
    *,
    to_email: str,
    org_name: str,
    plan: str,
    portal_url: Optional[str] = None,
) -> dict:
    subject, html, text_body = billing_receipt_template(
        org_name=org_name, plan=plan, portal_url=portal_url
    )
    return await send_email(to=to_email, subject=subject, html=html, text=text_body)
