import { config } from './config.js';

// Backend timestamps: SQLite's func.now() is UTC and the API returns it WITHOUT an offset
// (e.g. "2026-11-21T07:30:12"). Strings that carry an offset (Z, +05:30) are parsed natively.
// Offset-less strings are read as UTC by building the instant from their components, with no
// string rewriting, then displayed in the clinic time zone (config.timeZone, Asia/Kolkata).
const TS = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d+))?)?)?\s*(Z|[+-]\d{2}:?\d{2})?$/i;
export function parseDate(value) {
  if (!value) return null;
  if (value instanceof Date) return isNaN(value) ? null : value;
  const s = String(value).trim(), m = TS.exec(s);
  let d;
  if (!m || m[8]) d = new Date(s);
  else d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +(m[4] || 0), +(m[5] || 0), +(m[6] || 0), Math.round(Number('0.' + (m[7] || '0')) * 1000)));
  return isNaN(d) ? null : d;
}
const tz = () => ({ timeZone: config.timeZone });
export const fmtDate = (v) => { const d = parseDate(v); return d ? d.toLocaleDateString('en-IN', { ...tz(), day: '2-digit', month: 'short', year: 'numeric' }) : '—'; };
export const fmtTime = (v) => { const d = parseDate(v); return d ? d.toLocaleTimeString('en-IN', { ...tz(), hour: '2-digit', minute: '2-digit', hour12: true }) : '—'; };
export const fmtDateTime = (v) => { const d = parseDate(v); return d ? `${fmtDate(d)}, ${fmtTime(d)}` : '—'; };
// Calendar dates ("2026-11-27") have no time zone: format the date itself, never shift it.
export function fmtShortDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
  return m ? new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).toLocaleDateString('en-IN', { timeZone: 'UTC', day: 'numeric', month: 'short' }) : (iso || '—');
}
export const fmtNum = (n) => (n == null ? '—' : Number(n).toLocaleString('en-IN'));
export const fmtDuration = (sec) => `${String(Math.floor(sec / 60)).padStart(2, '0')}:${String(Math.floor(sec % 60)).padStart(2, '0')}`;
// Session IDs share a long common prefix (SmallWebRTCConnection#0-…), so keep the distinctive tail.
export const shortId = (id) => (id && id.length > 16 ? `…${id.slice(-13)}` : id || '—');

export function greeting() {
  const h = Number(new Date().toLocaleString('en-US', { timeZone: config.timeZone, hour: 'numeric', hour12: false }));
  return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
}
