// WebRTC client for Sarah. This is a faithful port of the signalling flow in
// app/static/test_call.html — same endpoints, same payloads, same ordering:
//
//   1. getUserMedia({audio:true})
//   2. pc = new RTCPeerConnection({iceServers})   ← mic track added, remote audio via ontrack
//   3. offer = createOffer(); setLocalDescription(offer)
//   4. POST  /api/offer   {sdp, type}              → {sdp, type, pc_id}
//   5. setRemoteDescription(answer)
//   6. PATCH /api/offer   {pc_id, candidates:[{candidate, sdp_mid, sdp_mline_index}]}
//        (candidates found before pc_id is known are queued and flushed after step 5)
//
// Nothing about the protocol was changed (a PATCH/POST/offer flow is identical).
// Connection loss: 'disconnected' is often temporary, so the call enters 'reconnecting' and gets GRACE_MS to
// recover before it is ended. 'failed' ends it as an error, 'closed' ends it normally.
// Nothing else about the protocol was changed. What is new is purely presentational: a state
// machine, and audio-level metering (Web Audio) so the UI can show who is talking.
//
// Login: the session is an httpOnly cookie, sent automatically on same-origin requests. The two
// changing requests (POST and PATCH) also carry the CSRF header, and a 401 answer from /api/offer
// means the session ended.
//
// Note: the backend uses pc_id as the conversation session_id (app/voice/bot.py), which is
// how the UI links a live call to its transcript and, later, its Call Details page.
import { config } from '../lib/config.js';
import { CSRF_HEADER, notifySignedOut } from '../lib/auth.js';

const GRACE_MS = 10000; // how long a 'disconnected' connection may take to recover
const LIVE = ['connecting', 'connected', 'reconnecting'];

export class SarahCall extends EventTarget {
  constructor(audioEl) {
    super();
    this.audioEl = audioEl;
    this.state = 'idle'; // idle | mic | connecting | connected | reconnecting | ended | error
    this.sessionId = null;
    this._run = 0;
  }

  _set(state, detail = {}) { this.state = state; this.dispatchEvent(new CustomEvent('state', { detail: { state, ...detail } })); }
  _log(text) { this.dispatchEvent(new CustomEvent('log', { detail: text })); }
  _idle() { return ['idle', 'ended', 'error'].includes(this.state); }

