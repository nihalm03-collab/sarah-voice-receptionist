# Sarah — staff dashboard (frontend)

A dependency-free web dashboard for **Sarah, the AI receptionist of SmileCare Dental Clinic**.
Plain ES modules + CSS: **no build step, no `npm install`**, nothing to break when a toolchain changes.

Pages: **Dashboard**, **Live Assistant** (talk to Sarah in the browser), **Call History**
(search / filter / paginate), **Call Details** (full transcript).

## Run it

```bash
# 1. start the backend as usual (from the repo root)
uvicorn app.main:app --reload            # http://127.0.0.1:8000

# 2. start the frontend (Node 18+)
cd frontend
node serve.mjs                           # http://localhost:5173
#   BACKEND_URL=http://127.0.0.1:8000 PORT=5173 node serve.mjs   ← defaults
```

Open <http://localhost:5173>. Use `localhost` (a secure context) so the browser allows the microphone.
The dev server proxies `/api`, `/chat`, `/health` to FastAPI, so there is no CORS to configure.

### Demo data

Dashboard / History / Details need endpoints the backend doesn't have yet
([docs/API_REQUIREMENTS.md](docs/API_REQUIREMENTS.md)). Until then they show a "needs a backend endpoint"
state with a **Preview with demo data** button (or open `/?demo=1`; `/?demo=0` turns it off).
Demo mode shows a permanent banner, uses invented data from `src/mocks/` only, and never affects the Live page.

## What is integrated

| Backend endpoint | Status |
|---|---|
| `POST/PATCH /api/offer` (WebRTC signalling) | ✅ reused unchanged, ported from `app/static/test_call.html` |
| `GET /chat/{session_id}/history` | ✅ live transcript polling; Call Details fallback |
| `GET /health` | ✅ backend status pill |
| `GET /api/calls`, `GET /api/calls/{id}`, `GET /api/dashboard/summary` | ⛔ **missing** — contract in `docs/API_REQUIREMENTS.md` |

Also read §0 of that document: **the voice pipeline doesn't currently save transcripts**, so real voice
calls will show empty transcripts and no call reason until the backend persists turns.

## Structure

```
frontend/
  index.html            shell + aurora backdrop markup
  serve.mjs             zero-dep dev server + backend proxy
  src/
    main.js             routes
    lib/                api.js (only place that calls the backend) · router · config · format · reasons · icons · dom
    voice/sarahCall.js  WebRTC client (same signalling flow as test_call.html) + audio level meters
    components/         shell · ui (badge, stat card, states, pager…) · charts (SVG) · transcript
    pages/              dashboard · live · history · details
    mocks/demoApi.js    clearly-labelled sample data (demo mode only)
    styles/             tokens · base · aurora · layout · components · pages
  docs/API_REQUIREMENTS.md
```

## Design system

Sampled from the brand image: a near-black indigo void with one luminous column that runs cream → pink →
magenta → violet and swells magenta at the lower right. `styles/aurora.css` recreates that geometry with
slowly drifting blurred blobs (frozen under `prefers-reduced-motion`); all UI sits on translucent glass panels
so the colour flow shows through but text stays readable. Sarah's orb on the Live page reuses the same
cream/magenta/violet field and reacts to who is speaking. Tokens live in `styles/tokens.css`; call-reason
labels/colours in `lib/reasons.js` (the UI never shows raw enum values).

## Configuration

Set before the app loads: `<script>window.SARAH_CONFIG = { apiBase, timeZone, iceServers }</script>`.
Defaults: same origin, `Asia/Kolkata`, no ICE servers (same as `test_call.html`).

## Notes

- Transcript text is inserted as text nodes (never `innerHTML`), so caller speech can't inject markup.
- Dates: offset-less timestamps from SQLite are treated as UTC and shown in IST.
- Hash routing (`#/calls/<id>`), so the app works under any URL prefix.
- No secrets: the frontend never reads `.env` or the database.
