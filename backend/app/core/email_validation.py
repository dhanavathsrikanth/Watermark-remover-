"""
Reject disposable / temporary email addresses for auth, invites, orgs, and API keys.
"""

from __future__ import annotations

import re
from typing import Optional, Tuple

# Common disposable / temporary mail domains (lowercase, no @)
# Curated list — extend via DISPOSABLE_EMAIL_EXTRA env (comma-separated) if needed.
DISPOSABLE_DOMAINS = frozenset({
    # Popular temp-mail services
    "10minutemail.com",
    "10minutemail.net",
    "20minutemail.com",
    "33mail.com",
    "guerrillamail.com",
    "guerrillamail.de",
    "guerrillamail.net",
    "guerrillamail.org",
    "guerrillamailblock.com",
    "grr.la",
    "sharklasers.com",
    "guerrillamail.info",
    "mailinator.com",
    "mailinator.net",
    "mailinator2.com",
    "mailinator.org",
    "maildrop.cc",
    "mailnesia.com",
    "meltmail.com",
    "tempmail.com",
    "temp-mail.org",
    "temp-mail.io",
    "tempail.com",
    "tempmailo.com",
    "tempmailaddress.com",
    "throwaway.email",
    "throwawaymail.com",
    "trashmail.com",
    "trashmail.me",
    "trashmail.net",
    "yopmail.com",
    "yopmail.fr",
    "yopmail.net",
    "cool.fr.nf",
    "jetable.org",
    "nospam.ze.tc",
    "nomail.xl.cx",
    "mega.zik.dj",
    "speed.1s.fr",
    "courriel.fr.nf",
    "moncourrier.fr.nf",
    "monemail.fr.nf",
    "monmail.fr.nf",
    "dispostable.com",
    "fakeinbox.com",
    "getnada.com",
    "nada.email",
    "emailondeck.com",
    "mintemail.com",
    "mohmal.com",
    "moakt.com",
    "tempinbox.com",
    "tmpmail.org",
    "tmpmail.net",
    "tmpeml.com",
    "discard.email",
    "discardmail.com",
    "spamgourmet.com",
    "mailcatch.com",
    "mailnull.com",
    "spam4.me",
    "mailsac.com",
    "inboxkitten.com",
    "emailfake.com",
    "fakemailgenerator.com",
    "crazymailing.com",
    "getairmail.com",
    "mailtemp.net",
    "tempr.email",
    "discardmail.de",
    "spambox.us",
    "mailforspam.com",
    "trash-mail.com",
    "mytemp.email",
    "tempmail.dev",
    "burnermail.io",
    "mailpoof.com",
    "tempmailgen.com",
    "1secmail.com",
    "1secmail.org",
    "1secmail.net",
    "wwjmp.com",
    "esiix.com",
    "oosln.com",
    "vjuum.com",
    "xojxe.com",
    "yoggm.com",
    "mailto.plus",
    "fexpost.com",
    "fexbox.org",
    "mailbox.in.ua",
    "rover.info",
    "chapsmail.com",
    "any.pink",
    "merepost.com",
    # Plus addressing abuse often uses these; keep list focused on known disposables
    "mailnesia.com",
    "sharklasers.com",
})

# Domain suffixes / patterns often used by temp providers
DISPOSABLE_SUFFIXES = (
    ".tk",
    ".ml",
    ".ga",
    ".cf",
    ".gq",
)

# Local-part patterns that look like automated temp boxes (weak signal; only with disposable domain)
TEMP_LOCAL_RE = re.compile(
    r"^(tmp|temp|throwaway|trash|spam|noreply|no-reply|mailinator)",
    re.I,
)

EMAIL_RE = re.compile(
    r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$"
)


def _extra_domains() -> frozenset:
    import os
    raw = os.getenv("DISPOSABLE_EMAIL_EXTRA", "")
    if not raw.strip():
        return frozenset()
    return frozenset(d.strip().lower() for d in raw.split(",") if d.strip())


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def split_email(email: str) -> Tuple[str, str]:
    email = normalize_email(email)
    if "@" not in email:
        return email, ""
    local, domain = email.rsplit("@", 1)
    return local, domain


def is_disposable_domain(domain: str) -> bool:
    domain = domain.lower().strip().rstrip(".")
    if not domain:
        return True
    blocked = DISPOSABLE_DOMAINS | _extra_domains()
    if domain in blocked:
        return True
    # subdomain of known disposable (e.g. abc.mailinator.com)
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        candidate = ".".join(parts[i:])
        if candidate in blocked:
            return True
    return False


def is_valid_email_format(email: str) -> bool:
    email = normalize_email(email)
    if not email or len(email) > 254:
        return False
    return bool(EMAIL_RE.match(email))


def validate_email_for_account(
    email: Optional[str],
    *,
    allow_empty: bool = False,
) -> str:
    """
    Validate email for signup, invites, org ownership, API keys.
    Returns normalized email or raises ValueError with user-facing message.
    """
    if email is None or not str(email).strip():
        if allow_empty:
            return ""
        raise ValueError("Email address is required.")

    normalized = normalize_email(str(email))
    if not is_valid_email_format(normalized):
        raise ValueError("Please enter a valid email address.")

    local, domain = split_email(normalized)
    if not domain or "." not in domain:
        raise ValueError("Please enter a valid email address.")

    if is_disposable_domain(domain):
        raise ValueError(
            "Temporary or disposable email addresses are not allowed. "
            "Please use a permanent work or personal email."
        )

    # Block obvious role+disposable style on free TLDs often abused (optional soft check)
    if domain.endswith(DISPOSABLE_SUFFIXES) and TEMP_LOCAL_RE.match(local or ""):
        raise ValueError(
            "Temporary or disposable email addresses are not allowed. "
            "Please use a permanent work or personal email."
        )

    return normalized


def assert_not_disposable(email: Optional[str]) -> str:
    """Alias for validate_email_for_account (required email)."""
    return validate_email_for_account(email, allow_empty=False)
