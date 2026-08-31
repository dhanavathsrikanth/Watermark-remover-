# Email templates & RBAC enforcement

## Email template design

**Module:** `app/core/email_templates.py`

| Template | Use |
|----------|-----|
| `org_invite_template` | Member/admin invites |
| `billing_receipt_template` | Plan upgraded |

Design choices:
- Table-based layout + inline CSS (Gmail/Outlook-safe)
- Brand colors aligned with UI (`#c2410c` accent)
- Preheader text for inbox preview
- Primary CTA button + plaintext fallback link
- No external images (deliverability)
- Footer with “we never ask for passwords”

**Preview:** `GET /dev/email-preview/invite` (HTML)

**Send path:** `email_notify.send_org_invite_email` → Resend / SMTP / log

## RBAC policy enforcement

**Modules:**
- `org_permissions.py` – permission → roles map
- `rbac.py` – `Principal`, `require_permission`, `enforce_route_policy`

### Enforcement points

| Route | Permission |
|-------|------------|
| `POST /orgs/invites` | `org.invite` |
| `POST /orgs/billing-portal` | `org.billing` |
| (extend) API key create | `org.apikeys.create` |

### Decision flow

1. Build `Principal` from email + org membership  
2. `require_permission(principal, "org.invite", org_id=...)`  
3. On failure → `RbacError` → HTTP 403  

### Catalog

`GET /orgs/permissions` returns:
- role matrix  
- `policies` catalog (id, description, roles)  
- enforcement note  

### Extending

```python
from app.core.rbac import enforce_route_policy, RbacError

try:
    enforce_route_policy(email=actor, org_id=org_id, permission="org.apikeys.create")
except RbacError as e:
    raise HTTPException(e.status_code, str(e))
```

Add new permissions only in `PERMISSIONS` inside `org_permissions.py`, then enforce via `rbac.py`.
