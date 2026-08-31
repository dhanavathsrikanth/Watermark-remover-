# API, teams & organizations

## Auth

| Method | Header | Use case |
|--------|--------|----------|
| API key | `Authorization: Bearer st_live_…` or `X-Api-Key: st_live_…` | Scripts, backends, Zapier |
| Session | `X-User-Email` (+ optional plan header in demo) | Browser UI |

## Endpoints

### Management
- `POST /orgs` – create organization `{ name, owner_email, plan }`
- `POST /api-keys` – create key `{ name, email, scopes? }` → returns full key **once**
- `GET /api-keys?email=` – list prefixes
- `DELETE /api-keys/{id}` – revoke

### Programmatic v1
- `POST /v1/rewrite` – clean + rewrite + scores
- `POST /v1/clean` – Unicode only
- `POST /v1/inspect` – invisible characters
- `GET /v1/me` – plan, org, limits for current key

## Plan limits (API)

| Plan | Words/req | Calls/day | Upload | Multipass |
|------|-----------|-----------|--------|-----------|
| free | 5k | 3 | no | no |
| pro | 50k | 200 | yes | yes |
| team | 100k | 1k | yes | yes |
| business | 200k | 10k | yes | yes |

## Flow for agencies

1. Owner signs up → creates **Organization** (`POST /orgs`)
2. Create **API keys** per environment (prod/staging)
3. Backend jobs call `/v1/rewrite` with the key
4. Dodo Team subscription upgrades org plan (wire via webhook metadata later)
5. Usage appears in analytics / `api_usage` table

## Supabase

Run migration `003_orgs_api_keys.sql` for `organizations`, `org_members`, `api_keys`, `api_usage`.

## Security

- Keys stored as SHA-256 hashes only
- Prefix (`st_live_xxxx`) for UI identification
- Revoke immediately if leaked
- Prefer server-side key use; never ship live keys in mobile apps
