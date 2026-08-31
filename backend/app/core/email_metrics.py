"""
Email deliverability metrics for SansTrace.

Tracks sends + provider events (Resend webhooks) and computes rates.
Industry guardrails (2025–2026):
  - Bounce rate: keep < 2% (aim < 1%)
  - Spam complaint rate: keep < 0.1% (Gmail bulk); never reach 0.3%
  - Delivery rate: delivered / sent
  - Open/click: diagnostic only (MPP inflates opens)
"""

from __future__ import annotations

import json
import os
import threading
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.supabase_client import get_supabase

_LOCK = threading.Lock()
_STORE = Path(os.getenv("SANSTRACE_EMAIL_METRICS_STORE", "/tmp/sanstrace_email_metrics.json"))

# Event names normalized
SENT = "sent"
DELIVERED = "delivered"
BOUNCED = "bounced"
COMPLAINED = "complained"
OPENED = "opened"
CLICKED = "clicked"
DELAYED = "delivery_delayed"
FAILED = "failed"
SUPPRESSED = "suppressed"

RESEND_TYPE_MAP = {
    "email.sent": SENT,
    "email.delivered": DELIVERED,
    "email.bounced": BOUNCED,
    "email.complained": COMPLAINED,
    "email.opened": OPENED,
    "email.clicked": CLICKED,
    "email.delivery_delayed": DELAYED,
    "email.failed": FAILED,
    "email.suppressed": SUPPRESSED,
}


def _load() -> Dict[str, Any]:
    if not _STORE.exists():
        return {"events": []}
    try:
        return json.loads(_STORE.read_text())
    except Exception:
        return {"events": []}


def _save(data: Dict[str, Any]) -> None:
    _STORE.parent.mkdir(parents=True, exist_ok=True)
    # keep last 5000 events
    data["events"] = (data.get("events") or [])[-5000:]
    _STORE.write_text(json.dumps(data))


def record_event(
    *,
    event_type: str,
    to_email: Optional[str] = None,
    provider: str = "unknown",
    email_id: Optional[str] = None,
    template: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> None:
    row = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "type": event_type,
        "to": (to_email or "").lower() or None,
        "provider": provider,
        "email_id": email_id,
        "template": template,
        "meta": meta or {},
    }
    sb = get_supabase()
    if sb:
        try:
            sb.table("email_events").insert({
                "event_type": event_type,
                "to_email": row["to"],
                "provider": provider,
                "email_id": email_id,
                "template": template,
                "metadata": meta or {},
            }).execute()
        except Exception:
            pass
    with _LOCK:
        data = _load()
        data.setdefault("events", []).append(row)
        _save(data)


def record_send_attempt(
    *,
    to_email: str,
    provider: str,
    ok: bool,
    template: str = "org_invite",
    provider_id: Optional[str] = None,
    error: Optional[str] = None,
) -> None:
    record_event(
        event_type=SENT if ok else FAILED,
        to_email=to_email,
        provider=provider,
        email_id=provider_id,
        template=template,
        meta={"error": error} if error else {},
    )


