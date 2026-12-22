import { h, mount, toast } from '../lib/dom.js';
import { api } from '../lib/api.js';
import { fmtDateTime, fmtShortDay } from '../lib/format.js';
import { panel, button, skeleton, stateBlock, apiErrorState } from '../components/ui.js';

const POLL_MS = 3000;

// Same rules as the backend (app/models/appointment_request.py). The server decides; this only hides buttons.
const TRANSITIONS = { PENDING: ['CONFIRMED', 'REJECTED', 'CANCELLED'], CONFIRMED: ['CANCELLED'] };
const STATUS = {
  PENDING: { cls: 'pending', label: 'Pending' },
  CONFIRMED: { cls: 'confirmed', label: 'Confirmed' },
  REJECTED: { cls: 'rejected', label: 'Rejected' },
  CANCELLED: { cls: 'cancelled', label: 'Cancelled' },
};
// Every change asks first. None of them notifies the patient, and the text says so.
const ACTIONS = {
  CONFIRMED: { label: 'Confirm', variant: 'primary', ask: 'Mark as confirmed? This only changes the status here. The patient is not notified, so call them to confirm.', yes: 'Yes, confirm' },
  REJECTED: { label: 'Reject', variant: 'danger', ask: 'Reject this request? The patient is not notified.', yes: 'Yes, reject' },
  CANCELLED: { label: 'Cancel', variant: 'danger', ask: 'Cancel this request? The patient is not notified.', yes: 'Yes, cancel' },
};

// Buttons for a row. The server also blocks Confirm once the time has passed (slot_passed).
const allowedFor = (r) => (TRANSITIONS[r.status] || []).filter((s) => !(s === 'CONFIRMED' && r.slot_passed));

function fmtClock(t) {
  if (!t) return '—';
  const [hh, mm] = t.split(':');
  const hour = Number(hh);
  return `${hour % 12 || 12}:${mm} ${hour >= 12 ? 'PM' : 'AM'}`;
}

const statusBadge = (s) => {
  const known = STATUS[s];
  return known ? h('span', { class: `badge ${known.cls}` }, known.label) : h('span', { class: 'badge neutral' }, s || '—');
};

