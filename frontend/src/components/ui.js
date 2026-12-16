import { h } from '../lib/dom.js';
import { icon } from '../lib/icons.js';
import { reasonLabel, reasonColor } from '../lib/reasons.js';

export const panel = (props, ...kids) => h('section', { ...props, class: `panel ${props?.class || ''}` }, ...kids);
export const panelHead = (title, subtitle, right) =>
  h('div', { class: 'panel-head' }, h('div', null, h('h2', null, title), subtitle && h('p', null, subtitle)), right);

export function button({ label, icon: ic, variant = '', size = '', onClick, title, disabled, id, type = 'button' }) {
  return h('button', {
    id, type, title, disabled, onClick,
    class: `btn ${variant ? 'btn-' + variant : ''} ${size ? 'btn-' + size : ''} ${!label ? 'icon-btn' : ''}`,
    'aria-label': !label ? title : null,
  }, ic && icon(ic, 17), label);
}

export const reasonBadge = (key) => h('span', { class: 'badge', style: { '--c': reasonColor(key) } }, reasonLabel(key));
export const statusBadge = (status) =>
  status === 'classified' ? h('span', { class: 'badge', style: { '--c': '#5fe3b0' } }, 'Classified')
  : status === 'unclassified' ? h('span', { class: 'badge neutral' }, 'Unclassified')
  : h('span', { class: 'badge neutral plain' }, '—');

export function statCard({ label, value, note, ic, color }) {
  return h('article', { class: 'panel stat', style: { '--c': color } },
    h('div', { class: 'stat-top' }, label, h('span', { class: 'stat-ico' }, icon(ic, 18))),
    h('div', { class: 'stat-value' }, value),
    note && h('div', { class: 'stat-note' }, note));
}

export const skeleton = (w = '100%', hgt = 16) => h('div', { class: 'skel', style: { width: w, height: hgt + 'px' } });

export function stateBlock({ kind = '', ic = 'info', title, body, actions = [] }) {
  return h('div', { class: `state ${kind}`, role: kind === 'error' ? 'alert' : 'status' },
    h('div', { class: 'state-ico' }, icon(ic, 24)),
    h('h3', null, title),
    body && h('p', null, body),
    actions.length ? h('div', { class: 'row' }, ...actions) : null);
}

// Turns an ApiError into a helpful state. `endpoint` names the proposed route when missing.
export function apiErrorState(err, { endpoint, onRetry, onDemo } = {}) {
  const retry = onRetry && button({ label: 'Try again', icon: 'refresh', onClick: onRetry });
  const demo = onDemo && button({ label: 'Preview with demo data', icon: 'sparkle', variant: 'primary', onClick: onDemo });
  if (err.kind === 'missing') {
    return stateBlock({
      kind: 'warn', ic: 'plug', title: 'This data needs a backend endpoint',
      body: h('span', null, 'The backend does not expose ', h('code', null, endpoint), ' yet. Its contract is documented in ', h('code', null, 'frontend/docs/API_REQUIREMENTS.md'), '.'),
      actions: [demo, retry].filter(Boolean),
    });
  }
  if (err.kind === 'network') {
    return stateBlock({ kind: 'error', ic: 'plug', title: 'Can’t reach Sarah’s backend',
      body: 'Check that the FastAPI server is running (uvicorn app.main:app) and that the dev server points at it.', actions: [retry].filter(Boolean) });
  }
  return stateBlock({ kind: 'error', ic: 'alert', title: 'Something went wrong', body: err.message || 'Unexpected error.', actions: [retry].filter(Boolean) });
}

export function pager({ page, pageSize, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  const nums = [];
  for (let p = 1; p <= pages; p++) if (p === 1 || p === pages || Math.abs(p - page) <= 1) nums.push(p); else if (nums[nums.length - 1] !== '…') nums.push('…');
  return h('div', { class: 'pager' },
    h('span', null, total === 0 ? 'No results' : `Showing ${from}–${to} of ${total}`),
    h('div', { class: 'btns', role: 'navigation', 'aria-label': 'Pagination' },
      h('button', { class: 'pg', disabled: page <= 1, 'aria-label': 'Previous page', onClick: () => onPage(page - 1) }, icon('chevLeft', 16)),
      ...nums.map((n) => n === '…' ? h('span', { class: 'faint' }, '…')
        : h('button', { class: 'pg', 'aria-current': n === page ? 'page' : null, onClick: () => onPage(n) }, n)),
      h('button', { class: 'pg', disabled: page >= pages, 'aria-label': 'Next page', onClick: () => onPage(page + 1) }, icon('chevRight', 16))));
}
