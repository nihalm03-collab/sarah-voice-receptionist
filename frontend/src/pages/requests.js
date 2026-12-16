import { h, mount } from '../lib/dom.js';
import { api } from '../lib/api.js';
import { fmtDateTime, fmtShortDay } from '../lib/format.js';
import { panel, skeleton, stateBlock, apiErrorState } from '../components/ui.js';

const POLL_MS = 3000;

function fmtClock(t) {
  if (!t) return '—';
  const [hh, mm] = t.split(':');
  const hour = Number(hh);
  return `${hour % 12 || 12}:${mm} ${hour >= 12 ? 'PM' : 'AM'}`;
}

const statusBadge = (s) =>
  s === 'PENDING'
    ? h('span', { class: 'badge pending' }, 'Pending')
    : h('span', { class: 'badge neutral' }, s || '—');

export function mountRequests(container) {
  const results = h('div');
  let timer = null, ctl = null, busy = false, dead = false, lastSig = null, showingError = false;

  mount(container,
    h('div', { class: 'page-head' }, h('div', null,
      h('h1', null, 'Appointment requests'),
      h('p', null, 'Requests taken by Sarah. Clinic staff confirm availability. Nothing here is a confirmed booking.'))),
    panel({ class: 'flush' }, results));
  showLoading();

  function showLoading() {
    mount(results, h('div', { style: { padding: '20px', display: 'grid', gap: '16px' } }, ...Array.from({ length: 4 }, () => skeleton('100%', 20))));
  }

  async function load() {
    if (busy || dead) return; // never two requests at once
    busy = true; ctl = new AbortController();
    try {
      const items = await api.listAppointmentRequests(ctl.signal);
      if (dead) return;
      showingError = false;
      const sig = JSON.stringify(items);
      if (sig !== lastSig) { lastSig = sig; render(items); } // untouched DOM when nothing changed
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

  function render(items) {
    if (!items.length) {
      return mount(results, stateBlock({
        ic: 'calendar', title: 'No requests yet',
        body: 'Requests appear here as soon as Sarah saves one during a call.',
      }));
    }
    mount(results,
      h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
        h('thead', null, h('tr', null,
          ...['ID', 'Patient', 'Phone', 'Service', 'Preferred date', 'Preferred time', 'Status', 'Received']
            .map((t) => h('th', null, t)))),
        h('tbody', null, ...items.map((r) =>
          h('tr', null,
            h('td', { 'data-label': 'ID' }, `#${r.id}`),
            h('td', { 'data-label': 'Patient' }, h('b', null, r.name)),
            h('td', { 'data-label': 'Phone' }, h('span', { class: 'mono' }, r.phone)),
            h('td', { 'data-label': 'Service' }, r.service),
            h('td', { 'data-label': 'Preferred date' }, fmtShortDay(r.preferred_date)),
            h('td', { 'data-label': 'Preferred time' }, fmtClock(r.preferred_time)),
            h('td', { 'data-label': 'Status' }, statusBadge(r.status)),
            h('td', { 'data-label': 'Received' }, fmtDateTime(r.created_at))))))));
  }

  load();
  return () => { dead = true; clearTimeout(timer); if (ctl) ctl.abort(); document.removeEventListener('visibilitychange', onVisible); };
}
