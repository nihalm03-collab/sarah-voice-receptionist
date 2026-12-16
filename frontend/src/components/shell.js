import { h, mount } from '../lib/dom.js';
import { icon } from '../lib/icons.js';
import { config } from '../lib/config.js';
import { api } from '../lib/api.js';
import { isDemo, setDemo } from '../lib/mode.js';
import { currentUser, logout } from '../lib/auth.js';
import { button } from './ui.js';

const NAV = [
  { href: '#/', label: 'Dashboard', ic: 'dashboard', test: (p) => p === '/' },
  { href: '#/live', label: 'Live assistant', ic: 'mic', test: (p) => p.startsWith('/live') },
  { href: '#/requests', label: 'Requests', ic: 'calendarCheck', test: (p) => p.startsWith('/requests') },
  { href: '#/calls', label: 'Call history', ic: 'history', test: (p) => p.startsWith('/calls') },
];

const logo = () => h('span', { class: 'brand-mark' }, icon('tooth', 20));

export function buildShell() {
  const healthPill = h('span', { class: 'status-pill', id: 'health' }, h('i'), 'Checking backend…');

  // Sign out sits next to the backend status. It is hidden in demo mode and when
  // auth is switched off (development), because there is nothing to sign out of.
  const user = currentUser();
  const account = [];
  if (user && !user.demo && user.auth_enabled) {
    const signOut = button({ label: 'Sign out', size: 'sm', onClick: () => logout() });
    signOut.title = `Signed in as ${user.email}`;
    signOut.setAttribute('aria-label', `Sign out (signed in as ${user.email})`);
    account.push(signOut);
  }

  const nav = h('nav', { class: 'nav', 'aria-label': 'Main' }, h('div', { class: 'nav-label' }, 'Workspace'),
    ...NAV.map((n) => h('a', { href: n.href, dataset: { nav: n.href } }, icon(n.ic, 19), n.label)));
  const sidebar = h('aside', { class: 'sidebar' },
    h('div', { class: 'brand' }, logo(), h('div', null, h('div', { class: 'brand-name' }, 'Sarah'), h('div', { class: 'brand-sub' }, config.clinic.name))),
    nav,
    h('div', { class: 'sidebar-foot' },
      h('div', { class: 'clinic-card' }, h('b', null, config.clinic.name), h('span', null, config.clinic.city)),
      healthPill,
      ...account));

  const crumbs = h('div', { class: 'crumbs', id: 'crumbs' });
  const banner = h('div', { id: 'banner' });
  const content = h('main', { class: 'content', id: 'view', tabindex: '-1' });
  const main = h('div', { class: 'main' },
    h('header', { class: 'topbar' }, h('div', { class: 'm-brand' }, logo(), 'Sarah'), crumbs, h('div', { class: 'topbar-right' })),
    banner, content);
  const shell = h('div', { class: 'shell' }, sidebar, main);

  if (isDemo()) {
    banner.append(h('div', { class: 'demo-banner', role: 'status' }, icon('info', 18),
      h('span', null, h('b', null, 'Demo data. '), 'You are looking at invented sample calls, not real clinic data.'),
      button({ label: 'Exit demo', size: 'sm', onClick: () => setDemo(false) })));
  }
  const stopHealth = startHealth(healthPill);
  addEventListener('pagehide', stopHealth, { once: true });
  return { shell, content, destroy: stopHealth, setRoute(route, title) {
    nav.querySelectorAll('a').forEach((a, i) => a.toggleAttribute('aria-current', false) || (NAV[i].test(route.path) && a.setAttribute('aria-current', 'page')));
    mount(crumbs, h('span', null, config.clinic.name), h('span', null, '/'), h('b', null, title));
    document.title = `${title} · Sarah · SmileCare`;
  } };
}

// Polls /health every 20 s: one request at a time, paused while the tab is hidden, and fully
// cleaned up by the returned function (also called on pagehide).
function startHealth(pill) {
  let timer = null, ctl = null, busy = false, dead = false;
  const set = (cls, text) => { pill.className = `status-pill ${cls}`; mount(pill, h('i'), text); };
  const schedule = () => { clearTimeout(timer); if (!dead && !document.hidden) timer = setTimeout(run, 20000); };
  async function run() {
    if (busy || dead) return;
    busy = true; ctl = new AbortController();
    try { await api.health(ctl.signal); if (!dead) set('ok', 'Backend online'); }
    catch (e) { if (e.name !== 'AbortError' && !dead) set('bad', 'Backend offline'); }
    finally { busy = false; schedule(); }
  }
  const onVisible = () => { if (!document.hidden && !busy && !dead) { clearTimeout(timer); run(); } };
  document.addEventListener('visibilitychange', onVisible);
  run();
  return () => { dead = true; clearTimeout(timer); if (ctl) ctl.abort(); document.removeEventListener('visibilitychange', onVisible); };
}