  async start() {
    if (!this._idle()) return;
    const run = ++this._run;
    this.sessionId = null; this.pcId = null; this.pending = [];
    this._set('mic');

    try {
      this.localStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      this._log('Microphone error: ' + err.message);
      return this._set('error', { code: 'mic', message: 'Microphone access was blocked. Allow the microphone in your browser and try again.' });
    }
    if (run !== this._run) return this._teardown();

    try {
      this._set('connecting');
      this._abort = new AbortController();
      const pc = (this.pc = new RTCPeerConnection({ iceServers: config.iceServers }));
      this.localStream.getTracks().forEach((t) => pc.addTrack(t, this.localStream));

      pc.ontrack = (ev) => {
        if (run !== this._run) return;
        this._log("Received Sarah's audio track");
        this.remoteStream = ev.streams[0];
        this.audioEl.srcObject = this.remoteStream;
        this.audioEl.play?.().catch(() => {}); // autoplay can be blocked; the user already clicked Start
        this._startMeters();
      };
      pc.onicecandidate = (ev) => {
        if (run !== this._run || !ev.candidate) return;
        if (this.pcId) this._sendCandidates([ev.candidate]); else this.pending.push(ev.candidate);
      };
      pc.onconnectionstatechange = () => {
        if (run !== this._run) return;
        const s = pc.connectionState;
        this._log('Connection state: ' + s);
        if (s === 'connected') {
          this._clearGrace();
          this._set('connected', this.state === 'reconnecting' ? { recovered: true } : {});
        } else if (s === 'disconnected') {
          // Usually a brief network blip. Keep the call and give it time to recover.
          if (this.state === 'connected' && !this._grace) {
            this._set('reconnecting');
            this._grace = setTimeout(() => {
              this._grace = null;
              if (run === this._run && this.pc && this.pc.connectionState !== 'connected') this._fail('The connection to Sarah was lost.');
            }, GRACE_MS);
          }
        } else if (s === 'failed') {
          this._fail('The connection to Sarah was lost.');
        } else if (s === 'closed') {
          this._teardown(); this._set('ended');
        }
      };

      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);
      this._log('Created offer, sending to server...');

      const res = await fetch(config.apiBase + '/api/offer', {
        method: 'POST', headers: { 'Content-Type': 'application/json', ...CSRF_HEADER }, signal: this._abort.signal,
        body: JSON.stringify({ sdp: offer.sdp, type: offer.type }),
      });
      if (run !== this._run) return;
      if (res.status === 401) { notifySignedOut(); throw Object.assign(new Error('Not signed in'), { code: 'auth' }); }
      if (!res.ok) throw Object.assign(new Error('Server error on /api/offer: ' + res.status), { code: 'server' });

      const answer = await res.json();
      if (run !== this._run) return;
      this.pcId = answer.pc_id;
      this.sessionId = String(answer.pc_id); // backend: session_id = str(pc_id)
      this._log('Got answer from server. pc_id=' + this.pcId);
      this.dispatchEvent(new CustomEvent('session', { detail: this.sessionId }));

      await pc.setRemoteDescription({ sdp: answer.sdp, type: answer.type });
      if (run !== this._run) return;
      await this._sendCandidates(this.pending);
      this.pending = [];
    } catch (err) {
      if (run !== this._run || err.name === 'AbortError') return;
      this._log('Error: ' + err.message);
      this._teardown();
      const message = err.code === 'auth' ? 'Your session has expired. Please sign in again.'
        : err.code === 'server' ? 'Sarah’s voice service didn’t accept the call. Check that the backend is running.'
        : 'Could not connect to Sarah. Check that the backend is running and reachable.';
      this._set('error', { code: err.code || 'connection', message });
    }
  }

  _fail(message) { this._teardown(); this._set('error', { code: 'connection', message }); }
  _clearGrace() { if (this._grace) { clearTimeout(this._grace); this._grace = null; } }

  // Field names must match the server: browser sdpMid/sdpMLineIndex → server sdp_mid/sdp_mline_index.
  async _sendCandidates(candidates) {
    if (!candidates.length || !this.pcId) return;
    try {
      const res = await fetch(config.apiBase + '/api/offer', {
        method: 'PATCH', headers: { 'Content-Type': 'application/json', ...CSRF_HEADER },
        body: JSON.stringify({ pc_id: this.pcId, candidates: candidates.map((c) => ({ candidate: c.candidate, sdp_mid: c.sdpMid, sdp_mline_index: c.sdpMLineIndex })) }),
      });
      this._log(`Sent ${candidates.length} ICE candidate(s) -> ${res.status}`);
    } catch (e) { this._log('ICE send failed: ' + e.message); }
  }

  stop() {
    const wasLive = !this._idle();
    this._run++;
    this._teardown();
    if (wasLive) { this._log('Call ended'); this._set('ended'); }
  }

  // Idempotent: safe to call from any state, any number of times.
  _teardown() {
    this._clearGrace();
    if (this._abort) { this._abort.abort(); this._abort = null; }
    this._stopMeters();
    const pc = this.pc; this.pc = null;
    if (pc) {
      pc.ontrack = pc.onicecandidate = pc.onconnectionstatechange = null;
      try { pc.getSenders().forEach((s) => s.track && s.track.stop()); } catch { /* already closed */ }
      try { pc.close(); } catch { /* already closed */ }
    }
    if (this.localStream) { this.localStream.getTracks().forEach((t) => t.stop()); this.localStream = null; }
    this.remoteStream = null;
    if (this.audioEl) { this.audioEl.pause?.(); this.audioEl.srcObject = null; }
    this.pcId = null; this.pending = [];
  }

  // ── presentation-only: audio level meters ────────────────────────────────
  _startMeters() {
    if (this._raf || this._ctx || !this.localStream) return;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    this._ctx = new Ctx();
    this._ctx.resume?.().catch(() => {});
    const mk = (stream) => { const a = this._ctx.createAnalyser(); a.fftSize = 512; this._ctx.createMediaStreamSource(stream).connect(a); return { a, buf: new Uint8Array(a.fftSize) }; };
    const local = mk(this.localStream);
    const remote = this.remoteStream ? mk(this.remoteStream) : null;
    const rms = ({ a, buf }) => { a.getByteTimeDomainData(buf); let s = 0; for (const v of buf) { const d = (v - 128) / 128; s += d * d; } return Math.min(1, Math.sqrt(s / buf.length) * 4); };
    const tick = () => {
      this.dispatchEvent(new CustomEvent('level', { detail: { you: rms(local), sarah: remote ? rms(remote) : 0 } }));
      this._raf = requestAnimationFrame(tick);
    };
    tick();
  }
  _stopMeters() {
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
    if (this._ctx) { this._ctx.close().catch(() => {}); this._ctx = null; }
    this.dispatchEvent(new CustomEvent('level', { detail: { you: 0, sarah: 0 } }));
  }
}