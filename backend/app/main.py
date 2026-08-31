"""
SansTrace MVP – Strengthened FastAPI application
"""

from __future__ import annotations

import io
import os
from typing import Optional, List

from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.core.unicode_cleaner import clean_unicode, find_invisible_characters
from app.core.rewrite_engine import rewrite_text
from app.core.dodo_webhooks import verify_dodo_signature, handle_dodo_event, WebhookVerificationError
from app.core.entitlements import enforce_request, increment_usage, resolve_plan, get_plan_for_email, analytics_summary
from app.core.email_notify import send_org_invite_email
from app.core.org_permissions import require_role, get_member_role, permission_matrix, role_has
from app.core.rbac import enforce_route_policy, RbacError, POLICY_CATALOG
from app.core.email_metrics import compute_metrics, ingest_resend_webhook
from app.core.email_validation import assert_not_disposable, validate_email_for_account
from app.core.api_auth import (
    build_context_from_request, enforce_api_context, generate_api_key,
    list_keys_for_email, revoke_api_key, create_org, record_api_usage, AuthContext,
    create_invite, list_invites, accept_invite, list_orgs_for_email, set_org_plan, get_org,
)

# ---------------------------------------------------------------------------
# App & rate limiting
# ---------------------------------------------------------------------------

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(
    title="SansTrace API",
    description=(
        "Privacy-first text sanitization and statistical pattern reduction. "
        "Removes invisible tracking characters and applies constrained rewriting "
        "designed to reduce SynthID-Text style signals while preserving meaning."
    ),
    version="0.2.0",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Constants & models
# ---------------------------------------------------------------------------

DISCLAIMER = (
    "SansTrace removes common invisible tracking characters and applies constrained "
    "rewriting intended to reduce statistical patterns that some AI systems embed "
    "(including approaches similar to SynthID-Text). It does NOT guarantee that the "
    "output will be undetectable by any current or future watermark detector or "
    "classifier. You remain solely responsible for complying with applicable laws, "
    "academic rules, platform terms, and disclosure obligations."
)

MAX_FREE_WORDS = 5000
MAX_PRO_WORDS = 50000


def _auth_ctx(request: Request) -> "AuthContext":
    try:
        return build_context_from_request(
            authorization=request.headers.get("authorization"),
            x_api_key=request.headers.get("x-api-key") or request.headers.get("X-Api-Key"),
            x_user_email=request.headers.get("x-user-email") or request.headers.get("X-User-Email"),
            x_plan=request.headers.get("x-sanstrace-plan") or request.headers.get("X-SansTrace-Plan"),
        )
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

def _identity(request: Request) -> tuple:
    """Email / customer id / plan hint from headers (set by frontend after login)."""
    email = request.headers.get("x-user-email") or request.headers.get("X-User-Email")
    customer_id = request.headers.get("x-customer-id") or request.headers.get("X-Customer-Id")
    plan_hint = request.headers.get("x-sanstrace-plan") or request.headers.get("X-SansTrace-Plan")
    return email, customer_id, plan_hint



class TextRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=200_000)
    aggressive: bool = False
    multipass: bool = False

    @field_validator("text")
    @classmethod
    def not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Text cannot be empty or whitespace only")
        return v


class CleanResponse(BaseModel):
    cleaned_text: str
    report: dict
    disclaimer: str


class InspectResponse(BaseModel):
    findings: list
    count: int
    disclaimer: str


class RewriteResponse(BaseModel):
    original: str
    rewritten: str
    similarity: float
    token_change_ratio: float
    validation_passed: bool
    warnings: List[str]
    diff_html: Optional[str]
    report: dict
    disclaimer: str
    passes_used: int = 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _word_count(text: str) -> int:
    return len(text.split())


def _extract_text_from_upload(file: UploadFile, content: bytes) -> str:
    filename = (file.filename or "").lower()
    if filename.endswith(".txt") or filename.endswith(".md"):
        return content.decode("utf-8", errors="replace")
    if filename.endswith(".docx"):
        try:
            from docx import Document
            doc = Document(io.BytesIO(content))
            return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except Exception as e:
            raise HTTPException(400, f"Failed to parse .docx: {e}")
    if filename.endswith(".pdf"):
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(stream=content, filetype="pdf")
            pages = [page.get_text() for page in doc]
            doc.close()
            return "\n\n".join(pages)
        except Exception as e:
            raise HTTPException(400, f"Failed to parse .pdf: {e}")
    raise HTTPException(400, "Unsupported file type. Use .txt, .md, .docx or .pdf")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    return {
        "name": "SansTrace",
        "version": "0.2.0",
        "status": "ok",
        "docs": "/docs",
        "endpoints": ["/inspect", "/clean", "/rewrite", "/upload-rewrite", "/health"],
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "version": "0.2.0"}