def ingest_resend_webhook(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Map Resend webhook payload to internal event."""
    rtype = payload.get("type") or ""
    event_type = RESEND_TYPE_MAP.get(rtype, rtype.replace("email.", "") if rtype else "unknown")
    data = payload.get("data") or {}
    to_list = data.get("to") or []
    to_email = to_list[0] if isinstance(to_list, list) and to_list else None
    record_event(
        event_type=event_type,
        to_email=to_email,
        provider="resend",
        email_id=data.get("email_id"),
        template=(data.get("tags") or {}).get("category") if isinstance(data.get("tags"), dict) else None,
        meta={
            "bounce": data.get("bounce"),
            "subject": data.get("subject"),
        },
    )
    return {"recorded": event_type, "to": to_email}


def compute_metrics(days: int = 30) -> Dict[str, Any]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    events: List[Dict[str, Any]] = []

    sb = get_supabase()
    if sb:
        try:
            res = (
                sb.table("email_events")
                .select("*")
                .gte("created_at", cutoff.isoformat())
                .execute()
            )
            for r in res.data or []:
                events.append({
                    "type": r.get("event_type"),
                    "to": r.get("to_email"),
                    "ts": r.get("created_at"),
                })
        except Exception:
            pass

    if not events:
        with _LOCK:
            for e in _load().get("events", []):
                try:
                    ts = datetime.fromisoformat(e["ts"].replace("Z", "+00:00"))
                except Exception:
                    continue
                if ts >= cutoff:
                    events.append(e)

    counts = Counter(e.get("type") for e in events)
    sent = counts.get(SENT, 0) + counts.get(FAILED, 0)
    # prefer counting successful API accepts as sent
    sent = max(counts.get(SENT, 0), sent - counts.get(FAILED, 0)) if counts.get(SENT) else counts.get(SENT, 0)
    if counts.get(SENT, 0) == 0 and counts.get(FAILED, 0):
        sent = counts.get(FAILED, 0)
    sent = counts.get(SENT, 0) or 0
    failed = counts.get(FAILED, 0)
    delivered = counts.get(DELIVERED, 0)
    bounced = counts.get(BOUNCED, 0)
    complained = counts.get(COMPLAINED, 0)
    opened = counts.get(OPENED, 0)
    clicked = counts.get(CLICKED, 0)
    delayed = counts.get(DELAYED, 0)
    suppressed = counts.get(SUPPRESSED, 0)

    processed = max(sent, delivered + bounced + failed + suppressed, 1)

    def rate(n: int, d: int) -> Optional[float]:
        if d <= 0:
            return None
        return round(n / d, 6)

    delivery_rate = rate(delivered, sent) if sent else None
    bounce_rate = rate(bounced, max(sent, delivered + bounced, 1))
    complaint_rate = rate(complained, max(delivered, 1))
    open_rate = rate(opened, max(delivered, 1))
    click_rate = rate(clicked, max(delivered, 1))

    health = _health_score(bounce_rate, complaint_rate, delivery_rate)

    return {
        "window_days": days,
        "counts": {
            "sent": sent,
            "failed": failed,
            "delivered": delivered,
            "bounced": bounced,
            "complained": complained,
            "opened": opened,
            "clicked": clicked,
            "delayed": delayed,
            "suppressed": suppressed,
            "total_events": len(events),
        },
        "rates": {
            "delivery_rate": delivery_rate,
            "bounce_rate": bounce_rate,
            "complaint_rate": complaint_rate,
            "open_rate": open_rate,
            "click_rate": click_rate,
        },
        "health": health,
        "guardrails": GUARDRAILS,
        "notes": [
            "Open rates are inflated by Apple Mail Privacy Protection; treat as diagnostic.",
            "Inbox placement requires seed tests or Postmaster Tools — not available from send API alone.",
            "Wire Resend webhooks to /webhooks/resend for delivered/bounce/complaint events.",
        ],
    }


def _health_score(
    bounce_rate: Optional[float],
    complaint_rate: Optional[float],
    delivery_rate: Optional[float],
) -> Dict[str, Any]:
    issues = []
    score = 100
    if bounce_rate is not None:
        if bounce_rate >= 0.05:
            score -= 40
            issues.append("Bounce rate ≥ 5% — critical list hygiene")
        elif bounce_rate >= 0.02:
            score -= 20
            issues.append("Bounce rate ≥ 2% — clean list")
        elif bounce_rate >= 0.01:
            score -= 5
    if complaint_rate is not None:
        if complaint_rate >= 0.003:
            score -= 50
            issues.append("Complaint rate ≥ 0.3% — Gmail bulk rejection risk")
        elif complaint_rate >= 0.001:
            score -= 25
            issues.append("Complaint rate ≥ 0.1% — above best-practice ceiling")
    if delivery_rate is not None and delivery_rate < 0.95:
        score -= 15
        issues.append("Delivery rate under 95%")
    score = max(0, min(100, score))
    label = "excellent" if score >= 85 else "good" if score >= 70 else "caution" if score >= 50 else "poor"
    return {"score": score, "label": label, "issues": issues}


GUARDRAILS = {
    "bounce_rate": {"healthy": "< 1%", "warning": "1–2%", "critical": "≥ 2%"},
    "complaint_rate": {
        "best_practice": "< 0.1%",
        "gmail_bulk_never": "≥ 0.3%",
        "note": "Gmail: keep spam rate below 0.1%",
    },
    "delivery_rate": {"target": "≥ 95% of accepted sends"},
    "inbox_placement": {
        "target": "≥ 85–90% when measurable",
        "note": "Requires seed tests / Postmaster; not in API metrics alone",
    },
    "authentication": ["SPF", "DKIM", "DMARC", "List-Unsubscribe for bulk"],
}
