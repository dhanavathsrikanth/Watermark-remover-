# SansTrace MVP v0.3

Privacy-first text sanitization + statistical pattern reduction.

## Frontend pages

| Route | Description |
|-------|-------------|
| `/` | Main tool (Rewrite / Inspect / Clean + file upload) |
| `/pricing` | Free vs Pro, upgrade CTA |
| `/about` | Product philosophy & disclaimers |
| `/guides` | Guide index |
| `/guides/ai-watermarks` | Statistical watermarks explained |
| `/guides/invisible-unicode` | Invisible character guide |
| `/guides/clean-without-rewrite` | Deterministic cleaning guide |
| `/login` | Sign in / Sign up (demo auth) |
| `/account` | Profile, plan, upgrade, logout |
| `/history` | Past runs (localStorage) |

## UI features

- **Dark mode** – toggle in nav, persists, respects system preference
- **Auth** – client-side demo auth (localStorage); ready to swap for Supabase
- **Pro upgrade** – button on Pricing & Account (demo activation; wire Dodo Payments)
- **History** – saved after rewrites, viewable when signed in
- **Mobile** – responsive nav drawer, safe-area padding, touch-friendly controls
- **File upload** – .txt / .md / .docx / .pdf
- **Loading overlay** – context-aware messages

## Run

### Docker
```bash
cp .env.example .env   # set GROQ_API_KEY
docker compose up --build
```
- UI http://localhost:3000  
- API http://localhost:8000/docs  

### Manual
```bash
# Backend
cd backend && pip install -r requirements.txt
export GROQ_API_KEY=...
PYTHONPATH=. uvicorn app.main:app --reload --port 8000

# Frontend
cd frontend && npm install && npm run dev
```

## Production wiring (next)

1. **Auth** – replace `src/lib/auth.tsx` with Supabase Auth  
2. **Billing** – Dodo Payments checkout in `upgradeToPro()`  
3. **History** – move from localStorage to Supabase table  
4. **Rate limits** – enforce free vs Pro on the API using user JWT  

## Legal

Every API response includes the standard disclaimer. Do not claim guaranteed watermark removal.
