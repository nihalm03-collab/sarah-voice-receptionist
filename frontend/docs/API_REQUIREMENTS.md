# Backend API requirements (for the backend developer)

The frontend was built against the routes that **exist today**. Everything below marked
**PROPOSED** does not exist yet; the frontend calls it, receives a 404, and shows an
honest "needs a backend endpoint" state until it is built. No backend files were modified.

## 0. Blocking finding — voice transcripts aren't saved

`app/voice/bot.py` reads `conversation_manager.get_history(session_id)` after the call and
classifies it, but **nothing in the voice pipeline writes messages**. `add_message` is only
called from the text route (`app/agent/chat.py`). Consequences for a browser voice call:

- no rows in `messages` → empty transcript in *Call Details* and the *Live* page
- `user_messages` is empty → `classify_call` is skipped → `call_reason` stays `NULL`
- so every voice call will show as "Not classified"

Needed: persist each finished user turn (role `user`) and each finished Sarah turn
(role `assistant`) with `conversation_manager.add_message(session_id, role, content)` as they
happen (e.g. from a Pipecat frame processor/observer on the STT output and on the LLM/TTS
text). Persisting *during* the call also enables the live transcript (see §4).
Note the greeting is spoken via `TTSSpeakFrame`, so it also needs to be saved explicitly.

## 1. Existing endpoints the frontend already uses

| Endpoint | Used by | Notes |
|---|---|---|
| `GET /health` | sidebar "Backend online/offline" pill | |
| `POST /api/offer` | Live page | WebRTC offer → `{sdp, type, pc_id}` (unchanged) |
| `PATCH /api/offer` | Live page | ICE candidates `{pc_id, candidates:[{candidate, sdp_mid, sdp_mline_index}]}` (unchanged) |
| `GET /chat/{session_id}/history` | Live transcript polling; Call Details fallback | `{session_id, messages:[{role, content}]}`. Returns **200 with `[]`** for unknown sessions. `session_id` for a voice call equals the WebRTC `pc_id`. |

## 2. PROPOSED `GET /api/calls` — call history list

Query params (all optional): `q` (substring of session_id), `reason` (a category, or
`UNCLASSIFIED` for `call_reason IS NULL`), `date_from`, `date_to` (`YYYY-MM-DD`, inclusive, clinic
time zone Asia/Kolkata), `page` (default 1), `page_size` (default 15, max 100). Newest first.

```json
{
  "items": [
    {
      "session_id": "SmallWebRTCConnection#0-…",
      "created_at": "2026-11-21T07:30:12Z",
      "call_reason": "NEW_APPOINTMENT",
      "message_count": 8,
      "status": "classified"
    }
  ],
  "total": 74, "page": 1, "page_size": 15
}
```

- `call_reason`: one of `NEW_APPOINTMENT, EXISTING_APPOINTMENT, GENERAL_ENQUIRY, HUMAN_CALLBACK, TOOTH_PAIN_URGENT, EMERGENCY, OTHER`, or `null`.
- `status`: `"classified"` when `call_reason` is set, else `"unclassified"`. (The model has no call-status column; if you later add `in_progress | completed | failed`, the UI column can use it.)
- Send timestamps as ISO-8601 **with `Z`**. (SQLite `func.now()` is UTC; the frontend also tolerates offset-less strings and treats them as UTC.)

## 3. PROPOSED `GET /api/calls/{session_id}` — call detail

```json
{
  "session_id": "SmallWebRTCConnection#0-…",
  "created_at": "2026-11-21T07:30:12Z",
  "call_reason": "NEW_APPOINTMENT",
  "status": "classified",
  "messages": [
    { "id": 1, "role": "assistant", "content": "നമസ്കാരം! …", "created_at": "2026-11-21T07:30:13Z" },
    { "id": 2, "role": "user", "content": "…", "created_at": "2026-11-21T07:30:20Z" }
  ]
}
```

Unknown session → `404 {"detail": "Call not found"}`. **Important:** FastAPI's default for a
non-existent *route* is `{"detail": "Not Found"}`; the frontend uses the difference to tell
"endpoint not built" from "no such call", so please keep the message `"Call not found"`.
Session IDs contain `#`; the frontend URL-encodes them (`%23`), which FastAPI decodes.

## 4. PROPOSED `GET /api/dashboard/summary?days=14`

```json
{
  "totals": { "total_calls": 74, "today_calls": 4, "new_appointment": 24, "existing_appointment": 18, "urgent": 6 },
  "reason_distribution": [ { "reason": "NEW_APPOINTMENT", "count": 24 }, { "reason": "GENERAL_ENQUIRY", "count": 14 } ],
  "activity": [ { "date": "2026-11-08", "count": 4 }, { "date": "2026-11-09", "count": 4 } ],
  "recent_calls": [ { "session_id": "…", "created_at": "…", "call_reason": "…", "message_count": 8, "status": "classified" } ]
}
```

- `urgent` = `TOOTH_PAIN_URGENT` + `EMERGENCY`. `today_calls` = since local midnight in Asia/Kolkata.
- `activity` must contain **one entry per day for the last `days` days, zero-filled**, oldest first.
- `reason_distribution`: unclassified calls may be omitted or reported as `"reason": null`.
- `recent_calls`: latest 6, same shape as `/api/calls` items.

## 5. Same-origin serving / CORS

`app/main.py` has no `CORSMiddleware`. The frontend avoids needing one by being same-origin:

- **Development:** `node serve.mjs` serves the UI and proxies `/api`, `/chat`, `/health` to FastAPI.
- **Production option:** build is not needed (plain static files). In `main.py` add
  `app.mount("/app", StaticFiles(directory="frontend", html=True), name="frontend")` (after the
  routers). All asset URLs are relative and routing is hash-based, so it works under any prefix.
  The dev-only files `serve.mjs` and `docs/` should not be exposed.
- If the UI is ever hosted on another origin, add `CORSMiddleware` for it **and** set
  `window.SARAH_CONFIG.apiBase`.

## 6. Nice to have (not required)

- **Live transcript push:** the Live page polls `GET /chat/{pc_id}/history` every 1.5 s. A WebSocket/SSE (`/api/calls/{session_id}/events`) or an RTVI data-channel message per turn would remove polling.
- **WebRTC beyond localhost:** the page copies `test_call.html` and uses `iceServers: []`. For remote access, supply STUN/TURN via `window.SARAH_CONFIG.iceServers` and make sure the server side is configured to match.
- **Call duration / ended_at** on the conversation, to show call length.
- **Auth:** the dashboard exposes patient conversations. Before any non-local use, protect `/api/calls*`, `/chat/*` and `/patients*`.