export function mountRequests(container) {
  const results = h('div');
  let timer = null, ctl = null, busy = false, dead = false, lastSig = null, showingError = false;
  let items = [];
  let asking = null;            // { id, status }: the row waiting for "Yes"
  const saving = new Set();     // ids with a change in flight
  const rowErrors = new Map();  // id -> message
  let changeSeq = 0;            // bumps when a change starts or ends; a poll that straddles one is discarded

  mount(container,
    h('div', { class: 'page-head' }, h('div', null,
      h('h1', null, 'Appointment requests'),
      h('p', null, 'Requests taken by Sarah. Staff check availability, then confirm or reject. Changing a status here does not notify the patient.'))),
    panel({ class: 'flush' }, results));
  showLoading();

  function showLoading() {
    mount(results, h('div', { style: { padding: '20px', display: 'grid', gap: '16px' } }, ...Array.from({ length: 4 }, () => skeleton('100%', 20))));
  }

  async function load() {
    if (busy || dead) return; // never two requests at once
    busy = true; ctl = new AbortController();
    const seq = changeSeq;
    try {
      const fetched = await api.listAppointmentRequests(ctl.signal);
      if (dead) return;
      // A change started or finished while this poll was in flight: its data may be older than
      // the change, so drop it. The next poll (or the change itself) refreshes the rows.
      if (seq !== changeSeq || saving.size) return;
      showingError = false;
      const sig = JSON.stringify(fetched);
      if (sig !== lastSig) { lastSig = sig; items = fetched; render(); } // untouched DOM when nothing changed
    } catch (err) {
      if (err.name === 'AbortError' || dead) return;
      if (lastSig === null && !showingError) { showingError = true; mount(results, apiErrorState(err, { endpoint: 'GET /appointment-requests/', onRetry: retry })); }
      // after a first success, a failed poll keeps the rows on screen and the next poll retries
    } finally { busy = false; schedule(); }
  }
  function retry() { showingError = false; lastSig = null; showLoading(); load(); }
  function schedule() { clearTimeout(timer); if (!dead && !document.hidden) timer = setTimeout(load, POLL_MS); }
  const onVisible = () => { if (!document.hidden && !busy && !dead) { clearTimeout(timer); load(); } };
  document.addEventListener('visibilitychange', onVisible);

  function ask(id, status) { asking = { id, status }; rowErrors.delete(id); render(); }
  function back() { asking = null; render(); }

  async function apply(id, status) {
    asking = null; rowErrors.delete(id);
    saving.add(id); changeSeq++;
    render();
    let failed = false;
    try {
      const updated = await api.updateAppointmentRequestStatus(id, status);
      if (dead) return;
      items = items.map((r) => (r.id === id ? { ...r, ...updated } : r));
      lastSig = JSON.stringify(items);
      toast(`Request #${id} marked ${STATUS[status].label.toLowerCase()}.`);
    } catch (err) {
      if (dead || err.kind === 'auth') return; // signed out: the app returns to the sign-in page
      failed = true;
      rowErrors.set(id, err.status === 409 ? `${err.message || 'Someone changed this request first.'} The list was refreshed.`
        : err.status === 404 ? 'This request no longer exists. The list was refreshed.'
        : (err.message || 'Could not save the change.'));
    } finally {
      saving.delete(id); changeSeq++;
      if (!dead) render();
    }
    if (failed && !dead) { lastSig = null; clearTimeout(timer); load(); } // pull the real state from the server
  }

  function actionsCell(r) {
    const next = allowedFor(r);
    const error = rowErrors.get(r.id);
    if (saving.has(r.id)) return h('span', { class: 'row-saving', role: 'status' }, 'Saving…');
    if (asking && asking.id === r.id && next.includes(asking.status)) {
      const a = ACTIONS[asking.status];
      return h('div', { class: 'row-confirm', role: 'group', 'aria-label': a.label },
        h('p', null, a.ask),
        h('div', { class: 'row-actions' },
          button({ label: a.yes, variant: a.variant, size: 'sm', onClick: () => apply(r.id, asking.status) }),
          button({ label: 'Back', variant: 'ghost', size: 'sm', onClick: back })));
    }
    if (!next.length) return h('span', { class: 'row-none' }, error || '—');
    return h('div', null,
      h('div', { class: 'row-actions' }, ...next.map((s) =>
        button({ label: ACTIONS[s].label, variant: ACTIONS[s].variant, size: 'sm', onClick: () => ask(r.id, s) }))),
      error && h('p', { class: 'row-error', role: 'alert' }, error));
  }

  // Opens the call this request came from (transcript on the call details page).
  const viewCall = (r) => r.session_id
    ? h('a', { class: 'btn btn-sm btn-ghost row-call', href: `#/calls/${encodeURIComponent(r.session_id)}` }, 'View call')
    : null;

  function render() {
    // Forget a pending question if the row changed under it (another staff member acted).
    if (asking) {
      const row = items.find((r) => r.id === asking.id);
      if (!row || !allowedFor(row).includes(asking.status)) asking = null;
    }
    if (!items.length) {
      return mount(results, stateBlock({
        ic: 'calendar', title: 'No requests yet',
        body: 'Requests appear here as soon as Sarah saves one during a call.',
      }));
    }
    mount(results,
      h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
        h('thead', null, h('tr', null,
          ...['ID', 'Patient', 'Phone', 'Service', 'Doctor', 'Preferred date', 'Preferred time', 'Status', 'Received', 'Actions']
            .map((t) => h('th', null, t)))),
        h('tbody', null, ...items.map((r) =>
          h('tr', null,
            h('td', { 'data-label': 'ID' }, `#${r.id}`),
            h('td', { 'data-label': 'Patient' }, h('b', null, r.name)),
            h('td', { 'data-label': 'Phone' }, h('span', { class: 'mono' }, r.phone)),
            h('td', { 'data-label': 'Service' }, r.service),
            h('td', { 'data-label': 'Doctor' }, r.doctor ? r.doctor.replace(/^Doctor\s+/i, 'Dr. ') : 'Any doctor'),
            h('td', { 'data-label': 'Preferred date' }, fmtShortDay(r.preferred_date)),
            h('td', { 'data-label': 'Preferred time' }, fmtClock(r.preferred_time)),
            h('td', { 'data-label': 'Status' }, statusBadge(r.status),
              r.status === 'PENDING' && r.slot_passed && h('div', { class: 'row-passed' }, 'Time passed')),
            h('td', { 'data-label': 'Received' }, fmtDateTime(r.created_at)),
            h('td', { 'data-label': 'Actions' }, viewCall(r), actionsCell(r))))))));
  }

  load();
  return () => { dead = true; clearTimeout(timer); if (ctl) ctl.abort(); document.removeEventListener('visibilitychange', onVisible); };
}
