// Tiny hash router: #/path?query. Pages export mount(container, ctx) → optional cleanup fn.
export function parseHash() {
  const raw = location.hash.replace(/^#/, '') || '/';
  const [path, qs = ''] = raw.split('?');
  return { path: path || '/', params: new URLSearchParams(qs), segments: path.split('/').filter(Boolean) };
}
export const navigate = (path, params) => {
  const qs = params ? new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString() : '';
  location.hash = qs ? `${path}?${qs}` : path;
};
export const replaceQuery = (path, params) => {
  const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)).toString();
  history.replaceState(null, '', `#${path}${qs ? '?' + qs : ''}`);
};

export function startRouter(routes, onRoute) {
  let cleanup = null, seq = 0;
  const run = async () => {
    const route = parseHash();
    const match = routes.find((r) => r.match(route));
    const id = ++seq;
    if (cleanup) { try { cleanup(); } catch (e) { console.error(e); } cleanup = null; }
    const container = onRoute(match, route);
    if (!match) return;
    const result = await match.page.mount(container, route);
    if (id === seq) cleanup = result; else if (typeof result === 'function') result();
  };
  addEventListener('hashchange', run);
  run();
}
