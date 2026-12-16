import { h, svg } from '../lib/dom.js';
import { fmtShortDay } from '../lib/format.js';
import { REASONS, reasonLabel, reasonColor } from '../lib/reasons.js';

// Call-activity bar chart. data: [{date:'YYYY-MM-DD', count}]
export function activityChart(data) {
  const W = 720, H = 330, m = { t: 14, r: 8, b: 30, l: 30 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const max = Math.max(4, ...data.map((d) => d.count));
  const top = Math.ceil(max / 4) * 4;
  const step = iw / data.length, bw = Math.min(30, step * 0.58);
  const y = (v) => m.t + ih - (v / top) * ih;

  const tip = h('div', { class: 'tip' });
  const root = svg('svg', { class: 'chart', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `Calls per day, last ${data.length} days` });
  const defs = svg('defs', {}, svg('linearGradient', { id: 'barg', x1: 0, y1: 0, x2: 0, y2: 1 },
    svg('stop', { offset: '0', 'stop-color': '#ecd08a' }), svg('stop', { offset: '.55', 'stop-color': '#c08a2e' }), svg('stop', { offset: '1', 'stop-color': '#8a5a10' })));
  root.append(defs);
  for (let i = 0; i <= 4; i++) {
    const v = (top / 4) * i;
    root.append(svg('line', { class: 'grid-line', x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }), svg('text', { x: m.l - 8, y: y(v) + 4, 'text-anchor': 'end' }, String(Math.round(v))));
  }
  const wrap = h('div', { class: 'chart-wrap' }, root, tip);
  data.forEach((d, i) => {
    const x = m.l + step * i + (step - bw) / 2;
    const bh = Math.max(d.count ? 3 : 0, ih - (y(d.count) - m.t));
    const show = (e) => { tip.replaceChildren(h('b', null, `${d.count} call${d.count === 1 ? '' : 's'}`), ` · ${fmtShortDay(d.date)}`); tip.style.left = ((x + bw / 2) / W) * 100 + '%'; tip.style.top = (y(d.count) / H) * 100 + '%'; tip.classList.add('show'); };
    const r = svg('rect', { class: 'bar', x, y: y(d.count), width: bw, height: bh, rx: 6, fill: 'url(#barg)', tabindex: 0, 'aria-label': `${fmtShortDay(d.date)}: ${d.count} calls` });
    r.addEventListener('mouseenter', show); r.addEventListener('focus', show);
    r.addEventListener('mouseleave', () => tip.classList.remove('show')); r.addEventListener('blur', () => tip.classList.remove('show'));
    root.append(r);
    const every = data.length > 16 ? 3 : data.length > 10 ? 2 : 1;
    if (i % every === 0 || i === data.length - 1) root.append(svg('text', { x: x + bw / 2, y: H - 8, 'text-anchor': 'middle' }, fmtShortDay(d.date)));
  });
  return wrap;
}

// Reason distribution: donut + legend. data: [{reason,count}]
export function distribution(data) {
  const total = data.reduce((a, d) => a + d.count, 0);
  const rows = [...data].sort((a, b) => b.count - a.count);
  const R = 56, C = 2 * Math.PI * R, S = 140;
  const root = svg('svg', { class: 'chart', viewBox: `0 0 ${S} ${S}`, width: S, height: S, role: 'img', 'aria-label': 'Call reason distribution', style: 'width:150px' });
  root.append(svg('circle', { cx: S / 2, cy: S / 2, r: R, fill: 'none', stroke: 'rgba(255,255,255,.07)', 'stroke-width': 16 }));
  let off = 0;
  const gap = rows.length > 1 ? 3 : 0;
  for (const d of rows) {
    const len = total ? (d.count / total) * C : 0;
    root.append(svg('circle', { cx: S / 2, cy: S / 2, r: R, fill: 'none', stroke: reasonColor(d.reason), 'stroke-width': 16, 'stroke-linecap': 'butt',
      'stroke-dasharray': `${Math.max(0, len - gap)} ${C - Math.max(0, len - gap)}`, 'stroke-dashoffset': -off, transform: `rotate(-90 ${S / 2} ${S / 2})` }));
    off += len;
  }
  root.append(svg('text', { class: 'donut-center', x: S / 2, y: S / 2 + 4, 'text-anchor': 'middle' }, String(total)),
    svg('text', { class: 'donut-sub', x: S / 2, y: S / 2 + 20, 'text-anchor': 'middle' }, 'calls'));
  const list = h('ul', { class: 'dist-list' }, ...rows.map((d) =>
    h('li', { style: { '--c': reasonColor(d.reason) } }, h('i'), h('span', null, reasonLabel(d.reason)), h('em', null, `${d.count} · ${total ? Math.round((d.count / total) * 100) : 0}%`))));
  return h('div', { class: 'dist' }, root, list);
}
