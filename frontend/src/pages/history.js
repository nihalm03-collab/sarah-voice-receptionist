import { h, mount, debounce } from '../lib/dom.js';
import { icon } from '../lib/icons.js';
import { api } from '../lib/api.js';
import { setDemo } from '../lib/mode.js';
import { config } from '../lib/config.js';
import { REASONS, REASON_KEYS } from '../lib/reasons.js';
import { fmtDate, fmtTime, shortId } from '../lib/format.js';
import { navigate, replaceQuery } from '../lib/router.js';
import { panel, button, skeleton, stateBlock, apiErrorState, reasonBadge, statusBadge, pager } from '../components/ui.js';

export function mountHistory(container, route) {
  let ctl = null;
  const f = {
    q: route.params.get('q') || '', reason: route.params.get('reason') || '',
    from: route.params.get('from') || '', to: route.params.get('to') || '', page: Number(route.params.get('page')) || 1,
  };

  const q = h('input', { class: 'input with-icon', type: 'search', placeholder: 'Search by session ID…', value: f.q, 'aria-label': 'Search by session ID' });
  const reason = h('select', { class: 'select', 'aria-label': 'Filter by call reason' },
    h('option', { value: '' }, 'All reasons'),
    ...REASON_KEYS.map((k) => h('option', { value: k }, REASONS[k].label)),
    h('option', { value: 'UNCLASSIFIED' }, 'Not classified'));
  reason.value = f.reason;
  const from = h('input', { class: 'input', type: 'date', value: f.from, 'aria-label': 'From date' });
  const to = h('input', { class: 'input', type: 'date', value: f.to, 'aria-label': 'To date' });
  const clearBtn = button({ label: 'Clear', variant: 'ghost', onClick: () => { Object.assign(f, { q: '', reason: '', from: '', to: '', page: 1 }); q.value = ''; reason.value = ''; from.value = ''; to.value = ''; load(); } });

  const results = h('div');
  const lab = (t, el) => h('div', null, h('label', { class: 'label' }, t), el);
  const toolbar = h('div', { class: 'toolbar' },
    h('div', { class: 'search' }, h('label', { class: 'label' }, 'Search'), h('div', { class: 'field' }, h('span', { class: 'ico' }, icon('search', 17)), q)),
    lab('Call reason', reason), lab('From', from), lab('To', to), clearBtn);

  mount(container,
    h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Call history'), h('p', null, 'Every conversation Sarah has handled. Select a call to read the full transcript.'))),
    panel({ class: 'flush' }, toolbar, results));

  const sync = () => { f.q = q.value.trim(); f.reason = reason.value; f.from = from.value; f.to = to.value; };
  q.addEventListener('input', debounce(() => { sync(); f.page = 1; load(); }, 300));
  [reason, from, to].forEach((el) => el.addEventListener('change', () => { sync(); f.page = 1; load(); }));

  function loading() {
    mount(results, h('div', { style: { padding: '20px', display: 'grid', gap: '16px' } }, ...Array.from({ length: 6 }, () => skeleton('100%', 20))));
  }

  async function load() {
    ctl?.abort(); ctl = new AbortController();
    replaceQuery('/calls', { q: f.q, reason: f.reason, from: f.from, to: f.to, page: f.page > 1 ? f.page : '' });
    loading();
    try {
      const res = await api.listCalls({ q: f.q, reason: f.reason, dateFrom: f.from, dateTo: f.to, page: f.page, pageSize: config.pageSize, signal: ctl.signal });
      render(res);
    } catch (err) {
      if (err.name === 'AbortError') return;
      mount(results, apiErrorState(err, { endpoint: 'GET /api/calls', onRetry: load, onDemo: () => setDemo(true) }));
    }
  }

  function render({ items, total, page, page_size }) {
    const filtered = f.q || f.reason || f.from || f.to;
    if (!items.length) {
      return mount(results, stateBlock({ ic: filtered ? 'search' : 'phone', title: filtered ? 'No calls match these filters' : 'No calls recorded yet',
        body: filtered ? 'Try a different search term, reason or date range.' : 'Calls appear here after someone talks to Sarah.',
        actions: filtered ? [button({ label: 'Clear filters', onClick: () => clearBtn.click() })] : [] }));
    }
    const go = (id) => navigate(`/calls/${encodeURIComponent(id)}`);
    mount(results,
      h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
        h('thead', null, h('tr', null, ...['Session ID', 'Date & time', 'Call reason', 'Status', 'Action'].map((t, i) => h('th', { class: i === 4 ? 'num' : '' }, t)))),
        h('tbody', null, ...items.map((c) =>
          h('tr', { tabindex: 0, onClick: () => go(c.session_id), onKeydown: (e) => { if (e.key === 'Enter') go(c.session_id); }, 'aria-label': `Open call ${c.session_id}` },
            h('td', { 'data-label': 'Session ID' }, h('span', { class: 'mono', title: c.session_id }, shortId(c.session_id))),
            h('td', { 'data-label': 'Date & time', class: 'cell-date' }, h('b', null, fmtDate(c.created_at)), h('span', null, fmtTime(c.created_at))),
            h('td', { 'data-label': 'Call reason' }, reasonBadge(c.call_reason)),
            h('td', { 'data-label': 'Status' }, statusBadge(c.status)),
            h('td', { 'data-label': 'Action', class: 'num' }, h('a', { class: 'btn btn-sm', href: `#/calls/${encodeURIComponent(c.session_id)}`, onClick: (e) => e.stopPropagation() }, 'View', icon('arrowRight', 15)))))))),
      pager({ page, pageSize: page_size, total, onPage: (p) => { f.page = p; load(); } }));
  }

  load();
  return () => ctl?.abort();
}