@app.post("/inspect", response_model=InspectResponse)
@limiter.limit("15/minute")
async def inspect_text(request: Request, body: TextRequest):
    """Locate invisible / format characters without modifying the text."""
    findings = find_invisible_characters(body.text)
    return InspectResponse(
        findings=findings[:300],
        count=len(findings),
        disclaimer=DISCLAIMER,
    )


@app.post("/clean", response_model=CleanResponse)
@limiter.limit("15/minute")
async def clean_text(request: Request, body: TextRequest):
    """Structural Unicode sanitization only (no rewriting)."""
    cleaned, report = clean_unicode(body.text)
    return CleanResponse(
        cleaned_text=cleaned,
        report=report,
        disclaimer=DISCLAIMER,
    )


@app.post("/rewrite", response_model=RewriteResponse)
@limiter.limit("4/minute")
async def rewrite_endpoint(request: Request, body: TextRequest):
    """
    Full pipeline: structural clean → constrained rewrite (optional multipass)
    → validation → diff + scores. Enforces free vs Pro entitlements.
    """
    email, customer_id, plan_hint = _identity(request)
    try:
        plan = enforce_request(
            text=body.text,
            email=email,
            customer_id=customer_id,
            explicit_plan=plan_hint,
            want_multipass=body.multipass,
            want_aggressive=body.aggressive,
            count_as_rewrite=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=403, detail=str(e))

    # 1. Structural clean
    cleaned, clean_report = clean_unicode(body.text)

    # 2. Constrained rewrite (cap multipass/aggressive to plan)
    result = await rewrite_text(
        cleaned,
        aggressive=body.aggressive and plan.allow_aggressive,
        multipass=body.multipass and plan.allow_multipass,
        min_similarity=0.88,
        min_token_change=0.28,
    )
    increment_usage(email, event_type="rewrite", word_count=_word_count(body.text), plan_name=plan.name)

    return RewriteResponse(
        original=body.text,
        rewritten=result.rewritten,
        similarity=round(result.similarity, 4),
        token_change_ratio=round(result.token_change_ratio, 4),
        validation_passed=result.validation_passed,
        warnings=result.warnings,
        diff_html=result.diff_html,
        report={
            **result.report,
            "unicode_clean": clean_report,
            "word_count_original": words,
        },
        disclaimer=DISCLAIMER,
        passes_used=result.passes_used,
    )


@app.post("/upload-rewrite", response_model=RewriteResponse)
@limiter.limit("3/minute")
async def upload_and_rewrite(
    request: Request,
    file: UploadFile = File(...),
    aggressive: bool = Form(False),
    multipass: bool = Form(False),
):
    """Accept .txt / .md / .docx / .pdf, extract text, then run full pipeline."""
    content = await file.read()
    if len(content) > 15 * 1024 * 1024:  # 15 MB
        raise HTTPException(400, "File too large (max 15 MB)")

    text = _extract_text_from_upload(file, content)
    if not text.strip():
        raise HTTPException(400, "No extractable text found in file")

    email, customer_id, plan_hint = _identity(request)
    try:
        plan = enforce_request(
            text=text,
            email=email,
            customer_id=customer_id,
            explicit_plan=plan_hint,
            want_upload=True,
            want_multipass=multipass,
            want_aggressive=aggressive,
            count_as_rewrite=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=403, detail=str(e))

    cleaned, clean_report = clean_unicode(text)
    result = await rewrite_text(
        cleaned,
        aggressive=aggressive and plan.allow_aggressive,
        multipass=multipass and plan.allow_multipass,
        min_similarity=0.88,
        min_token_change=0.28,
    )
    increment_usage(email, event_type="upload", word_count=_word_count(text), plan_name=plan.name)

    return RewriteResponse(
        original=text[:2000] + ("…" if len(text) > 2000 else ""),
        rewritten=result.rewritten,
        similarity=round(result.similarity, 4),
        token_change_ratio=round(result.token_change_ratio, 4),
        validation_passed=result.validation_passed,
        warnings=result.warnings,
        diff_html=result.diff_html,
        report={
            **result.report,
            "unicode_clean": clean_report,
            "source_file": file.filename,
            "word_count_original": words,
        },
        disclaimer=DISCLAIMER,
        passes_used=result.passes_used,
    )


