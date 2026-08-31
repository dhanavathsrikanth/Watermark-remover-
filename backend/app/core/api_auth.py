"""
API key authentication and organization context for power users / teams.
Keys format: st_live_<random> or st_test_<random>
Stored as SHA-256 hash; only prefix shown in UI.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple

from app.core.supabase_client import get_supabase
from app.core.email_validation import assert_not_disposable, validate_email_for_account

_LOCK = threading.Lock()
_STORE = Path(os.getenv("SANSTRACE_API_STORE", "/tmp/sanstrace_api_keys.json"))


@dataclass
class AuthContext:
    auth_type: str  # "api_key" | "header_email" | "anonymous"
    email: Optional[str] = None
    user_id: Optional[str] = None
    org_id: Optional[str] = None
    org_name: Optional[str] = None
    plan: str = "free"  # free | pro | team | business
    api_key_id: Optional[str] = None
    scopes: List[str] = field(default_factory=lambda: ["rewrite", "clean", "inspect"])
    max_words: int = 5_000
    max_api_calls_per_day: int = 3
    allow_upload: bool = False
    allow_multipass: bool = False
    allow_aggressive: bool = False


PLAN_DEFAULTS = {
    "free": dict(max_words=5_000, max_api_calls_per_day=3, allow_upload=False, allow_multipass=False, allow_aggressive=False),
    "pro": dict(max_words=50_000, max_api_calls_per_day=200, allow_upload=True, allow_multipass=True, allow_aggressive=True),
    "team": dict(max_words=100_000, max_api_calls_per_day=1_000, allow_upload=True, allow_multipass=True, allow_aggressive=True),
    "business": dict(max_words=200_000, max_api_calls_per_day=10_000, allow_upload=True, allow_multipass=True, allow_aggressive=True),
}


def _hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_store() -> Dict[str, Any]:
    if not _STORE.exists():
        return {"keys": {}, "orgs": {}, "usage": {}}
    try:
        return json.loads(_STORE.read_text())
    except Exception:
        return {"keys": {}, "orgs": {}, "usage": {}}


def _save_store(data: Dict[str, Any]) -> None:
    _STORE.parent.mkdir(parents=True, exist_ok=True)
    _STORE.write_text(json.dumps(data, indent=2))


def generate_api_key(
    *,
    name: str = "Default",
    email: Optional[str] = None,
    user_id: Optional[str] = None,
    org_id: Optional[str] = None,
    scopes: Optional[List[str]] = None,
    live: bool = True,
) -> Tuple[str, Dict[str, Any]]:
    """
    Returns (raw_key_once, metadata). Raw key is only shown once.
    """
    if email:
        email = assert_not_disposable(email)
    prefix = "st_live_" if live else "st_test_"
    raw = prefix + secrets.token_urlsafe(24)
    key_hash = _hash_key(raw)
    key_prefix = raw[:12]
    meta = {
        "id": secrets.token_hex(8),
        "name": name,
        "key_prefix": key_prefix,
        "key_hash": key_hash,
        "email": (email or "").lower() or None,
        "user_id": user_id,
        "org_id": org_id,
        "scopes": scopes or ["rewrite", "clean", "inspect", "upload"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "revoked_at": None,
    }

    sb = get_supabase()
    if sb:
        try:
            row = {
                "name": name,
                "key_prefix": key_prefix,
                "key_hash": key_hash,
                "user_id": user_id,
                "org_id": org_id,
                "scopes": meta["scopes"],
            }
            res = sb.table("api_keys").insert(row).execute()
            if res.data:
                meta["id"] = res.data[0].get("id", meta["id"])
        except Exception:
            pass

    with _LOCK:
        data = _load_store()
        data.setdefault("keys", {})[key_hash] = meta
        _save_store(data)

    return raw, meta


def revoke_api_key(key_hash_or_prefix: str) -> bool:
    with _LOCK:
        data = _load_store()
        keys = data.get("keys", {})
        for h, meta in list(keys.items()):
            if h == key_hash_or_prefix or meta.get("key_prefix") == key_hash_or_prefix or meta.get("id") == key_hash_or_prefix:
                meta["revoked_at"] = datetime.now(timezone.utc).isoformat()
                _save_store(data)
                sb = get_supabase()
                if sb:
                    try:
                        sb.table("api_keys").update({"revoked_at": meta["revoked_at"]}).eq("key_hash", h).execute()
                    except Exception:
                        pass
                return True
    return False


def list_keys_for_email(email: str) -> List[Dict[str, Any]]:
    email = email.lower()
    out = []
    with _LOCK:
        for meta in _load_store().get("keys", {}).values():
            if meta.get("email") == email and not meta.get("revoked_at"):
                out.append({k: v for k, v in meta.items() if k != "key_hash"})
    return out


def resolve_api_key(raw_key: str) -> Optional[Dict[str, Any]]:
    if not raw_key or not raw_key.startswith("st_"):
        return None
    h = _hash_key(raw_key.strip())
    sb = get_supabase()
    if sb:
        try:
            res = sb.table("api_keys").select("*").eq("key_hash", h).is_("revoked_at", "null").limit(1).execute()
            if res.data:
                return res.data[0]
        except Exception:
            pass
    with _LOCK:
        meta = _load_store().get("keys", {}).get(h)
        if meta and not meta.get("revoked_at"):
            return meta
    return None


def create_org(name: str, owner_email: str, plan: str = "team") -> Dict[str, Any]:
    owner_email = assert_not_disposable(owner_email)
    slug = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")[:40]
    org = {
        "id": secrets.token_hex(12),
        "name": name,
        "slug": slug or "org",
        "plan": plan if plan in PLAN_DEFAULTS else "team",
        "owner_email": owner_email.lower(),
        "members": [owner_email.lower()],
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    sb = get_supabase()
    if sb:
        try:
            res = sb.table("organizations").insert({
                "name": name,
                "slug": org["slug"] + "-" + org["id"][:4],
                "plan": org["plan"],
            }).execute()
            if res.data:
                org["id"] = res.data[0]["id"]
        except Exception:
            pass
    with _LOCK:
        data = _load_store()
        data.setdefault("orgs", {})[org["id"]] = org
        _save_store(data)
    return org


def get_org(org_id: str) -> Optional[Dict[str, Any]]:
    sb = get_supabase()
    if sb:
        try:
            res = sb.table("organizations").select("*").eq("id", org_id).limit(1).execute()
            if res.data:
                return res.data[0]
        except Exception:
            pass
    with _LOCK:
        return _load_store().get("orgs", {}).get(org_id)


def record_api_usage(
    *,
    api_key_id: Optional[str],
    org_id: Optional[str],
    email: Optional[str],
    endpoint: str,
    word_count: int = 0,
    status_code: int = 200,
) -> None:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sb = get_supabase()
    if sb:
        try:
            sb.table("api_usage").insert({
                "api_key_id": api_key_id,
                "org_id": org_id,
                "endpoint": endpoint,
                "word_count": word_count,
                "status_code": status_code,
            }).execute()
        except Exception:
            pass
    with _LOCK:
        data = _load_store()
        usage = data.setdefault("usage", {})
        key = f"{api_key_id or email or 'anon'}:{day}"
        usage[key] = int(usage.get(key, 0)) + 1
        _save_store(data)


def api_calls_today(api_key_id: Optional[str], email: Optional[str]) -> int:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _LOCK:
        data = _load_store()
        key = f"{api_key_id or email or 'anon'}:{day}"
        return int(data.get("usage", {}).get(key, 0))


def build_context_from_request(
    *,
    authorization: Optional[str],
    x_api_key: Optional[str],
    x_user_email: Optional[str],
    x_plan: Optional[str],
) -> AuthContext:
    raw = None
    if x_api_key:
        raw = x_api_key.strip()
    elif authorization and authorization.lower().startswith("bearer st_"):
        raw = authorization[7:].strip()

    if raw:
        meta = resolve_api_key(raw)
        if not meta:
            raise ValueError("Invalid or revoked API key")
        plan = "pro"
        org_id = meta.get("org_id")
        org_name = None
        if org_id:
            org = get_org(str(org_id))
            if org:
                plan = org.get("plan") or "team"
                org_name = org.get("name")
        defaults = PLAN_DEFAULTS.get(plan, PLAN_DEFAULTS["pro"])
        return AuthContext(
            auth_type="api_key",
            email=meta.get("email"),
            user_id=str(meta.get("user_id")) if meta.get("user_id") else None,
            org_id=str(org_id) if org_id else None,
            org_name=org_name,
            plan=plan,
            api_key_id=str(meta.get("id")) if meta.get("id") else None,
            scopes=list(meta.get("scopes") or ["rewrite", "clean", "inspect"]),
            **defaults,
        )

    # Header email (browser session demo / logged-in)
    email = (x_user_email or "").strip().lower() or None
    plan = "free"
    if email:
        from app.core.entitlements import get_plan_for_email
        plan = get_plan_for_email(email)
    if x_plan == "pro" and os.getenv("SANSTRACE_DEMO_PLANS") == "1":
        plan = "pro"
    defaults = PLAN_DEFAULTS.get(plan, PLAN_DEFAULTS["free"])
    return AuthContext(
        auth_type="header_email" if email else "anonymous",
        email=email,
        plan=plan,
        **defaults,
    )


def enforce_api_context(
    ctx: AuthContext,
    *,
    endpoint: str,
    text: str = "",
    want_upload: bool = False,
    want_multipass: bool = False,
    want_aggressive: bool = False,
) -> None:
    scope_map = {
        "rewrite": "rewrite",
        "clean": "clean",
        "inspect": "inspect",
        "upload-rewrite": "upload",
    }
    needed = scope_map.get(endpoint, "rewrite")
    if ctx.auth_type == "api_key" and needed not in ctx.scopes and needed != "upload":
        raise ValueError(f"API key missing scope: {needed}")
    if needed == "upload" and "upload" not in ctx.scopes and "rewrite" not in ctx.scopes:
        if ctx.auth_type == "api_key":
            raise ValueError("API key missing upload scope")

    words = len(text.split()) if text else 0
    if words > ctx.max_words:
        raise ValueError(
            f"Word limit exceeded ({words} > {ctx.max_words}) for plan '{ctx.plan}'."
        )
    if want_upload and not ctx.allow_upload:
        raise ValueError("Uploads require Pro or Team plan.")
    if want_multipass and not ctx.allow_multipass:
        raise ValueError("Multipass requires Pro or Team plan.")
    if want_aggressive and not ctx.allow_aggressive:
        raise ValueError("Aggressive mode requires Pro or Team plan.")

    used = api_calls_today(ctx.api_key_id, ctx.email)
    if used >= ctx.max_api_calls_per_day:
        raise ValueError(
            f"Daily API limit reached ({ctx.max_api_calls_per_day}) for plan '{ctx.plan}'."
        )



def create_invite(
    *,
    org_id: str,
    email: str,
    role: str = "member",
    invited_by_email: Optional[str] = None,
) -> Dict[str, Any]:
    email = assert_not_disposable(email)
    if invited_by_email:
        invited_by_email = assert_not_disposable(invited_by_email)
    if role not in ("admin", "member"):
        role = "member"
    token = secrets.token_urlsafe(24)
    invite = {
        "id": secrets.token_hex(8),
        "org_id": org_id,
        "email": email,
        "role": role,
        "token": token,
        "status": "pending",
        "invited_by_email": invited_by_email,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "expires_at": None,
    }
    sb = get_supabase()
    if sb:
        try:
            res = sb.table("org_invites").insert({
                "org_id": org_id,
                "email": email,
                "role": role,
                "token": token,
                "status": "pending",
            }).execute()
            if res.data:
                invite["id"] = res.data[0]["id"]
                invite["expires_at"] = res.data[0].get("expires_at")
        except Exception:
            pass
    with _LOCK:
        data = _load_store()
        data.setdefault("invites", {})[token] = invite
        _save_store(data)
    return invite


def list_invites(org_id: str) -> List[Dict[str, Any]]:
    out = []
    sb = get_supabase()
    if sb:
        try:
            res = sb.table("org_invites").select("*").eq("org_id", org_id).eq("status", "pending").execute()
            return res.data or []
        except Exception:
            pass
    with _LOCK:
        for inv in _load_store().get("invites", {}).values():
            if inv.get("org_id") == org_id and inv.get("status") == "pending":
                out.append(inv)
    return out


def accept_invite(token: str, acceptor_email: str) -> Dict[str, Any]:
    acceptor_email = assert_not_disposable(acceptor_email)
    invite = None
    sb = get_supabase()
    if sb:
        try:
            res = sb.table("org_invites").select("*").eq("token", token).eq("status", "pending").limit(1).execute()
            if res.data:
                invite = res.data[0]
        except Exception:
            pass
    if not invite:
        with _LOCK:
            invite = _load_store().get("invites", {}).get(token)
    if not invite or invite.get("status") != "pending":
        raise ValueError("Invalid or expired invite")
    if invite.get("email") and invite["email"].lower() != acceptor_email:
        raise ValueError("Invite email does not match signed-in user")

    org_id = str(invite["org_id"])
    role = invite.get("role") or "member"

    # Add member
    if sb:
        try:
            sb.table("org_members").upsert({
                "org_id": org_id,
                "email": acceptor_email,
                "role": role,
            }, on_conflict="org_id,user_id").execute()
        except Exception:
            try:
                sb.table("org_members").insert({
                    "org_id": org_id,
                    "email": acceptor_email,
                    "role": role,
                }).execute()
            except Exception:
                pass
        try:
            sb.table("org_invites").update({
                "status": "accepted",
                "accepted_at": datetime.now(timezone.utc).isoformat(),
            }).eq("token", token).execute()
        except Exception:
            pass

    with _LOCK:
        data = _load_store()
        inv = data.get("invites", {}).get(token)
        if inv:
            inv["status"] = "accepted"
        org = data.get("orgs", {}).get(org_id)
        if org:
            members = org.setdefault("members", [])
            if acceptor_email not in members:
                members.append(acceptor_email)
            roles = org.setdefault("roles", {})
            roles[acceptor_email] = role
        _save_store(data)

    return {"org_id": org_id, "role": role, "email": acceptor_email}


def set_org_plan(
    *,
    plan: str,
    org_id: Optional[str] = None,
    dodo_customer_id: Optional[str] = None,
    subscription_id: Optional[str] = None,
    email: Optional[str] = None,
) -> bool:
    """Upgrade organization plan from Dodo Team product webhook."""
    if plan not in PLAN_DEFAULTS:
        plan = "team"
    updated = False
    sb = get_supabase()
    if sb:
        try:
            q = sb.table("organizations").update({
                "plan": plan,
                "dodo_customer_id": dodo_customer_id,
                "dodo_subscription_id": subscription_id,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            })
            if org_id:
                q = q.eq("id", org_id)
            elif dodo_customer_id:
                q = q.eq("dodo_customer_id", dodo_customer_id)
            else:
                q = None
            if q:
                q.execute()
                updated = True
        except Exception:
            pass

    with _LOCK:
        data = _load_store()
        orgs = data.get("orgs", {})
        for oid, org in orgs.items():
            match = False
            if org_id and oid == org_id:
                match = True
            if dodo_customer_id and org.get("dodo_customer_id") == dodo_customer_id:
                match = True
            if email and org.get("owner_email") == email.lower():
                match = True
            if match:
                org["plan"] = plan
                if dodo_customer_id:
                    org["dodo_customer_id"] = dodo_customer_id
                if subscription_id:
                    org["dodo_subscription_id"] = subscription_id
                updated = True
        _save_store(data)
    return updated


def list_orgs_for_email(email: str) -> List[Dict[str, Any]]:
    email = email.lower()
    out = []
    with _LOCK:
        for org in _load_store().get("orgs", {}).values():
            if org.get("owner_email") == email or email in org.get("members", []):
                out.append(org)
    return out
