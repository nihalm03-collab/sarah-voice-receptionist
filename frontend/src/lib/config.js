// Runtime configuration. Override before the app loads with
//   <script>window.SARAH_CONFIG = { apiBase: "http://127.0.0.1:8000" }</script>
// By default the frontend is same-origin with the backend (served by the dev proxy
// or mounted by FastAPI), which avoids CORS — the backend has no CORS middleware.
const user = window.SARAH_CONFIG || {};

export const config = {
  apiBase: user.apiBase ?? '',
  clinic: { name: 'SmileCare Dental Clinic', city: 'Kochi, Kerala' },
  timeZone: user.timeZone ?? 'Asia/Kolkata',
  // Same as app/static/test_call.html: no ICE servers (fine on localhost / same LAN).
  // Add e.g. [{ urls: 'stun:stun.l.google.com:19302' }] when Sarah is reached over the internet.
  iceServers: user.iceServers ?? [],
  pageSize: 15,
  liveTranscriptPollMs: 1500,
};
