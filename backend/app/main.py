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
    email = (body.get("email") or "").strip().lower()
    if not email:
        raise HTTPException(400, "email required")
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
