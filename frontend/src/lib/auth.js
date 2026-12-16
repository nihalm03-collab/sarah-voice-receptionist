// Session helpers. The session itself is an httpOnly cookie that JavaScript cannot read,
// so this module only asks the backend who is signed in.
import { config } from './config.js';
import { isDemo } from './mode.js';

// Sent on every state-changing request. A page on another site cannot add it.
export const CSRF_HEADER = { 'X-Sarah-CSRF': '1' };

let current = null;
const listeners = new Set();

export const currentUser = () => current;
export const onAuthChange = (fn) => { listeners.add(fn); return () => listeners.delete(fn); };

function setUser(user) {
  current = user;
  listeners.forEach((fn) => fn(user));
}

// Returns { user, offline }. user is null when nobody is signed in.
export async function loadSession() {
  if (isDemo()) {
    setUser({ email: 'demo@sarah.local', role: 'demo', auth_enabled: false, demo: true });
    return { user: current, offline: false };
  }
  try {
    const res = await fetch(config.apiBase + '/api/auth/me', { credentials: 'same-origin' });
    if (res.ok) {
      setUser(await res.json());
      return { user: current, offline: false };
    }
    setUser(null);
    return { user: null, offline: false };
  } catch {
    setUser(null);
    return { user: null, offline: true };
  }
}

export async function login(email, password) {
  let res;
  try {
    res = await fetch(config.apiBase + '/api/auth/login', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', ...CSRF_HEADER },
      body: JSON.stringify({ email, password }),
    });
  } catch {
    throw new Error('Could not reach the Sarah backend.');
  }
  if (res.status === 401) throw new Error('Incorrect email or password.');
  if (res.status === 429) throw new Error('Too many attempts. Please wait 15 minutes and try again.');
  if (!res.ok) throw new Error('Sign-in failed. Please try again.');
  return loadSession();
}

export async function logout() {
  try {
    await fetch(config.apiBase + '/api/auth/logout', {
      method: 'POST', credentials: 'same-origin', headers: CSRF_HEADER,
    });
  } catch { /* the cookie may stay until it expires, but the UI still signs out */ }
  setUser(null);
}

// Called when any request answers 401: the session ended.
export function notifySignedOut() {
  if (!isDemo()) setUser(null);
}