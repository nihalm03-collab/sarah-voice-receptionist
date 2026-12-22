# Sarah: AI Voice Receptionist for Dental Clinics

A real-time, browser-based voice receptionist that speaks **Malayalam and English**. Callers talk to
Sarah through the browser (WebRTC). She answers questions about a clinic, collects appointment
requests, and records every call so staff can review transcripts in a dashboard.

**Core design rule: the assistant suggests, the backend records.** An appointment request is saved
with status `PENDING`; staff confirm availability separately. Sarah never tells a caller that a request is a confirmed booking.

> Portfolio project built with sample clinic data (SmileCare Dental Clinic, Kochi). It is not a certified medical product.

## Demo

<!-- TODO(nihal): add a 60-90 second video or GIF: one Malayalam call, one English call, one mixed call -->
_Demo video coming soon._

## How it works

```mermaid
flowchart LR
    B[Browser mic and speaker] -- WebRTC --> API[FastAPI /offer]
    API --> P[Pipecat pipeline]
    P --> VAD[Silero VAD]
    VAD --> STT[Sarvam streaming STT]
    STT --> LLM[Sarvam LLM + tools]
    LLM --> TTS[Sarvam or Cartesia TTS]
    TTS -- audio --> B
    LLM -- tool calls --> DB[(SQLite via SQLAlchemy)]
    DB --> DASH[Staff dashboard]
```

- **Voice pipeline:** [Pipecat](https://github.com/pipecat-ai/pipecat) with Silero voice-activity detection, Sarvam real-time speech-to-text, a Sarvam LLM, and text-to-speech from Sarvam or Cartesia (set with `TTS_PROVIDER`).
- **Tools the LLM can call:** create an appointment request, check collected details, end the call. Tool results come from the backend; the model is told never to claim an action succeeded unless a tool confirms it.
- **Languages:** replies follow the caller's latest language (English, Malayalam, or mixed Malayalam/English). A language hint is added to the LLM instruction when the caller's language changes.
- **Persistence:** every call, message and appointment request is stored (SQLAlchemy, SQLite by default).
- **Request workflow:** staff can confirm, reject or cancel a request. A past time slot, or a second confirmation for the same doctor and time, is refused. Changing a status does not notify the patient.
- **Staff dashboard:** dependency-free ES-module frontend with dashboard, live assistant, call history and call details. See [`frontend/README.md`](frontend/README.md).

## Security and abuse controls

- Staff login with Argon2 password hashing (via pwdlib) and JWT stored in an `HttpOnly` cookie (`SameSite=Lax`).
- CSRF header check on state-changing requests.
- Login throttling after 5 failed attempts.
- Call limits: concurrent calls, maximum call length, idle timeout, and calls per hour per user (all configurable by environment variable).
- The app's own logs are designed to leave out caller speech, names and phone numbers. Third-party library and server crash logs may still contain caller details, so treat all logs as private. `LOG_LEVEL=DEBUG` does log caller speech, so use it only for local debugging.
- The app refuses to start with login enabled if `JWT_SECRET_KEY` is shorter than 32 characters.

## Quick start

Requirements: Python 3.12+, Sarvam API key. A Cartesia key is only needed if `TTS_PROVIDER=cartesia`.

```bash
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt -c constraints.txt

cp .env.example .env                 # then fill in the values (never commit .env)
python -m scripts.create_user        # create a staff login (12+ character password)

uvicorn app.main:app --reload --port 8000
```

- API docs: <http://127.0.0.1:8000/docs>
- Dashboard and **Live Assistant** (talk to Sarah in the browser): run `node serve.mjs` inside `frontend/` (Node 18+), then open <http://localhost:5173> and sign in with the user you created. Use `localhost` so the browser allows the microphone.

Run from the repository root so the relative SQLite and static paths resolve. Use a single Uvicorn worker, because WebRTC call state is held in memory.

Upgrading an existing database? Back it up, then run `python -m scripts.add_status_columns` and `python -m scripts.add_conversation_link` once. New databases do not need this.

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `SARVAM_API_KEY` | Speech-to-text, LLM and (optionally) TTS | required |
| `JWT_SECRET_KEY` | Signs login tokens, 32+ characters | required when `AUTH_ENABLED=true` |
| `AUTH_ENABLED` | Staff login; set to `false` only for local development | `true` |
| `ENVIRONMENT` | `development` or `production` | `development` |
| `TTS_PROVIDER` | `sarvam` or `cartesia` | `sarvam` |
| `CARTESIA_API_KEY`, `CARTESIA_VOICE_ID` | Only for Cartesia TTS | none |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING` or `ERROR`; `DEBUG` logs caller speech | `INFO` |
| `MAX_CONCURRENT_CALLS` | Simultaneous calls | 5 |
| `MAX_CALL_SECONDS` | Hard cap per call | 600 |
| `IDLE_TIMEOUT_SECONDS` | Silence before the call ends | 90 |
| `MAX_CALLS_PER_HOUR_PER_USER` | Rate limit per staff user | 30 |

## Tests

CI runs the self-contained tests (214 tests, in-memory database, no network). To run them yourself, first run `pip install -r requirements-dev.txt -c constraints.txt`, then:

```bash
SARVAM_API_KEY=dummy JWT_SECRET_KEY=test-only-secret-not-used-anywhere-else ENVIRONMENT=development \
  python -m pytest tests/test_doctors.py tests/test_limits.py tests/test_validation.py \
  tests/test_patient_name.py tests/test_appointment_rollback.py tests/test_offer_limits.py \
  tests/test_appointment_status.py tests/test_request_conversation_link.py tests/test_confirm_past_slots.py \
  tests/test_log_redaction.py tests/test_offer_ownership.py tests/test_foreign_keys.py \
  tests/test_transcript_writer.py tests/test_bot_persistence.py tests/test_provider_failure.py \
  tests/test_duplicate_requests.py tests/test_double_booking.py tests/test_latency_log.py \
  tests/test_check_details.py tests/test_prompt_rules.py
```

Some older files in `tests/` are scripts or integration tests that need an initialised database or a live Sarvam key. **Do not run a bare `pytest`**: it would execute those too.

## Results

<!-- TODO(nihal): measure and fill in. Do not publish numbers you have not measured. -->

| Metric | Value | How measured |
| --- | --- | --- |
| End-of-speech to first audio (median, p95) | TODO | TODO: number of calls, language, TTS provider |
| Speech-to-text accuracy, Malayalam / English | TODO | TODO: sample size and method |

## Limitations

- Safety rules (no diagnosis, emergency redirection, no invented facts) are enforced by the prompt, not by server-side checks.
- Tested locally with browser audio; not deployed under real call volume.
- Single-process WebRTC state, so it does not scale horizontally as written.
- SQLite is for development; a production deployment would use a managed database.
- Login throttling is kept in memory and resets when the server restarts.
- Clinic facts are sample data in `app/agent/clinic_config.py`.

## How this was built

I designed Sarah and made the product and architecture decisions. I built it with substantial AI assistance: ChatGPT for guidance on the backend and voice pipeline, and Claude Code for implementation, tests, documentation and CI.

## License

MIT. See [LICENSE](LICENSE).
