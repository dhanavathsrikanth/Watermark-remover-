# Org roles & invite email

## Roles

| Permission | Owner | Admin | Member |
|------------|-------|-------|--------|
| org.read | ✓ | ✓ | ✓ |
| org.invite | ✓ | ✓ | |
| org.billing | ✓ | | |
| org.apikeys.create | ✓ | ✓ | |
| org.apikeys.use | ✓ | ✓ | ✓ |
| org.analytics | ✓ | ✓ | |
| org.delete | ✓ | | |
| Invite other admins | ✓ | | |

API: `GET /orgs/permissions`

## Invite email

On `POST /orgs/invites`, the server calls `send_org_invite_email`.

1. **Resend** – set `RESEND_API_KEY` and `EMAIL_FROM`
2. **SMTP** – set `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`
3. **Dev** – logs only; accept link still returned in JSON/UI

`APP_BASE_URL` builds the accept link: `{APP_BASE_URL}/org/accept?token=...`

## Enforcement

- Invite: requires `org.invite`; inviting `admin` requires owner
- Billing portal: requires `org.billing` (owner only)
