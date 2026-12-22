# Backend API used by the frontend

This started as a list of requirements for the backend. **Every endpoint below now exists**
(sections 2–4 were originally proposals and are kept as the contract). If a route is
missing on an older backend, the frontend shows a "needs a backend endpoint" state.

## 0. Resolved — voice transcripts are saved

Each finished user and Sarah turn is now written as it happens (`app/voice/bot.py`), and the
call is classified after it ends. One gap remains: the fixed greeting is spoken with a
`TTSSpeakFrame` and is not saved, so transcripts start with the caller's first turn.

## 1. Existing endpoints the frontend already uses

| Endpoint | Used by | Notes |
|---|---|---|
| `GET /health` | sidebar "Backend online/offline" pill | |
| `POST /api/offer` | Live page | WebRTC offer → `{sdp, type, pc_id}` (unchanged) |
| `PATCH /api/offer` | Live page | ICE candidates `{pc_id, candidates:[{candidate, sdp_mid, sdp_mline_index}]}` (unchanged) |
| `GET /chat/{session_id}/history` | Live transcript polling; Call Details fallback | `{session_id, messages:[{role, content}]}`. Returns **200 with `[]`** for unknown sessions. `session_id` for a voice call equals the WebRTC `pc_id`. |
| `GET /appointment-requests/` | Appointment Requests page | Returns appointment requests, newest first. |

### Appointment requests response

`GET /appointment-requests/` returns an array of appointment requests.

Example:

```json
[
  {
    "id": 1,
    "name": "Rahul Menon",
    "phone": "9876500001",
    "service": "Root canal treatment",
    "doctor": "Doctor Fathima Rahman",
    "preferred_date": "2026-12-05",
    "preferred_time": "10:00",
    "status": "PENDING",
    "created_at": "2026-12-03T09:30:00",
    "updated_at": null,
    "conversation_id": 12,
    "session_id": "pc-3f2a9c",
    "slot_passed": false
  }
]
```

Notes:
- `doctor` is a string or `null`, stored as the clinic config name (e.g. `Doctor Fathima Rahman`).
- Older requests without a doctor assignment may return `null`.
- The frontend shows `Doctor X` as `Dr. X`, and displays **Any doctor** when `doctor` is `null`, missing, or empty.
- New requests start as pending. A request is only confirmed after staff change it.
- `updated_at` is `null` until staff change the status.
- `slot_passed` is `true` when the preferred date and time (IST) have passed. Such a request cannot be confirmed (the PATCH returns 409); reject or cancel it instead.
- `conversation_id` / `session_id` identify the call the request was booked in (`null` if it was not booked during a call). The page links to `#/calls/{session_id}`.
- `status` is one of `PENDING`, `CONFIRMED`, `REJECTED`, `CANCELLED`. Only staff action moves a request out of `PENDING`.

### Change a request's status

`PATCH /appointment-requests/{id}` with body `{"status": "CONFIRMED"}`. Needs a login; with cookie auth it also needs the `X-Sarah-CSRF: 1` header.

Allowed: `PENDING` → `CONFIRMED` / `REJECTED` / `CANCELLED`, and `CONFIRMED` → `CANCELLED`.

| Status | Meaning |
|---|---|
| 200 | The updated item, same shape as one list entry. |
| 401 / 403 | Not signed in / missing CSRF header. |
| 404 | `Appointment request not found`. |
| 409 | The change is not allowed from the current status, someone changed it first, or (for `CONFIRMED` only) the request's time has passed or its doctor already has a confirmed request at the same date and time. The `detail` says which. |
| 422 | `status` is missing or not one of the four values. |

Changing a status does **not** notify the patient.

## 2. `GET /api/calls` — call history list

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

## 3. `GET /api/calls/{session_id}` — call detail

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

## 4. `GET /api/dashboard/summary?days=14`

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