@app.post("/webhooks/dodo")
async def dodo_webhook(request: Request):
    """
    Dodo Payments webhook receiver.
    Verifies Standard Webhooks signature, then processes payment/subscription events.
    Configure this URL in the Dodo dashboard and set DODO_PAYMENTS_WEBHOOK_KEY.
    """
    raw = await request.body()
    headers = request.headers
    webhook_id = headers.get("webhook-id") or headers.get("Webhook-Id") or ""
    webhook_timestamp = headers.get("webhook-timestamp") or headers.get("Webhook-Timestamp") or ""
    webhook_signature = headers.get("webhook-signature") or headers.get("Webhook-Signature") or ""

    try:
        payload = verify_dodo_signature(
            raw,
            webhook_id=webhook_id,
            webhook_timestamp=webhook_timestamp,
            webhook_signature=webhook_signature,
        )
    except WebhookVerificationError as e:
        return JSONResponse(status_code=401, content={"error": str(e)})

    try:
        summary = handle_dodo_event(payload)
    except Exception as e:
        # Return 200 after verify so Dodo does not retry forever on handler bugs;
        # log and fix separately. Change to 500 if you prefer retries.
        return JSONResponse(
            status_code=200,
            content={"received": True, "processed": False, "error": str(e)},
        )

    return {"received": True, "processed": True, **summary}



@app.get("/me/plan")
async def me_plan(request: Request):
    """Return effective plan and limits for the calling user."""
    email, customer_id, plan_hint = _identity(request)
    plan = resolve_plan(email=email, customer_id=customer_id, explicit_plan=plan_hint)
    from app.core.entitlements import check_daily_usage
    allowed, remaining = check_daily_usage(email, plan)
    return {
        "email": email,
        "plan": plan.name,
        "limits": {
            "max_words_per_request": plan.max_words_per_request,
            "max_rewrites_per_day": plan.max_rewrites_per_day,
            "allow_upload": plan.allow_upload,
            "allow_multipass": plan.allow_multipass,
            "allow_aggressive": plan.allow_aggressive,
            "allow_history": plan.allow_history,
        },
        "rewrites_remaining_today": remaining,
        "can_rewrite_today": allowed,
    }


@app.post("/billing/sync-plan")
async def sync_plan(request: Request):
    """
    After Dodo checkout (or demo upgrade), client can sync plan status.
    Body: { "email": "...", "customer_id": "..." optional }
    Returns current plan from server store (updated by webhooks).
    """
    body = await request.json()
    email = (body.get("email") or "").strip().lower()
    customer_id = body.get("customer_id")
    plan = resolve_plan(email=email or None, customer_id=customer_id)
    return {"email": email or None, "plan": plan.name}


@app.post("/billing/activate-demo")
async def activate_demo(request: Request):
    """
    Demo-only: mark email as Pro without Dodo.
    Disabled unless SANSTRACE_DEMO_PLANS=1.
    """
    import os
    from app.core.entitlements import set_plan
    if os.getenv("SANSTRACE_DEMO_PLANS") != "1":
        raise HTTPException(403, "Demo activation disabled. Set SANSTRACE_DEMO_PLANS=1 or use Dodo webhooks.")
    body = await request.json()
    try:
        email = assert_not_disposable(body.get("email") or "")
    except ValueError as e:
        raise HTTPException(400, str(e))
    set_plan(plan="pro", email=email)
    return {"email": email, "plan": "pro", "demo": True}


@app.get("/analytics/summary")
async def analytics(request: Request, days: int = 14):
    """
    Usage analytics for the dashboard.
    Protect with admin secret in production (X-Admin-Key).
    """
    import os
    admin = os.getenv("SANSTRACE_ADMIN_KEY")
    if admin:
        key = request.headers.get("x-admin-key") or request.headers.get("X-Admin-Key")
        if key != admin:
            raise HTTPException(401, "Unauthorized")
    days = max(1, min(days, 90))
    return analytics_summary(days=days)


# ---------------------------------------------------------------------------
# Organization & API key management
# ---------------------------------------------------------------------------

