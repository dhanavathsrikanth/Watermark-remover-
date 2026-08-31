"""
Dodo Payments webhook verification (Standard Webhooks spec).

Headers used:
  - webhook-id
  - webhook-signature
  - webhook-timestamp

Signed content: "{webhook-id}.{webhook-timestamp}.{raw_body}"
HMAC-SHA256 with the webhook secret from the Dodo dashboard.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import time
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("sanstrace.dodo")

from app.core.entitlements import set_plan
from app.core.api_auth import set_org_plan

# Reject timestamps older/newer than this (seconds) to limit replay attacks
DEFAULT_TOLERANCE_SECONDS = 300  # 5 minutes


class WebhookVerificationError(Exception):
    """Raised when signature or timestamp checks fail."""


def _get_webhook_secret() -> str:
    secret = os.getenv("DODO_PAYMENTS_WEBHOOK_KEY") or os.getenv("DODO_WEBHOOK_KEY") or ""
    if not secret:
        raise WebhookVerificationError(
            "DODO_PAYMENTS_WEBHOOK_KEY is not configured"
        )
    # Standard Webhooks secrets are often base64-encoded with a whsec_ prefix
    if secret.startswith("whsec_"):
        secret = secret[len("whsec_") :]
    return secret


def _parse_signature_header(header: str) -> list[Tuple[str, str]]:
    """
    webhook-signature format: v1,<base64> or multiple space-separated versions.
    Returns list of (version, signature_b64).
    """
    parts = []
    for item in header.strip().split(" "):
        item = item.strip()
        if not item:
            continue
        if "," in item:
            ver, sig = item.split(",", 1)
            parts.append((ver.strip(), sig.strip()))
        else:
            # fallback single value
            parts.append(("v1", item))
    return parts


def verify_dodo_signature(
    raw_body: bytes | str,
    *,
    webhook_id: str,
    webhook_timestamp: str,
    webhook_signature: str,
    secret: Optional[str] = None,
    tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS,
) -> Dict[str, Any]:
    """
    Verify Dodo (Standard Webhooks) signature and return parsed JSON payload.

    Raises WebhookVerificationError on failure.
    """
    if isinstance(raw_body, str):
        body_str = raw_body
        body_bytes = raw_body.encode("utf-8")
    else:
        body_bytes = raw_body
        body_str = raw_body.decode("utf-8")

    if not webhook_id or not webhook_timestamp or not webhook_signature:
        raise WebhookVerificationError("Missing webhook-id, webhook-timestamp, or webhook-signature")

    # Timestamp tolerance (replay protection)
    try:
        ts = int(webhook_timestamp)
    except ValueError as e:
        raise WebhookVerificationError("Invalid webhook-timestamp") from e

    now = int(time.time())
    if abs(now - ts) > tolerance_seconds:
        raise WebhookVerificationError(
            f"Timestamp outside tolerance ({abs(now - ts)}s > {tolerance_seconds}s)"
        )

    secret_raw = secret if secret is not None else _get_webhook_secret()
    # Secret may be raw string or base64
    try:
        secret_bytes = base64.b64decode(secret_raw)
    except Exception:
        secret_bytes = secret_raw.encode("utf-8")

    signed_content = f"{webhook_id}.{webhook_timestamp}.{body_str}".encode("utf-8")
    expected_digest = hmac.new(secret_bytes, signed_content, hashlib.sha256).digest()
    expected_b64 = base64.b64encode(expected_digest).decode("utf-8")

    signatures = _parse_signature_header(webhook_signature)
    matched = False
    for _ver, sig_b64 in signatures:
        try:
            # timing-safe compare
            if hmac.compare_digest(sig_b64, expected_b64):
                matched = True
                break
            # some implementations send hex
            expected_hex = expected_digest.hex()
            if hmac.compare_digest(sig_b64.lower(), expected_hex):
                matched = True
                break
        except Exception:
            continue

    if not matched:
        raise WebhookVerificationError("Invalid webhook signature")

    try:
        return json.loads(body_str)
    except json.JSONDecodeError as e:
        raise WebhookVerificationError("Invalid JSON payload") from e


def handle_dodo_event(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process a verified Dodo webhook payload.
    Returns a small summary for logging / response.

    Common event types (subscriptions & payments):
      - payment.succeeded / payment.failed / payment.cancelled
      - subscription.active / subscription.updated / subscription.cancelled
      - subscription.renewed / subscription.on_hold
    """
    event_type = (
        payload.get("type")
        or payload.get("event_type")
        or payload.get("event")
        or "unknown"
    )
    data = payload.get("data") or payload

    summary: Dict[str, Any] = {
        "event_type": event_type,
        "handled": True,
        "actions": [],
    }

    # --- Subscription / plan upgrades ---
    if event_type in (
        "subscription.active",
        "subscription.renewed",
        "payment.succeeded",
    ):
        customer_email = (
            data.get("customer", {}).get("email")
            if isinstance(data.get("customer"), dict)
            else data.get("customer_email") or data.get("email")
        )
        customer_id = (
            data.get("customer", {}).get("customer_id")
            if isinstance(data.get("customer"), dict)
            else data.get("customer_id")
        )
        subscription_id = data.get("subscription_id") or data.get("id")

        # TODO: persist to Supabase / DB:
        #   set user.plan = "pro" where email == customer_email
        logger.info(
            "Activate Pro: email=%s customer_id=%s subscription_id=%s event=%s",
            customer_email,
            customer_id,
            subscription_id,
            event_type,
        )
        set_plan(
            plan="pro",
            email=customer_email,
            customer_id=customer_id,
            subscription_id=subscription_id,
        )
        summary["actions"].append("activate_pro")

        # Team / Business product: metadata.org_id or product name
        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        product = (
            (data.get("product_id") or "")
            or (meta.get("product") or "")
            or str(data.get("product_cart") or "")
        ).lower()
        org_id = meta.get("org_id") or meta.get("organization_id")
        team_plan = meta.get("plan")  # team | business
        if not team_plan:
            if "business" in product:
                team_plan = "business"
            elif "team" in product or org_id:
                team_plan = "team"
        if team_plan in ("team", "business") or org_id:
            set_org_plan(
                plan=team_plan or "team",
                org_id=org_id,
                dodo_customer_id=str(customer_id) if customer_id else None,
                subscription_id=str(subscription_id) if subscription_id else None,
                email=customer_email,
            )
            summary["actions"].append(f"activate_org_{team_plan or 'team'}")
        summary["customer_email"] = customer_email
        summary["customer_id"] = customer_id
        summary["subscription_id"] = subscription_id

    elif event_type in (
        "subscription.cancelled",
        "subscription.on_hold",
        "payment.failed",
        "payment.cancelled",
    ):
        customer_email = (
            data.get("customer", {}).get("email")
            if isinstance(data.get("customer"), dict)
            else data.get("customer_email") or data.get("email")
        )
        logger.info(
            "Deactivate or hold Pro: email=%s event=%s",
            customer_email,
            event_type,
        )
        if event_type in ("subscription.cancelled",):
            set_plan(plan="free", email=customer_email, customer_id=data.get("customer_id"))
            summary["actions"].append("deactivate_pro")
        else:
            summary["actions"].append("hold_pro")
        summary["customer_email"] = customer_email

    else:
        logger.info("Unhandled Dodo event type: %s", event_type)
        summary["handled"] = False
        summary["actions"].append("ignored")

    return summary
