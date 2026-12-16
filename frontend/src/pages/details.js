import { h, mount, toast } from '../lib/dom.js';
import { icon } from '../lib/icons.js';
import { api } from '../lib/api.js';
import { fmtDate, fmtTime, fmtDateTime } from '../lib/format.js';
import { reasonLabel } from '../lib/reasons.js';
import { panel, panelHead, button, skeleton, stateBlock, apiErrorState, reasonBadge, statusBadge } from '../components/ui.js';
import { transcript, transcriptToText } from '../components/transcript.js';

export function mountDetails(container, route) {
  const id = decodeURIComponent(route.segments[1] || '');
  const ctl = new AbortController();
  const body = h('div');
  mount(container, h('a', { class: 'back', href: '#/calls' }, icon('arrowLeft', 18), 'Call history'), body);

  async function load() {
    mount(body, h('div', { class: 'meta' }, ...Array.from({ length: 4 }, () => panel({}, skeleton('40%', 12), h('div', { style: { height: '10px' } }), skeleton('70%', 18)))), panel({}, skeleton('100%', 220)));
    let call = null, partial = false;
    try {
      call = await api.getCall(id, ctl.signal);                 // proposed: GET /api/calls/{id}
    } catch (err) {
      if (err.name === 'AbortError') return;
      if (err.kind === 'notfound') return mount(body, panel({}, stateBlock({ ic: 'search', title: 'Call not found', body: 'This session does not exist or was deleted.', actions: [h('a', { class: 'btn', href: '#/calls' }, 'Back to history')] })));
      if (err.kind !== 'missing') return mount(body, panel({}, apiErrorState(err, { onRetry: load })));
      try {                                                     // fallback: existing GET /chat/{id}/history
        const hist = await api.getHistory(id, ctl.signal);
        call = { session_id: id, created_at: null, call_reason: null, status: null, messages: hist.messages || [] };
        partial = true;
      } catch (e2) {
        if (e2.name === 'AbortError') return;
        return mount(body, panel({}, apiErrorState(e2, { endpoint: 'GET /api/calls/{session_id}', onRetry: load })));
      }
    }
    render(call, partial);
  }

  function render(c, partial) {
    const msgs = c.messages || [];
    const copy = async () => { try { await navigator.clipboard.writeText(c.session_id); toast('Session ID copied'); } catch { toast('Copy not available'); } };
    const download = () => {
      const header = `Sarah call transcript\nSession: ${c.session_id}\nDate: ${fmtDateTime(c.created_at)}\nReason: ${reasonLabel(c.call_reason)}`;
      const a = h('a', { href: URL.createObjectURL(new Blob([transcriptToText(msgs, header)], { type: 'text/plain;charset=utf-8' })), download: `sarah-call-${c.session_id.slice(-8)}.txt` });
      document.body.append(a); a.click(); a.remove();
    };
    const na = h('span', { class: 'faint' }, 'Not provided by API yet');
    mount(body,
      h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Call details'),
        h('p', null, h('span', { class: 'sid-row' }, h('span', { class: 'mono' }, c.session_id), button({ icon: 'copy', variant: 'ghost', size: 'sm', title: 'Copy session ID', onClick: copy })))),
        h('div', { class: 'actions' }, button({ label: 'Download transcript', icon: 'download', onClick: download, disabled: !msgs.length }))),
      partial && h('div', { class: 'notice', role: 'note' }, icon('info', 18), h('span', null,
        'Date, time and call reason are unavailable because ', h('code', null, 'GET /api/calls/{session_id}'), ' isn’t built yet. The transcript below comes from the existing ',
        h('code', null, 'GET /chat/{session_id}/history'), ' endpoint.')),
      h('div', { class: 'meta' },
        metaCard('Call date', 'calendar', c.created_at ? fmtDate(c.created_at) : na),
        metaCard('Call time', 'history', c.created_at ? fmtTime(c.created_at) : na),
        metaCard('Call reason', 'sparkle', partial ? na : reasonBadge(c.call_reason)),
        metaCard('Messages', 'chat', `${msgs.length}`)),
      panel({}, panelHead('Conversation', 'Sarah and the caller, in order'),
        msgs.length ? transcript(msgs)
          : stateBlock({ ic: 'chat', title: 'No transcript saved for this call',
              body: 'Either the caller said nothing, or the voice pipeline hasn’t stored this conversation. See “Voice transcripts aren’t saved” in the API requirements.' })));
  }

  load();
  return () => ctl.abort();
}
const metaCard = (k, ic, v) => h('div', { class: 'panel' }, h('div', { class: 'k' }, icon(ic, 15), k), h('div', { class: 'v' }, v));
