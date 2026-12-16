import { h, mount } from '../lib/dom.js';
import { icon } from '../lib/icons.js';
import { realApi } from '../lib/api.js';
import { isDemo } from '../lib/mode.js';
import { config } from '../lib/config.js';
import { fmtDuration } from '../lib/format.js';
import { panel, panelHead, button, stateBlock } from '../components/ui.js';
import { messageEl } from '../components/transcript.js';
import { SarahCall } from '../voice/sarahCall.js';
import { Str, loop } from '../voice/string.js';

const MODES = {
  idle:       { label: 'Ready to take a call',  sub: 'Start a call to talk to Sarah from this browser.', pill: ['', 'Not connected'] },
  mic:        { label: 'Waiting for microphone', sub: 'Allow microphone access when your browser asks.', pill: ['warn', 'Requesting mic'] },
  connecting: { label: 'Connecting to Sarah…',   sub: 'Setting up the secure voice channel.',            pill: ['warn', 'Connecting'] },
  reconnecting: { label: 'Reconnecting…', sub: 'The connection dropped for a moment. Holding the call.', pill: ['warn', 'Reconnecting'] },
  listening:  { label: 'Sarah is listening',     sub: 'Go ahead — speak in Malayalam or English.',       pill: ['ok', 'Connected'] },
  speaking:   { label: 'Sarah is speaking',      sub: 'You can wait for her to finish.',                 pill: ['ok', 'Connected'] },
  ended:      { label: 'Call ended',             sub: 'The conversation has been saved if Sarah heard you.', pill: ['', 'Disconnected'] },
  error:      { label: 'Couldn’t start the call', sub: '',                                               pill: ['bad', 'Error'] },
};

