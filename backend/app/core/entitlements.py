"""
Plan entitlements + storage (Supabase primary, JSON file fallback).
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone, date
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

from app.core.supabase_client import get_supabase, is_supabase_enabled
from app.core.email_validation import validate_email_for_account

_LOCK = threading.Lock()
_STORE_PATH = Path(os.getenv("SANSTRACE_PLAN_STORE", "/tmp/sanstrace_plans.json"))


@dataclass(frozen=True)
class PlanLimits:
    name: str
    max_words_per_request: int
    max_rewrites_per_day: int  # -1 unlimited
    allow_upload: bool
    allow_multipass: bool
    allow_aggressive: bool
    allow_history: bool


PLANS: Dict[str, PlanLimits] = {
    "free": PlanLimits(
        name="free",
        max_words_per_request=5_000,
        max_rewrites_per_day=3,
        allow_upload=False,
        allow_multipass=False,
        allow_aggressive=False,
        allow_history=True,
    ),
    "pro": PlanLimits(
        name="pro",
        max_words_per_request=50_000,
        max_rewrites_per_day=-1,
        allow_upload=True,
        allow_multipass=True,
        allow_aggressive=True,
        allow_history=True,
    ),
}


# ---------- JSON fallback ----------

def _load() -> Dict[str, Any]:
    if not _STORE_PATH.exists():
        return {"by_email": {}, "by_customer_id": {}, "usage": {}}
    try:
        with open(_STORE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"by_email": {}, "by_customer_id": {}, "usage": {}}


def _save(data: Dict[str, Any]) -> None:
    _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


# ---------- Plan writes ----------

def set_plan(
    *,
    plan: str,
    email: Optional[str] = None,
    customer_id: Optional[str] = None,
    subscription_id: Optional[str] = None,
) -> None:
    if plan not in PLANS:
        plan = "free"
    email_key = None
    if email and str(email).strip():
        try:
            email_key = validate_email_for_account(email)
        except ValueError:
            # Do not upgrade plans for disposable emails
            return
    now = datetime.now(timezone.utc).isoformat()

    sb = get_supabase()
    if sb and email_key:
        try:
            # upsert by email
            row = {
                "email": email_key,
                "plan": plan,
                "plan_updated_at": now,
                "dodo_customer_id": customer_id,
                "dodo_subscription_id": subscription_id,
                "updated_at": now,
            }
            existing = sb.table("profiles").select("id").eq("email", email_key).limit(1).execute()
            if existing.data:
                sb.table("profiles").update(row).eq("email", email_key).execute()
            else:
                # profile without auth user – store email-only row if schema allows
                # Prefer linking when user signs up with same email
                sb.table("profiles").upsert(row, on_conflict="email").execute()
        except Exception:
            pass  # fall through to file store

    with _LOCK:
        data = _load()
        record = {
            "plan": plan,
            "updated_at": now,
            "subscription_id": subscription_id,
            "customer_id": customer_id,
            "email": email_key,
        }
        if email_key:
            data.setdefault("by_email", {})[email_key] = record
        if customer_id:
            data.setdefault("by_customer_id", {})[str(customer_id)] = record
        _save(data)


def get_plan_for_email(email: Optional[str]) -> str:
    if not email:
        return "free"
    key = email.strip().lower()

    sb = get_supabase()
    if sb:
        try:
            res = sb.table("profiles").select("plan").eq("email", key).limit(1).execute()
            if res.data:
                return res.data[0].get("plan") or "free"
        except Exception:
            pass

    with _LOCK:
        data = _load()
        rec = data.get("by_email", {}).get(key)
        return (rec or {}).get("plan", "free")


def get_plan_for_customer_id(customer_id: Optional[str]) -> str:
    if not customer_id:
        return "free"
    sb = get_supabase()
    if sb:
        try:
            res = (
                sb.table("profiles")
                .select("plan")
                .eq("dodo_customer_id", str(customer_id))
                .limit(1)
                .execute()
            )
            if res.data:
                return res.data[0].get("plan") or "free"
        except Exception:
            pass
    with _LOCK:
        data = _load()
        rec = data.get("by_customer_id", {}).get(str(customer_id))
        return (rec or {}).get("plan", "free")


def resolve_plan(
    *,
    email: Optional[str] = None,
    customer_id: Optional[str] = None,
    explicit_plan: Optional[str] = None,
) -> PlanLimits:
    if explicit_plan == "pro":
        if email and get_plan_for_email(email) == "pro":
            return PLANS["pro"]
        if customer_id and get_plan_for_customer_id(customer_id) == "pro":
            return PLANS["pro"]
        if os.getenv("SANSTRACE_DEMO_PLANS") == "1":
            return PLANS["pro"]
    elif explicit_plan == "free":
        return PLANS["free"]

    if customer_id:
        return PLANS.get(get_plan_for_customer_id(customer_id), PLANS["free"])
    if email:
        return PLANS.get(get_plan_for_email(email), PLANS["free"])
    return PLANS["free"]


# ---------- Usage ----------

def check_daily_usage(email: Optional[str], plan: PlanLimits) -> Tuple[bool, int]:
    if plan.max_rewrites_per_day < 0:
        return True, -1
    key = (email or "anonymous").strip().lower()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    sb = get_supabase()
    if sb:
        try:
            res = (
                sb.table("usage_daily")
                .select("rewrite_count")
                .eq("email", key)
                .eq("day", day)
                .limit(1)
                .execute()
            )
            count = int(res.data[0]["rewrite_count"]) if res.data else 0
            if count >= plan.max_rewrites_per_day:
                return False, 0
            return True, plan.max_rewrites_per_day - count
        except Exception:
            pass

    with _LOCK:
        data = _load()
        usage = data.setdefault("usage", {})
        user_u = usage.setdefault(key, {})
        count = int(user_u.get(day, 0))
        if count >= plan.max_rewrites_per_day:
            return False, 0
        return True, plan.max_rewrites_per_day - count


def increment_usage(
    email: Optional[str],
    *,
    event_type: str = "rewrite",
    word_count: int = 0,
    plan_name: str = "free",
) -> None:
    key = (email or "anonymous").strip().lower()
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    col = {
        "rewrite": "rewrite_count",
        "clean": "clean_count",
        "inspect": "inspect_count",
        "upload": "upload_count",
    }.get(event_type, "rewrite_count")

    sb = get_supabase()
    if sb:
        try:
            existing = (
                sb.table("usage_daily")
                .select("id, " + col)
                .eq("email", key)
                .eq("day", day)
                .limit(1)
                .execute()
            )
            if existing.data:
                new_val = int(existing.data[0].get(col) or 0) + 1
                sb.table("usage_daily").update({col: new_val}).eq("id", existing.data[0]["id"]).execute()
            else:
                sb.table("usage_daily").insert(
                    {"email": key, "day": day, col: 1}
                ).execute()
            sb.table("usage_events").insert(
                {
                    "email": key,
                    "event_type": event_type,
                    "plan": plan_name,
                    "word_count": word_count,
                }
            ).execute()
        except Exception:
            pass

    with _LOCK:
        data = _load()
        usage = data.setdefault("usage", {})
        user_u = usage.setdefault(key, {})
        user_u[day] = int(user_u.get(day, 0)) + 1
        _save(data)


def enforce_request(
    *,
    text: str,
    email: Optional[str],
    customer_id: Optional[str],
    explicit_plan: Optional[str],
    want_upload: bool = False,
    want_multipass: bool = False,
    want_aggressive: bool = False,
    count_as_rewrite: bool = True,
) -> PlanLimits:
    plan = resolve_plan(email=email, customer_id=customer_id, explicit_plan=explicit_plan)
    words = len(text.split()) if text else 0

    if words > plan.max_words_per_request:
        raise ValueError(
            f"This document has {words} words. "
            f"Your {plan.name} plan allows up to {plan.max_words_per_request} words per request. "
            + ("Upgrade to Pro for higher limits." if plan.name == "free" else "")
        )
    if want_upload and not plan.allow_upload:
        raise ValueError("File uploads require a Pro plan. Upgrade at /pricing.")
    if want_multipass and not plan.allow_multipass:
        raise ValueError("Multipass rewriting is a Pro feature. Upgrade at /pricing.")
    if want_aggressive and not plan.allow_aggressive:
        raise ValueError("Aggressive mode is a Pro feature. Upgrade at /pricing.")
    if count_as_rewrite:
        allowed, _ = check_daily_usage(email, plan)
        if not allowed:
            raise ValueError(
                f"Daily free limit reached ({plan.max_rewrites_per_day} rewrites). "
                "Upgrade to Pro for unlimited rewrites."
            )
    return plan


def analytics_summary(days: int = 14) -> Dict[str, Any]:
    """Aggregate usage for dashboard."""
    sb = get_supabase()
    if sb:
        try:
            res = (
                sb.table("usage_daily")
                .select("day, rewrite_count, clean_count, inspect_count, upload_count, email")
                .order("day", desc=True)
                .limit(days * 50)
                .execute()
            )
            rows = res.data or []
            by_day: Dict[str, Dict[str, int]] = {}
            emails = set()
            for r in rows:
                d = str(r.get("day"))
                bucket = by_day.setdefault(d, {"rewrites": 0, "cleans": 0, "inspects": 0, "uploads": 0})
                bucket["rewrites"] += int(r.get("rewrite_count") or 0)
                bucket["cleans"] += int(r.get("clean_count") or 0)
                bucket["inspects"] += int(r.get("inspect_count") or 0)
                bucket["uploads"] += int(r.get("upload_count") or 0)
                if r.get("email"):
                    emails.add(r["email"])
            pro = sb.table("profiles").select("id", count="exact").eq("plan", "pro").execute()
            free = sb.table("profiles").select("id", count="exact").eq("plan", "free").execute()
            return {
                "source": "supabase",
                "by_day": [{"day": k, **v} for k, v in sorted(by_day.items(), reverse=True)[:days]],
                "unique_emails_in_window": len(emails),
                "pro_users": getattr(pro, "count", None) or len(pro.data or []),
                "free_users": getattr(free, "count", None) or len(free.data or []),
            }
        except Exception as e:
            return {"source": "supabase_error", "error": str(e), "by_day": []}

    # file fallback
    with _LOCK:
        data = _load()
        usage = data.get("usage", {})
        by_day: Dict[str, int] = {}
        for email, days_map in usage.items():
            for d, c in days_map.items():
                by_day[d] = by_day.get(d, 0) + int(c)
        return {
            "source": "file",
            "by_day": [{"day": k, "rewrites": v, "cleans": 0, "inspects": 0, "uploads": 0}
                       for k, v in sorted(by_day.items(), reverse=True)[:days]],
            "unique_emails_in_window": len(usage),
            "pro_users": sum(1 for r in data.get("by_email", {}).values() if r.get("plan") == "pro"),
            "free_users": sum(1 for r in data.get("by_email", {}).values() if r.get("plan") != "pro"),
        }
