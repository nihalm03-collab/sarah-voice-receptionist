// API layer — the only place that talks to the backend.
//
// Backend endpoints used (all need a login; see docs/API_REQUIREMENTS.md):
//   GET    /health
//   GET    /chat/{session_id}/history        -> { session_id, messages: [{role, content}] }
//   DELETE /chat/{session_id}
//   POST   /api/offer   PATCH /api/offer     (WebRTC signalling — see voice/sarahCall.js)
//   GET    /api/dashboard/summary   GET /api/calls   GET /api/calls/{session_id}
//   GET    /appointment-requests/   PATCH /appointment-requests/{id}
// If a route is missing (an older backend), calls raise ApiError{kind:'missing'} and the
// UI says so. Demo data is only used when the user explicitly enables it.

import { CSRF_HEADER, notifySignedOut } from './auth.js';
import { config } from './config.js';
import { isDemo } from './mode.js';

export class ApiError extends Error {
  constructor(kind, message, status) { super(message); this.kind = kind; this.status = status; }
}
// kind: 'network' (backend unreachable) | 'missing' (route not on this backend) | 'notfound' | 'server'

async function request(path, { method = 'GET', params, body, signal } = {}) {
  const qs = params ? '?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)) : '';
  const headers = {};
  if (body) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') Object.assign(headers, CSRF_HEADER);
  let res;
  try {
    res = await fetch(config.apiBase + path + qs, {
      method, signal, headers,
      credentials: 'same-origin',
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    throw new ApiError('network', 'Could not reach the Sarah backend.', 0);
  }
  if (res.ok) return res.json();
  if (res.status === 401) {
    notifySignedOut(); // the session ended: the app returns to the sign-in page
    throw new ApiError('auth', 'Your session has expired. Please sign in again.', 401);
  }
  let detail = '';
  try { detail = (await res.json()).detail || ''; } catch { /* non-JSON error body */ }
  if (res.status === 502 || res.status === 503 || res.status === 504) throw new ApiError('network', detail || 'Backend unavailable.', res.status);
  // FastAPI answers {"detail":"Not Found"} for a route that does not exist.
  // A missing record answers a *specific* message (e.g. "Call not found"), so it is told apart from a missing route.
  if (res.status === 404 && (detail === 'Not Found' || detail === '')) throw new ApiError('missing', 'Endpoint not available yet.', 404);
  if (res.status === 405) throw new ApiError('missing', 'Endpoint not available yet.', 405);
  if (res.status === 404) throw new ApiError('notfound', detail, 404);
  if (res.status === 403) throw new ApiError('forbidden', detail || 'Not allowed.', 403);
  throw new ApiError('server', detail || `Request failed (${res.status}).`, res.status);
}

const real = {
  health: (signal) => request('/health', { signal }),
  // Existing endpoint. Returns {session_id, messages:[{role,content}]}; 200 with [] for unknown sessions.
  getHistory: (sessionId, signal) => request(`/chat/${encodeURIComponent(sessionId)}/history`, { signal }),
  // Calls and dashboard:
  getDashboard: (opts = {}) => request('/api/dashboard/summary', { params: { days: opts.days ?? 14 }, signal: opts.signal }),
  listCalls: ({ q, reason, dateFrom, dateTo, page = 1, pageSize = config.pageSize, signal } = {}) =>
    request('/api/calls', { params: { q, reason, date_from: dateFrom, date_to: dateTo, page, page_size: pageSize }, signal }),
  getCall: (sessionId, signal) => request(`/api/calls/${encodeURIComponent(sessionId)}`, { signal }),
  listAppointmentRequests: (signal) => request('/appointment-requests/', { signal }),
  // Change a request's status. CSRF header is added by request() for non-GET calls.
  updateAppointmentRequestStatus: (id, status, signal) =>
    request(`/appointment-requests/${encodeURIComponent(id)}`, { method: 'PATCH', body: { status }, signal }),
};

let demo = null;
async function demoApi() { return (demo ??= (await import('../mocks/demoApi.js')).demoApi); }

// Facade: same method names whichever source is active.
export const api = new Proxy(real, {
  get(target, name) {
    return async (...args) => {
      if (isDemo() && name !== 'health') {
        const d = await demoApi();
        if (d[name]) return d[name](...args);
      }
      return target[name](...args);
    };
  },
});

// Always-real client (never swapped for demo data). The Live page uses this so a real call
// is never mixed up with sample data.
export const realApi = real;
