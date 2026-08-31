"""
Organization role permissions.

Roles:
  owner  – full control, billing, delete org, transfer ownership
  admin  – invite/revoke members, manage API keys, no billing transfer
  member – use org resources / API keys assigned, read org info
"""

from __future__ import annotations

from typing import Optional, Set, Dict, Any

# permission -> roles that have it
PERMISSIONS: Dict[str, Set[str]] = {
    "org.read": {"owner", "admin", "member"},
    "org.update": {"owner", "admin"},
    "org.delete": {"owner"},
    "org.billing": {"owner"},
    "org.invite": {"owner", "admin"},
    "org.invite_revoke": {"owner", "admin"},
    "org.members.manage": {"owner", "admin"},
    "org.members.remove_admin": {"owner"},
    "org.apikeys.create": {"owner", "admin"},
    "org.apikeys.revoke": {"owner", "admin"},
    "org.apikeys.use": {"owner", "admin", "member"},
    "org.analytics": {"owner", "admin"},
}


def role_has(role: str, permission: str) -> bool:
    allowed = PERMISSIONS.get(permission, set())
    return role in allowed


def require_role(role: Optional[str], permission: str) -> None:
    if not role or not role_has(role, permission):
        raise PermissionError(
            f"Missing permission '{permission}' for role '{role or 'none'}'"
        )


def get_member_role(org: Optional[Dict[str, Any]], email: Optional[str]) -> Optional[str]:
    """Resolve role from file-store org or supabase-shaped dict."""
    if not org or not email:
        return None
    email = email.lower()
    if org.get("owner_email", "").lower() == email:
        return "owner"
    # optional roles map: { email: role }
    roles = org.get("roles") or {}
    if email in roles:
        return roles[email]
    members = org.get("members") or []
    if email in [m.lower() if isinstance(m, str) else m for m in members]:
        return "member"
    return None


def permission_matrix() -> Dict[str, list]:
    """For docs / UI."""
    out: Dict[str, list] = {"owner": [], "admin": [], "member": []}
    for perm, roles in PERMISSIONS.items():
        for r in roles:
            out[r].append(perm)
    return out