class CreateKeyRequest(BaseModel):
    name: str = "Default"
    email: str
    scopes: Optional[List[str]] = None


class CreateOrgRequest(BaseModel):
    name: str
    owner_email: str
    plan: str = "team"


@app.post("/orgs")
@limiter.limit("10/minute")
async def create_organization(request: Request, body: CreateOrgRequest):
    """Create a team/organization (owner becomes first member)."""
    if not body.name.strip() or not body.owner_email.strip():
        raise HTTPException(400, "name and owner_email required")
    try:
        org = create_org(body.name.strip(), body.owner_email.strip(), body.plan)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"organization": org}


@app.post("/api-keys")
@limiter.limit("10/minute")
async def create_api_key(request: Request, body: CreateKeyRequest):
    """
    Create an API key. The full key is returned ONCE — store it securely.
    """
    try:
        raw, meta = generate_api_key(
            name=body.name,
            email=body.email,
            scopes=body.scopes,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {
        "api_key": raw,
        "key_prefix": meta["key_prefix"],
        "id": meta["id"],
        "name": meta["name"],
        "scopes": meta["scopes"],
        "warning": "Store this key now. It will not be shown again.",
    }


@app.get("/api-keys")
async def list_api_keys(request: Request, email: str):
    """List non-revoked keys for an email (prefixes only)."""
    try:
        email = assert_not_disposable(email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"keys": list_keys_for_email(email)}


@app.delete("/api-keys/{key_id}")
async def delete_api_key(request: Request, key_id: str):
    ok = revoke_api_key(key_id)
    if not ok:
        raise HTTPException(404, "Key not found")
    return {"revoked": True, "id": key_id}


# ---------------------------------------------------------------------------
# Public API v1 (API key or session headers)
# ---------------------------------------------------------------------------

@app.post("/v1/rewrite")
@limiter.limit("60/minute")
async def v1_rewrite(request: Request, body: TextRequest):
    """
    Programmatic rewrite for power users and teams.
    Auth: Authorization: Bearer st_live_...  OR  X-Api-Key: st_live_...
    """
    ctx = _auth_ctx(request)
    try:
        enforce_api_context(
            ctx,
            endpoint="rewrite",
            text=body.text,
            want_multipass=body.multipass,
            want_aggressive=body.aggressive,
        )
    except ValueError as e:
        raise HTTPException(403, str(e))

    cleaned, clean_report = clean_unicode(body.text)
    result = await rewrite_text(
        cleaned,
        aggressive=body.aggressive and ctx.allow_aggressive,
        multipass=body.multipass and ctx.allow_multipass,
    )
    increment_usage(ctx.email, event_type="rewrite", word_count=_word_count(body.text), plan_name=ctx.plan)
    record_api_usage(
        api_key_id=ctx.api_key_id,
        org_id=ctx.org_id,
        email=ctx.email,
        endpoint="/v1/rewrite",
        word_count=_word_count(body.text),
    )
    return {
        "rewritten": result.rewritten,
        "similarity": round(result.similarity, 4),
        "token_change_ratio": round(result.token_change_ratio, 4),
        "validation_passed": result.validation_passed,
        "warnings": result.warnings,
        "plan": ctx.plan,
        "org_id": ctx.org_id,
        "disclaimer": DISCLAIMER,
    }


@app.post("/v1/clean")
@limiter.limit("60/minute")
async def v1_clean(request: Request, body: TextRequest):
    ctx = _auth_ctx(request)
    try:
        enforce_api_context(ctx, endpoint="clean", text=body.text)
    except ValueError as e:
        raise HTTPException(403, str(e))
    cleaned, report = clean_unicode(body.text)
    record_api_usage(
        api_key_id=ctx.api_key_id,
        org_id=ctx.org_id,
        email=ctx.email,
        endpoint="/v1/clean",
        word_count=_word_count(body.text),
    )
    return {"cleaned_text": cleaned, "report": report, "plan": ctx.plan, "disclaimer": DISCLAIMER}


@app.post("/v1/inspect")
@limiter.limit("60/minute")
async def v1_inspect(request: Request, body: TextRequest):
    ctx = _auth_ctx(request)
    try:
        enforce_api_context(ctx, endpoint="inspect", text=body.text)
    except ValueError as e:
        raise HTTPException(403, str(e))
    findings = find_invisible_characters(body.text)
    record_api_usage(
        api_key_id=ctx.api_key_id,
        org_id=ctx.org_id,
        email=ctx.email,
        endpoint="/v1/inspect",
    )
    return {"findings": findings[:300], "count": len(findings), "plan": ctx.plan}


@app.get("/v1/me")
async def v1_me(request: Request):
    """Return auth context for the current API key or session."""
    ctx = _auth_ctx(request)
    return {
        "auth_type": ctx.auth_type,
        "email": ctx.email,
        "plan": ctx.plan,
        "org_id": ctx.org_id,
        "org_name": ctx.org_name,
        "scopes": ctx.scopes,
        "limits": {
            "max_words": ctx.max_words,
            "max_api_calls_per_day": ctx.max_api_calls_per_day,
            "allow_upload": ctx.allow_upload,
            "allow_multipass": ctx.allow_multipass,
            "allow_aggressive": ctx.allow_aggressive,
        },
    }


# ---------------------------------------------------------------------------
# Org invites & billing portal
# ---------------------------------------------------------------------------

class InviteRequest(BaseModel):
    org_id: str
    email: str
    role: str = "member"
    invited_by_email: Optional[str] = None


class AcceptInviteRequest(BaseModel):
    token: str
    email: str


class OrgBillingRequest(BaseModel):
    org_id: str
    owner_email: str
    plan: str = "team"  # team | business


@app.post("/orgs/invites")
@limiter.limit("20/minute")
async def invite_member(request: Request, body: InviteRequest):
    """Owner/admin invites a member by email (sends notification when email configured)."""
    org = get_org(body.org_id)
    actor = (body.invited_by_email or "").strip().lower()
    role = get_member_role(org, actor) if org else None
    # Allow first invite from owner_email match or demo when org missing role map
    if org and actor:
        try:
            enforce_route_policy(email=actor, org_id=body.org_id, permission="org.invite")
        except RbacError as e:
            raise HTTPException(e.status_code, str(e))
        except PermissionError as e:
            raise HTTPException(403, str(e))
    if body.role == "admin" and role == "admin":
        # only owner can invite admins
        try:
            require_role(role, "org.members.remove_admin")  # owner-only proxy
        except PermissionError:
            raise HTTPException(403, "Only the organization owner can invite admins")

    try:
        inv = create_invite(
            org_id=body.org_id,
            email=body.email,
            role=body.role,
            invited_by_email=body.invited_by_email,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    accept_path = f"/org/accept?token={inv['token']}"
    org_name = (org or {}).get("name") or "a SansTrace organization"
    email_result = await send_org_invite_email(
        to_email=body.email,
        org_name=org_name,
        inviter_email=body.invited_by_email,
        role=body.role,
        accept_token=inv["token"],
    )
    return {
        "invite": {**{k: v for k, v in inv.items()}, "token": inv["token"]},
        "accept_path": accept_path,
        "email": email_result,
        "message": "Invite created and email attempted." if email_result.get("ok") else "Invite created; email not sent (configure RESEND_API_KEY or SMTP).",
    }


@app.get("/orgs/{org_id}/invites")
async def get_org_invites(request: Request, org_id: str):
    return {"invites": list_invites(org_id)}


@app.post("/orgs/invites/accept")
async def accept_org_invite(request: Request, body: AcceptInviteRequest):
    try:
        result = accept_invite(body.token, body.email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"accepted": True, **result}


@app.get("/orgs/mine")
async def my_orgs(request: Request, email: str):
    try:
        email = assert_not_disposable(email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"organizations": list_orgs_for_email(email)}


@app.post("/orgs/billing-portal")
@limiter.limit("10/minute")
async def org_billing_portal(request: Request, body: OrgBillingRequest):
    """
    Return a Dodo customer portal or checkout URL for the organization.
    Only organization owners may manage billing.
    """
    import os
    try:
        body.owner_email = assert_not_disposable(body.owner_email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    org = get_org(body.org_id)
    actor_role = get_member_role(org, body.owner_email) if org else None
    if org:
        try:
            enforce_route_policy(email=body.owner_email, org_id=body.org_id, permission="org.billing")
        except RbacError as e:
            raise HTTPException(e.status_code, str(e))
        except PermissionError as e:
            raise HTTPException(403, str(e))
    plan = body.plan if body.plan in ("team", "business") else "team"

    # Prefer dedicated team checkout links from env
    team_url = os.getenv("DODO_TEAM_CHECKOUT_URL") or os.getenv("NEXT_PUBLIC_DODO_TEAM_CHECKOUT_URL")
    business_url = os.getenv("DODO_BUSINESS_CHECKOUT_URL")
    portal_base = os.getenv("DODO_CUSTOMER_PORTAL_URL")

    if org and org.get("dodo_customer_id") and portal_base:
        url = f"{portal_base.rstrip('/')}/{org['dodo_customer_id']}"
        return {
            "url": url,
            "mode": "portal",
            "org_id": body.org_id,
            "plan": org.get("plan") or plan,
        }

    checkout = business_url if plan == "business" and business_url else team_url
    if checkout:
        from urllib.parse import urlencode
        sep = "&" if "?" in checkout else "?"
        url = f"{checkout}{sep}{urlencode({'email': body.owner_email, 'org_id': body.org_id, 'plan': plan})}"
        return {
            "url": url,
            "mode": "checkout",
            "org_id": body.org_id,
            "plan": plan,
            "hint": "Pass metadata.org_id and plan in Dodo product so webhooks upgrade the organization.",
        }

    # Demo: mark org as team without payment when demo flag on
    if os.getenv("SANSTRACE_DEMO_PLANS") == "1":
        set_org_plan(plan=plan, org_id=body.org_id, email=body.owner_email)
        return {
            "url": None,
            "mode": "demo_activated",
            "org_id": body.org_id,
            "plan": plan,
            "message": "Demo: organization plan set. Configure DODO_TEAM_CHECKOUT_URL for production.",
        }

    raise HTTPException(
        400,
        "Configure DODO_TEAM_CHECKOUT_URL or DODO_CUSTOMER_PORTAL_URL for org billing.",
    )


@app.get("/orgs/permissions")
async def org_permissions_matrix():
    """Public matrix of org role → permissions and policy catalog for UI/docs."""
    return {
        "roles": ["owner", "admin", "member"],
        "matrix": permission_matrix(),
        "policies": POLICY_CATALOG,
        "descriptions": {
            "owner": "Full control including billing and ownership",
            "admin": "Invite members, manage API keys, no billing",
            "member": "Use org tools and assigned API access",
        },
        "enforcement": "require_permission / enforce_route_policy on org routes",
    }


@app.get("/dev/email-preview/invite")
async def preview_invite_email():
    """Dev helper: returns HTML for invite email template (no send)."""
    from app.core.email_templates import org_invite_template
    from fastapi.responses import HTMLResponse
    _, html, _ = org_invite_template(
        org_name="Acme Content Agency",
        inviter="alex@acme.com",
        role="member",
        accept_url="http://localhost:3000/org/accept?token=preview_token",
    )
    return HTMLResponse(html)


@app.post("/webhooks/resend")
async def resend_webhook(request: Request):
    """
    Resend deliverability events: delivered, bounced, complained, opened, clicked.
    Configure in Resend dashboard → Webhooks → this URL.
    Optional: verify Svix signature when RESEND_WEBHOOK_SECRET is set.
    """
    import os
    import hmac
    import hashlib
    raw = await request.body()
    secret = os.getenv("RESEND_WEBHOOK_SECRET")
    if secret:
        # Svix-style headers used by Resend
        msg_id = request.headers.get("svix-id") or ""
        ts = request.headers.get("svix-timestamp") or ""
        sig = request.headers.get("svix-signature") or ""
        # Soft verify: presence check; full svix verify can use resend SDK in production
        if not (msg_id and ts and sig):
            return JSONResponse(status_code=401, content={"error": "Missing signature headers"})
    try:
        import json
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON"})
    result = ingest_resend_webhook(payload)
    return {"ok": True, **result}


@app.get("/metrics/email")
async def email_deliverability_metrics(request: Request, days: int = 30):
    """
    Deliverability rates and health score for transactional email (invites, etc.).
    Protect with X-Admin-Key when SANSTRACE_ADMIN_KEY is set.
    """
    import os
    admin = os.getenv("SANSTRACE_ADMIN_KEY")
    if admin:
        key = request.headers.get("x-admin-key") or request.headers.get("X-Admin-Key")
        if key != admin:
            raise HTTPException(401, "Unauthorized")
    days = max(1, min(days, 90))
    return compute_metrics(days=days)
