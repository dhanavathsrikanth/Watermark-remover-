# Email deliverability metrics

## Core KPIs (what to track)

| Metric | Formula | Healthy target (2025–2026) |
|--------|---------|----------------------------|
| **Delivery rate** | delivered / sent | ≥ 95% |
| **Bounce rate** | bounced / (sent or processed) | < 1% ideal; investigate ≥ 2% |
| **Spam complaint rate** | complained / delivered | < 0.1% best practice; **never ≥ 0.3%** (Gmail bulk) |
| **Open rate** | opened / delivered | Diagnostic only (Apple MPP inflates) |
| **Click rate** | clicked / delivered | Better engagement signal than opens |
| **Inbox placement** | seed/inbox tests | ≥ 85–90% when measurable |

**Not the same:** SMTP “accepted” ≠ inbox. Many messages are accepted then filtered to spam.

## SansTrace implementation

| Piece | Path |
|-------|------|
| Event store | `email_metrics.record_event` + file / `email_events` table |
| On send | `record_send_attempt` from `email_notify` |
| Resend events | `POST /webhooks/resend` → `ingest_resend_webhook` |
| Dashboard API | `GET /metrics/email?days=30` |
| Migration | `005_email_events.sql` |

Resend event types mapped: sent, delivered, bounced, complained, opened, clicked, delivery_delayed, failed, suppressed.

## Health score (internal)

Starts at 100; penalizes high bounce, high complaint, low delivery. Labels: excellent / good / caution / poor.

## Authentication checklist (domain)

1. **SPF** – authorize Resend/SMTP  
2. **DKIM** – sign messages  
3. **DMARC** – policy + alignment (adoption still lagging industry-wide)  
4. **List-Unsubscribe** – required for bulk (Gmail/Yahoo); transactional invites are lower risk but still use a clear from domain  

## Operational guardrails

- Hard bounce → suppress address; do not keep inviting  
- Complaint → suppress immediately  
- Warm up new domains; avoid sudden volume spikes  
- Use Google Postmaster Tools for Gmail reputation  

## Configure Resend webhooks

1. Resend → Webhooks → URL `https://api.yourdomain.com/webhooks/resend`  
2. Subscribe: `email.delivered`, `email.bounced`, `email.complained`, `email.opened`, `email.clicked`  
3. Optional: `RESEND_WEBHOOK_SECRET` for signature checks  

## Example

```bash
curl -H "X-Admin-Key: $SANSTRACE_ADMIN_KEY" \
  "http://localhost:8000/metrics/email?days=30"
```
