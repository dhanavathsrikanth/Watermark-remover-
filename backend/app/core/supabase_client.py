"""
Supabase client for SansTrace.
Uses service role key on the backend (bypasses RLS) for webhooks + analytics.
Falls back gracefully when env is not set.
"""

from __future__ import annotations

import os
from typing import Any, Optional

_client = None
_enabled = False


def is_supabase_enabled() -> bool:
    return bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"))


def get_supabase():
    global _client, _enabled
    if _client is not None:
        return _client if _enabled else None
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        _enabled = False
        _client = False
        return None
    try:
        from supabase import create_client
        _client = create_client(url, key)
        _enabled = True
        return _client
    except Exception:
        _enabled = False
        _client = False
        return None
