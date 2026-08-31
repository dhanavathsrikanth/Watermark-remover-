"""
RBAC policy enforcement for organizations and API access.

Central policy decisions — call require_permission() from routes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Dict, Any, Callable

from app.core.org_permissions import PERMISSIONS, role_has, get_member_role
from app.core.api_auth import get_org, AuthContext


class RbacError(Exception):
    def __init__(self, message: str, status_code: int = 403):
        super().__init__(message)
        self.status_code = status_code


@dataclass
class Principal:
    email: Optional[str] = None
    user_id: Optional[str] = None
    org_id: Optional[str] = None
    org_role: Optional[str] = None  # owner | admin | member
    plan: str = "free"
    auth_type: str = "anonymous"
    is_api_key: bool = False


def principal_from_auth_context(ctx: AuthContext) -> Principal:
    role = None
    if ctx.org_id:
        org = get_org(ctx.org_id)
        role = get_member_role(org, ctx.email)
    return Principal(
        email=ctx.email,
        user_id=ctx.user_id,
        org_id=ctx.org_id,
        org_role=role,
        plan=ctx.plan,
        auth_type=ctx.auth_type,
        is_api_key=ctx.auth_type == "api_key",
    )


def principal_for_org_actor(org_id: str, email: str) -> Principal:
    org = get_org(org_id)
    role = get_member_role(org, email)
    if not role and org and org.get("owner_email", "").lower() == email.lower():
        role = "owner"
    return Principal(
        email=email.lower(),
        org_id=org_id,
        org_role=role,
        plan=(org or {}).get("plan", "free"),
        auth_type="session",
    )


def require_permission(
    principal: Principal,
    permission: str,
    *,
    org_id: Optional[str] = None,
) -> None:
    """
    Enforce a named permission.
    Raises RbacError (403) if denied.
    """
    if permission not in PERMISSIONS:
        raise RbacError(f"Unknown permission: {permission}", 500)

    # Org-scoped permissions need membership
    if permission.startswith("org."):
        target_org = org_id or principal.org_id
        if not target_org:
            raise RbacError("Organization context required")
        if principal.org_id and principal.org_id != target_org:
            # re-resolve role for target org
            org = get_org(target_org)
            role = get_member_role(org, principal.email)
        else:
            role = principal.org_role
            if not role and principal.email:
                org = get_org(target_org)
                role = get_member_role(org, principal.email)
        if not role:
            raise RbacError("Not a member of this organization")
        if not role_has(role, permission):
            raise RbacError(
                f"Role '{role}' cannot perform '{permission}'"
            )
        return

    # Global / plan-based (example hooks)
    if permission == "api.use":
        if principal.auth_type == "anonymous":
            raise RbacError("Authentication required", 401)
        return

    raise RbacError(f"Unhandled permission: {permission}", 500)


def enforce_route_policy(
    *,
    email: Optional[str],
    org_id: Optional[str],
    permission: str,
) -> Principal:
    if not email:
        raise RbacError("Authentication required", 401)
    if not org_id:
        raise RbacError("org_id required")
    principal = principal_for_org_actor(org_id, email)
    require_permission(principal, permission, org_id=org_id)
    return principal


# Policy catalog for documentation / admin UI
POLICY_CATALOG = [
    {"id": "org.read", "description": "View organization details", "roles": sorted(PERMISSIONS["org.read"])},
    {"id": "org.invite", "description": "Invite members", "roles": sorted(PERMISSIONS["org.invite"])},
    {"id": "org.billing", "description": "Manage billing and plan", "roles": sorted(PERMISSIONS["org.billing"])},
    {"id": "org.apikeys.create", "description": "Create API keys", "roles": sorted(PERMISSIONS["org.apikeys.create"])},
    {"id": "org.apikeys.revoke", "description": "Revoke API keys", "roles": sorted(PERMISSIONS["org.apikeys.revoke"])},
    {"id": "org.apikeys.use", "description": "Call API with org credentials", "roles": sorted(PERMISSIONS["org.apikeys.use"])},
    {"id": "org.analytics", "description": "View org usage analytics", "roles": sorted(PERMISSIONS["org.analytics"])},
    {"id": "org.delete", "description": "Delete organization", "roles": sorted(PERMISSIONS["org.delete"])},
]