export function mountLive(container) {
  const audio = h('audio', { autoplay: true, 'aria-hidden': 'true' });
  const call = new SarahCall(audio);

  const canvas = h('canvas', { class: 'stage-canvas' });
  const orbWrap = h('div', { class: 'orb-wrap', 'data-mode': 'idle' }, canvas);
  const str = new Str(canvas);
  const modeLabel = h('div', { class: 'mode-label', 'aria-live': 'polite' });
  const pill = h('span', { class: 'status-pill' });
  const startBtn = button({ label: 'Start call', icon: 'phone', variant: 'primary', size: 'lg', onClick: () => start() });
  const endBtn = button({ label: 'End call', icon: 'hangup', variant: 'danger', size: 'lg', onClick: () => call.stop(), disabled: true });
  const errorBox = h('div');
  const youFill = h('div', { class: 'fill' }), sarahFill = h('div', { class: 'fill' });
  const youPct = h('span', null, '0%'), sarahPct = h('span', null, '0%');
  const timer = h('b', null, '00:00'), micFact = h('b', null, 'Off');
  const sessionFact = h('b', { class: 'mono', style: { fontSize: '12.5px' } }, '—');

  const subLabel = h('div', { class: 'msub' });
  const stage = h('div', { class: 'stage' }, pill,
    h('h2', null, 'Sarah'), h('div', { class: 'role' }, 'AI receptionist at SmileCare Dental'),
    h('div', null, modeLabel), subLabel, orbWrap, errorBox,
    h('div', { class: 'call-actions' }, startBtn, endBtn), audio);
  const meters = panel({ class: 'meters-card' },
    h('div', { class: 'meters', 'aria-label': 'Voice activity' },
      h('div', { class: 'meter' }, h('span', null, 'You'), h('div', { class: 'track' }, youFill), youPct),
      h('div', { class: 'meter sarah' }, h('span', null, 'Sarah'), h('div', { class: 'track' }, sarahFill), sarahPct)),
    h('div', { class: 'facts' }, h('div', { class: 'fact' }, h('span', null, 'Duration'), timer), h('div', { class: 'fact' }, h('span', null, 'Microphone'), micFact),
      h('div', { class: 'fact', style: { gridColumn: '1 / -1' } }, h('span', null, 'Session ID'), sessionFact)));
  const assistant = h('div', { class: 'assistant-col' }, stage, meters);

  const scroll = h('div', { class: 'scroll' });
  const hint = h('div');
  const pollNoteSlot = h('div');
  const transcriptPanel = panel({ class: 'live-transcript' }, panelHead('Live transcript', 'Updates as the conversation is saved'), scroll, hint, pollNoteSlot);

  mount(container,
    h('div', { class: 'page-head' }, h('div', null, h('h1', null, 'Live voice assistant'), h('p', null, 'Test Sarah directly from your browser. Allow the microphone, press Start, and talk like a patient would.'))),
    isDemo() && h('div', { class: 'notice' }, icon('info', 18), h('span', null, 'Demo mode doesn’t affect this page: calls here always use the real backend.')),
    h('div', { class: 'live' }, assistant, transcriptPanel));

  // ── state ────────────────────────────────────────────────────────────────
  let sarahTalking = false, holdUntil = 0, startedAt = 0, tick = null, session = null;
  let uiState = 'idle';

  function setMode(state, detail = {}) {
    uiState = state;
    const m = MODES[state];
    orbWrap.dataset.mode = state;
    mount(modeLabel, m.label); mount(subLabel, m.sub);
    pill.className = `status-pill ${m.pill[0]}`; mount(pill, h('i'), m.pill[1]);
    const busy = ['mic', 'connecting', 'reconnecting'].includes(state), live = ['listening', 'speaking'].includes(state);
    startBtn.disabled = busy || live; endBtn.disabled = !(busy || live);
    micFact.textContent = live ? 'Live' : busy ? '…' : 'Off';
    if (state === 'error') mount(errorBox, stateBlock({ kind: 'error', ic: detail.code === 'mic' ? 'mic' : 'plug', title: detail.code === 'mic' ? 'Microphone blocked' : 'Connection problem', body: detail.message }));
    else if (state === 'ended' && session) mount(errorBox, h('a', { class: 'btn btn-sm', href: `#/calls/${encodeURIComponent(session)}` }, 'View call details', icon('arrowRight', 15)));
    else mount(errorBox);
    if (!errorBox.firstChild) errorBox.style.display = 'none'; else errorBox.style.display = '';
  }

  call.addEventListener('state', (e) => {
    const { state } = e.detail;
    if (state === 'connected') {
      if (!tick) { startedAt = Date.now(); tick = setInterval(() => { timer.textContent = fmtDuration((Date.now() - startedAt) / 1000); }, 500); }
      setMode('listening'); startPolling(); // after a recovery the timer keeps running
    } else if (state === 'reconnecting') {
      setMode('reconnecting');
    } else {
      if (state !== 'connecting' && tick) { clearInterval(tick); tick = null; }
      if (['ended', 'error'].includes(state)) { sarahTalking = false; stopPollingSoon(); }
      setMode(state, e.detail);
    }
  });
  call.addEventListener('session', (e) => { session = e.detail; sessionFact.textContent = session; });
  call.addEventListener('level', (e) => {
    const { you, sarah } = e.detail, now = performance.now();
    if (sarah > 0.06) { sarahTalking = true; holdUntil = now + 450; } else if (now > holdUntil) sarahTalking = false;
    youFill.style.transform = `scaleX(${Math.min(1, you)})`; sarahFill.style.transform = `scaleX(${Math.min(1, sarah)})`;
    youPct.textContent = Math.round(Math.min(1, you) * 100) + '%'; sarahPct.textContent = Math.round(Math.min(1, sarah) * 100) + '%';
    if (['listening', 'speaking'].includes(uiState)) {
      const next = sarahTalking ? 'speaking' : 'listening';
      if (next !== uiState) setMode(next);
      { const lv = sarahTalking ? Math.min(1, sarah) : Math.min(1, you) * 0.4; orbWrap.style.setProperty('--level', String(lv)); str.drive = lv > 0.04 ? lv : 0; }
    } else { orbWrap.style.setProperty('--level', '0'); str.drive = 0; }
  });

  // ── live transcript: polls the EXISTING GET /chat/{session_id}/history ───
  // One request at a time (no overlap), chained with setTimeout, aborted on cleanup, and the DOM
  // is only touched when the transcript actually changed. A failing poll never affects the call.
  const pollNote = pollNoteSlot;
  let pollTimer = null, pollCtl = null, pollBusy = false, pollOn = false, pollTail = null, pollGen = 0, lastSig = '', pollFails = 0, noTextTimer = null;
  function renderEmpty() {
    mount(scroll, stateBlock({ ic: 'chat', title: session ? 'Waiting for the first words…' : 'No conversation yet', body: session ? 'Messages appear here once they are saved by the backend.' : 'Start a call and the transcript will build up here, line by line.' }));
  }
  renderEmpty();
  const signature = (msgs) => { const l = msgs[msgs.length - 1]; return msgs.length + '|' + (l ? `${l.id ?? ''}|${l.created_at ?? ''}|${(l.content || '').length}` : ''); };
  async function pollOnce() {
    if (!session || pollBusy) return;
    pollBusy = true;
    const gen = pollGen, ctl = (pollCtl = new AbortController());
    try {
      const { messages = [] } = await realApi.getHistory(session, ctl.signal);
      if (gen !== pollGen) return;
      pollFails = 0; mount(pollNote);
      const sig = signature(messages);
      if (sig !== lastSig) {
        lastSig = sig;
        if (messages.length) {
          const wasBottom = scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 60;
          mount(scroll, h('div', { class: 'transcript', role: 'log' }, ...messages.map(messageEl)));
          if (wasBottom) scroll.scrollTop = scroll.scrollHeight;
          mount(hint);
        }
      }
    } catch (err) {
      if (err.name === 'AbortError' || gen !== pollGen) return;
      if (++pollFails === 3) mount(pollNote, h('div', { class: 'hint' }, 'Transcript is temporarily unavailable. The call is not affected.'));
    } finally { pollBusy = false; }
  }
  function schedule() {
    clearTimeout(pollTimer);
    if (!pollOn) return;
    pollTimer = setTimeout(async () => {
      await pollOnce();
      if (pollTail !== null && --pollTail <= 0) pollOn = false;
      schedule();
    }, config.liveTranscriptPollMs);
  }
  function startPolling() {
    if (pollOn && pollTail === null) return; // already polling this call (e.g. after a reconnect)
    pollGen++; pollOn = true; pollTail = null; lastSig = ''; pollFails = 0;
    mount(pollNote); pollOnce(); schedule();
    clearTimeout(noTextTimer);
    // Honest fallback: the voice pipeline currently doesn't save turns (see docs/API_REQUIREMENTS.md).
    noTextTimer = setTimeout(() => { if (call.state === 'connected' && (lastSig === '' || lastSig.startsWith('0|'))) mount(hint, h('div', { class: 'hint' }, h('b', null, 'No transcript yet. '), 'If this stays empty while Sarah is answering, the backend voice pipeline isn’t saving turns to the database yet — see “Voice transcripts aren’t saved” in the API requirements.')); }, 15000);
  }
  function stopPollingSoon() { // a few more polls after hang-up to catch final messages
    clearTimeout(noTextTimer);
    if (!pollOn) return;
    pollTail = 3; schedule();
  }
  function stopPolling() { pollOn = false; pollGen++; clearTimeout(pollTimer); clearTimeout(noTextTimer); if (pollCtl) pollCtl.abort(); }

  async function start() {
    session = null; lastSig = ''; sessionFact.textContent = '—'; timer.textContent = '00:00'; renderEmpty(); mount(hint);
    await call.start();
  }

  requestAnimationFrame(() => str.size());
  const onResize = () => str.size();
  addEventListener('resize', onResize);
  const stopLoop = loop((dt) => { str.step(dt); str.draw(); });
  setMode('idle');
  return () => { stopLoop(); removeEventListener('resize', onResize); call.stop(); clearInterval(tick); stopPolling(); };
}
