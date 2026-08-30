# SansTrace MVP Status – v0.2 (Strengthened Engine)

## What improved in this iteration

### Unicode Cleaner (production-grade)
- Expanded ALWAYS_REMOVE set (bidi overrides, isolates, soft hyphen, etc.)
- Unusual spaces (NBSP, thin, hair, ideographic…) normalized to regular space
- Smarter ZWJ handling: kept only inside emoji sequences
- Better diagnostic report with code points + names

### Rewrite Engine (stronger statistical dispersion)
- Two distinct system prompts: **balanced** and **aggressive**
- Higher frequency / presence penalties in aggressive mode
- Automatic **chunking** on paragraph boundaries for long text
- Optional **multipass** (second rewrite pass) for higher token change
- Validation thresholds: similarity ≥ 0.88, token-change ≥ 0.28 (higher in aggressive)
- Length-change warning
- Passes used reported in response

### FastAPI Backend
- Version bumped to 0.2.0
- New `/upload-rewrite` endpoint (.txt, .md, .docx, .pdf)
- `multipass` flag on rewrite requests
- Cleaner error messages and word-count limits
- Rate limits: 15/min inspect+clean, 4/min rewrite, 3/min upload
- Stronger request validation

## Endpoints

| Method | Path             | Purpose                          |
|--------|------------------|----------------------------------|
| GET    | /                | Service info                     |
| GET    | /health          | Health check                     |
| POST   | /inspect         | Find invisible characters        |
| POST   | /clean           | Unicode sanitize only            |
| POST   | /rewrite         | Full clean → rewrite → validate  |
| POST   | /upload-rewrite  | File upload + full pipeline      |

## Run

```bash
cd backend
pip install -r requirements.txt
export GROQ_API_KEY=your_key
PYTHONPATH=. uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000/docs

## Still pending for full product MVP
- Next.js dual-view UI
- Auth + billing (Supabase + Dodo Payments)
- Redis-backed rate limiting + IP fingerprint
- Self-hosted vLLM path
- Docker Compose
