import { h, mount } from '../lib/dom.js';
import { icon } from '../lib/icons.js';
import { api } from '../lib/api.js';
import { fmtNum, fmtDate, fmtTime, shortId, greeting } from '../lib/format.js';
import { panel, panelHead, button, skeleton, stateBlock, apiErrorState, reasonBadge } from '../components/ui.js';
import { activityChart, distribution } from '../components/charts.js';
import { Str, loop } from '../voice/string.js';

// Call statistics only (GET /api/dashboard/summary, see docs/API_REQUIREMENTS.md).
// Appointment requests live on their own page and are never mixed in here.
const STATS = (t) => [
  ['Total calls', t.total_calls, 'All time'], ['Today’s calls', t.today_calls, 'Since midnight (IST)'],
  ['New enquiries', t.new_appointment, 'New appointment requests'], ['Existing enquiries', t.existing_appointment, 'Changes & status checks'],
  ['Urgent calls', t.urgent, 'Urgent pain + emergency'],
];

export function mountDashboard(container) {
  const ctl = new AbortController();
  let dead = false;
  const canvas = h('canvas', { class: 'hero-string' });
  const str = new Str(canvas, 0.22, '192,138,46');
  const body = h('div');
  mount(container,
    h('div', { class: 'hero' }, h('div', null, h('h1', null, `${greeting()}, SmileCare`), h('p', null, 'A quick read on how Sarah is handling your calls.')),
      h('div', { class: 'hero-actions' }, button({ label: 'Refresh', icon: 'refresh', onClick: load }), h('a', { class: 'btn btn-primary', href: '#/live' }, icon('mic', 17), 'Talk to Sarah'))),
    canvas, h('div', { class: 'hint' }, 'Try plucking the line'), body);

  let prev = null;
  canvas.addEventListener('pointermove', (e) => { const b = canvas.getBoundingClientRect(), u = (e.clientX - b.left) / b.width, dy = e.clientY - b.top - str.y(u); if (prev !== null && Math.sign(dy) !== Math.sign(prev) && Math.abs(dy) < 70) str.pluck(u, Math.min(26, 6 + Math.abs(e.movementY) * 1.4)); prev = dy; });
  canvas.addEventListener('pointerdown', (e) => { const b = canvas.getBoundingClientRect(), u = (e.clientX - b.left) / b.width; if (Math.abs(e.clientY - b.top - str.y(u)) < 60) str.pluck(u, 20); });
  canvas.addEventListener('pointerleave', () => { prev = null; });
  const onResize = () => str.size();
  addEventListener('resize', onResize); requestAnimationFrame(onResize);
  const stop = loop((dt) => { str.step(dt); str.draw(); });

  function loading() {
    mount(body,
      h('div', { class: 'stats' }, ...Array.from({ length: 5 }, () => h('div', null, skeleton('50%', 14), skeleton('40%', 30), skeleton('60%', 12)))),
      h('div', { class: 'grid grid-2-1 mt' }, panel({}, skeleton('30%', 18), h('div', { style: { height: '14px' } }), skeleton('100%', 190)), panel({}, skeleton('40%', 18), h('div', { style: { height: '14px' } }), skeleton('100%', 190))));
  }

  async function load() {
    loading();
    try {
      const d = await api.getDashboard({ days: 14, signal: ctl.signal });
      if (!dead) render(d);
    } catch (err) {
      if (err.name === 'AbortError' || dead) return;
      mount(body, panel({}, apiErrorState(err, { endpoint: 'GET /api/dashboard/summary', onRetry: load })));
    }
  }

  function render(d) {
    const t = d.totals || {}, recent = d.recent_calls || [];
    if (!t.total_calls && !recent.length) {
      return mount(body, panel({}, stateBlock({ ic: 'phone', title: 'No calls yet', body: 'Call statistics appear here after Sarah has handled her first call.' })));
    }
    mount(body,
      h('div', { class: 'stats' }, ...STATS(t).map(([l, v, n]) => h('div', null, h('span', null, l), h('b', null, fmtNum(v)), h('small', null, n)))),
      h('div', { class: 'grid grid-2-1 mt' },
        panel({}, panelHead('Call activity', 'Calls per day, last 14 days'), activityChart(d.activity || [])),
        panel({}, panelHead('Why people call', 'Call reason distribution'), (d.reason_distribution || []).length ? distribution(d.reason_distribution) : stateBlock({ title: 'No classified calls yet' }))),
      panel({ class: 'flush mt' },
        panelHead('Recent calls', 'Latest conversations with Sarah', h('a', { class: 'btn btn-sm btn-ghost', href: '#/calls' }, 'View all', icon('arrowRight', 15))),
        recent.length
          ? h('div', { class: 'recent', style: { marginTop: '12px' } }, ...recent.map((c) =>
              h('a', { href: `#/calls/${encodeURIComponent(c.session_id)}` },
                h('span', { class: 'sid mono', title: c.session_id }, shortId(c.session_id)),
                h('span', { class: 'when' }, `${fmtDate(c.created_at)} · ${fmtTime(c.created_at)}`), reasonBadge(c.call_reason))))
          : stateBlock({ ic: 'phone', title: 'No recent calls' })));
  }

  load();
  return () => { dead = true; ctl.abort(); stop(); removeEventListener('resize', onResize); };
}
