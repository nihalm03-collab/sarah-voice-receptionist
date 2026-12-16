import { mount } from './lib/dom.js';
import { startRouter } from './lib/router.js';
import { buildShell } from './components/shell.js';
import { panel, stateBlock } from './components/ui.js';
import { mountDashboard } from './pages/dashboard.js';
import { mountLive } from './pages/live.js';
import { mountHistory } from './pages/history.js';
import { mountDetails } from './pages/details.js';
import { mountRequests } from './pages/requests.js';
import { mountLogin } from './pages/login.js';
import { loadSession, onAuthChange } from './lib/auth.js';

const app = document.getElementById('app');
let started = false;

function startApp() {
  if (started) return; // the router can only be started once per page load
  started = true;
  app.replaceChildren();

  const { shell, content, setRoute } = buildShell();
  app.append(shell);

  const routes = [
    { title: 'Dashboard',      match: (r) => r.path === '/',     page: { mount: mountDashboard } },
    { title: 'Live Assistant', match: (r) => r.path === '/live', page: { mount: mountLive } },
    { title: 'Appointment Requests', match: (r) => r.path === '/requests', page: { mount: mountRequests } },
    { title: 'Call History',   match: (r) => r.path === '/calls', page: { mount: mountHistory } },
    { title: 'Call Details',   match: (r) => r.segments[0] === 'calls' && r.segments.length === 2, page: { mount: mountDetails } },
  ];

  let view = content;
  startRouter(routes, (match, route) => {
    // A fresh container per navigation: drops old listeners and replays the page-in animation.
    const next = view.cloneNode(false);
    view.replaceWith(next);
    view = next;
    setRoute(route, match ? match.title : 'Not found');
    window.scrollTo(0, 0);
    if (!match) mount(view, panel({}, stateBlock({ ic: 'search', title: 'Page not found', body: 'That page doesn’t exist.' })));
    return view;
  });
}

// Signing out, or a session that ended, returns to the sign-in page.
let wasSignedIn = false;
onAuthChange((user) => {
  if (user) { wasSignedIn = true; return; }
  if (wasSignedIn) location.reload();
});

async function boot() {
  const { user, offline } = await loadSession();
  if (user) return startApp();
  mountLogin(app, {
    notice: offline ? 'Could not reach the Sarah backend. Check that it is running, then sign in.' : '',
    onSuccess: startApp,
  });
}

boot();