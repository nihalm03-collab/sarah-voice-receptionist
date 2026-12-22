// ─────────────────────────────────────────────────────────────────────────────
// DEMO DATA — NOT REAL CLINIC DATA.
// Loaded only when the user explicitly enables demo mode (?demo=1). It implements the
// contract in docs/API_REQUIREMENTS.md so every screen can be exercised
// before the backend endpoints exist. Names, numbers and conversations are invented.
// ─────────────────────────────────────────────────────────────────────────────
import { config } from '../lib/config.js';
import { URGENT } from '../lib/reasons.js';
import { ApiError } from '../lib/api.js';

function rng(seed) { let a = seed; return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const rand = rng(20261121);
const pick = (arr) => arr[Math.floor(rand() * arr.length)];
const hex = (n) => Array.from({ length: n }, () => Math.floor(rand() * 16).toString(16)).join('');

const GREETING = 'നമസ്കാരം! സ്മൈൽകെയർ ഡെന്റൽ ക്ലിനിക്കിലേക്ക് സ്വാഗതം. എങ്ങനെ സഹായിക്കാനാകും?';
const S = (c) => ({ role: 'assistant', content: c });
const U = (c) => ({ role: 'user', content: c });

const SCRIPTS = {
  NEW_APPOINTMENT: [
    [S(GREETING), U('എനിക്ക് ഒരു അപ്പോയിന്റ്മെന്റ് വേണം.'), S('തീർച്ചയായും. നിങ്ങളുടെ പേര് പറയാമോ?'), U('എന്റെ പേര് അനിത.'), S('നന്ദി അനിത. ഏത് ദിവസമാണ് സൗകര്യം?'), U('വെള്ളിയാഴ്ച രാവിലെ.'), S('ശരി. ക്ലിനിക് ടീം ലഭ്യത പരിശോധിച്ച് നിങ്ങളെ വിളിക്കും. വേറെ എന്തെങ്കിലും സഹായം വേണോ?'), U('വേണ്ട, നന്ദി.')],
    [S(GREETING), U('Hi, I want to book a teeth cleaning.'), S('Of course. May I have your name, please?'), U('Rahul Menon.'), S('Thank you, Rahul. Which day works best for you?'), U('Next Tuesday afternoon.'), S('Got it. The clinic team will check availability and confirm with you. Is there anything else?'), U('No, that is all.')],
  ],
  EXISTING_APPOINTMENT: [
    [S(GREETING), U('I have an appointment tomorrow, I want to change the time.'), S('I cannot see appointments, but the clinic team can help. What number was it booked with?'), U('Nine eight seven six, five zero zero, zero one three.'), S('Thank you. The team will check and get back to you about a new time.')],
    [S(GREETING), U('എന്റെ അപ്പോയിന്റ്മെന്റ് റദ്ദാക്കണം.'), S('ശരി. അപ്പോയിന്റ്മെന്റ് ബുക്ക് ചെയ്ത ഫോൺ നമ്പർ പറയാമോ?'), U('ഒൻപത് എട്ട് നാല് ഏഴ് ...'), S('നന്ദി. ക്ലിനിക് ടീം പരിശോധിച്ച് നിങ്ങളെ അറിയിക്കും.')],
  ],
  GENERAL_ENQUIRY: [
    [S(GREETING), U('What are your working hours?'), S('We are open Monday to Saturday, 9 AM to 7 PM.'), U('Do you do braces?'), S('Yes, braces are one of our services. The team can confirm details if you leave a number.'), U('Okay, thank you.')],
    [S(GREETING), U('ക്ലിനിക് എവിടെയാണ്?'), S('സ്മൈൽകെയർ ഡെന്റൽ ക്ലിനിക് കൊച്ചിയിലാണ്. കൃത്യമായ വിലാസം ക്ലിനിക് ടീം പറഞ്ഞുതരും.')],
  ],
  HUMAN_CALLBACK: [
    [S(GREETING), U('I want to talk to someone at the clinic.'), S('I cannot transfer calls, but I can arrange a callback. May I have your name?'), U('Joseph.'), S('And your phone number, please?'), U('Nine eight seven six, five zero zero, zero one four.'), S('Thank you, Joseph. The team will call you back.')],
  ],
  TOOTH_PAIN_URGENT: [
    [S(GREETING), U('എനിക്ക് സഹിക്കാൻ പറ്റാത്ത പല്ലുവേദനയാണ്, മുഖം വീങ്ങിയിട്ടുണ്ട്.'), S('അയ്യോ, ക്ഷമിക്കണം. ഇത് അടിയന്തരമായി ക്ലിനിക് ടീമിനെ അറിയിക്കാം. നിങ്ങളുടെ പേര് പറയാമോ?'), U('ബിജു.'), S('ഫോൺ നമ്പർ കൂടി പറയാമോ?'), U('ഒൻപത് എട്ട് ഒന്ന് ...'), S('നന്ദി ബിജു. ടീം എത്രയും വേഗം നിങ്ങളെ ബന്ധപ്പെടും.')],
  ],
  EMERGENCY: [
    [S(GREETING), U('My father has swelling on his neck and cannot swallow.'), S('Please get emergency medical care right away, do not wait for the clinic.')],
  ],
  OTHER: [
    [S(GREETING), U('Is this the bakery?'), S('This is SmileCare Dental Clinic. Is there something I can help you with?'), U('Oh, wrong number. Sorry.')],
  ],
};

const WEIGHTS = [['NEW_APPOINTMENT', 30], ['EXISTING_APPOINTMENT', 16], ['GENERAL_ENQUIRY', 20], ['HUMAN_CALLBACK', 8], ['TOOTH_PAIN_URGENT', 6], ['EMERGENCY', 1], ['OTHER', 5]];
function pickReason() { let r = rand() * WEIGHTS.reduce((a, [, w]) => a + w, 0); for (const [k, w] of WEIGHTS) { if ((r -= w) <= 0) return k; } return 'OTHER'; }

const dayKey = (d) => d.toLocaleDateString('en-CA', { timeZone: config.timeZone });
const APPOINTMENT_REQUESTS = [
  {
    id: 1,
    name: 'Rahul Menon',
    phone: '9876500001',
    service: 'Root canal treatment',
    doctor: 'Doctor Fathima Rahman',
    preferred_date: dayKey(new Date(Date.now() + 2 * 86400000)),
    preferred_time: '10:00',
    status: 'PENDING',
    created_at: new Date().toISOString(),
  },
  {
    id: 2,
    name: 'Meera Nair',
    phone: '9876500002',
    service: 'Teeth cleaning and scaling',
    doctor: null,
    preferred_date: dayKey(new Date(Date.now() + 3 * 86400000)),
    preferred_time: '11:30',
    status: 'PENDING',
    created_at: new Date().toISOString(),
  },
  {
    id: 3,
    name: 'Arun Kumar',
    phone: '9876500003',
    service: 'Tooth extraction',
    doctor: 'Doctor Suresh Nair',
    preferred_date: dayKey(new Date(Date.now() + 4 * 86400000)),
    preferred_time: '14:00',
    status: 'PENDING',
    created_at: new Date().toISOString(),
  },
];
const slotPassed = (r) => new Date(`${r.preferred_date}T${r.preferred_time}`) <= new Date();
// A request whose time has passed: shows the "Time passed" note and no Confirm button.
APPOINTMENT_REQUESTS.push({
  id: 4,
  name: 'Divya Thomas',
  phone: '9876500004',
  service: 'Braces',
  doctor: 'Doctor Rahul Varghese',
  preferred_date: dayKey(new Date(Date.now() - 86400000)),
  preferred_time: '15:00',
  status: 'PENDING',
  created_at: new Date(Date.now() - 3 * 86400000).toISOString(),
});
const CALLS = (() => {
  const out = [];
  const now = Date.now();
  for (let day = 0; day < 21; day++) {
    const n = day === 0 ? 4 : Math.floor(rand() * 5) + 1 + (day % 7 === 0 ? 0 : 1);
    for (let i = 0; i < n; i++) {
      const t = new Date(now - day * 86400000 - Math.floor(rand() * 10 * 3600000) - (day === 0 ? 0 : 0));
      if (day === 0 && t.getTime() > now) continue;
      const reason = rand() < 0.04 ? null : pickReason();
      const script = reason ? pick(SCRIPTS[reason]) : [S(GREETING)];
      const base = t.getTime();
      out.push({
        session_id: `SmallWebRTCConnection#0-${hex(8)}-${hex(4)}-${hex(4)}-${hex(12)}`,
        created_at: new Date(base).toISOString(),
        call_reason: reason,
        messages: script.map((m, idx) => ({ id: out.length * 20 + idx, ...m, created_at: new Date(base + idx * 7000).toISOString() })),
      });
    }
  }
  return out.sort((a, b) => b.created_at.localeCompare(a.created_at));
})();
// Link the first demo request to a demo call, like a request booked during a call.
if (CALLS.length) Object.assign(APPOINTMENT_REQUESTS[0], { conversation_id: 1, session_id: CALLS[0].session_id });

const status = (c) => (c.call_reason ? 'classified' : 'unclassified');
const summarise = (c) => ({ session_id: c.session_id, created_at: c.created_at, call_reason: c.call_reason, message_count: c.messages.length, status: status(c) });
const delay = (v) => new Promise((r) => setTimeout(() => r(v), 280 + Math.random() * 220));

export const demoApi = {
  async getDashboard({ days = 14 } = {}) {
    const today = dayKey(new Date());
    const counts = {};
    for (const c of CALLS) counts[c.call_reason || 'OTHER'] = (counts[c.call_reason || 'OTHER'] || 0) + 1;
    const activity = [];
    for (let i = days - 1; i >= 0; i--) {
      const key = dayKey(new Date(Date.now() - i * 86400000));
      activity.push({ date: key, count: CALLS.filter((c) => dayKey(new Date(c.created_at)) === key).length });
    }
    return delay({
      totals: {
        total_calls: CALLS.length,
        today_calls: CALLS.filter((c) => dayKey(new Date(c.created_at)) === today).length,
        new_appointment: counts.NEW_APPOINTMENT || 0,
        existing_appointment: counts.EXISTING_APPOINTMENT || 0,
        urgent: CALLS.filter((c) => URGENT.has(c.call_reason)).length,
      },
      reason_distribution: Object.entries(counts).map(([reason, count]) => ({ reason, count })),
      activity,
      recent_calls: CALLS.slice(0, 6).map(summarise),
    });
  },
  async listCalls({ q = '', reason = '', dateFrom = '', dateTo = '', page = 1, pageSize = 15 } = {}) {
    let rows = CALLS.filter((c) => {
      if (q && !c.session_id.toLowerCase().includes(q.toLowerCase())) return false;
      if (reason && (reason === 'UNCLASSIFIED' ? c.call_reason : c.call_reason !== reason)) return false;
      const k = dayKey(new Date(c.created_at));
      if (dateFrom && k < dateFrom) return false;
      if (dateTo && k > dateTo) return false;
      return true;
    });
    const total = rows.length;
    rows = rows.slice((page - 1) * pageSize, page * pageSize).map(summarise);
    return delay({ items: rows, total, page, page_size: pageSize });
  },
  async getCall(id) {
    const c = CALLS.find((x) => x.session_id === id);
    if (!c) throw new ApiError('notfound', 'Call not found', 404);
    return delay({ session_id: c.session_id, created_at: c.created_at, call_reason: c.call_reason, status: status(c), messages: c.messages });
  },
  async getHistory(id) {
    const c = CALLS.find((x) => x.session_id === id);
    return delay({ session_id: id, messages: c ? c.messages.map(({ role, content }) => ({ role, content })) : [] });
  },
  async listAppointmentRequests() {
    return delay(APPOINTMENT_REQUESTS.map((r) => ({ ...r, slot_passed: slotPassed(r) })));
  },
  // Same rules as the backend, on the in-memory demo list.
  async updateAppointmentRequestStatus(id, status) {
    const allowed = { PENDING: ['CONFIRMED', 'REJECTED', 'CANCELLED'], CONFIRMED: ['CANCELLED'] };
    const r = APPOINTMENT_REQUESTS.find((x) => x.id === Number(id));
    if (!r) throw new ApiError('notfound', 'Appointment request not found', 404);
    if (!(allowed[r.status] || []).includes(status)) {
      throw new ApiError('server', `Cannot change status from ${r.status} to ${status}`, 409);
    }
    const clash = status === 'CONFIRMED' && r.doctor && APPOINTMENT_REQUESTS.find((x) => x.id !== r.id
      && x.status === 'CONFIRMED' && x.doctor === r.doctor && x.preferred_date === r.preferred_date && x.preferred_time === r.preferred_time);
    if (clash) {
      throw new ApiError('server', `${r.doctor} already has a confirmed appointment at this date and time (request #${clash.id}). Reject this request or ask the patient for another time.`, 409);
    }
    if (status === 'CONFIRMED' && slotPassed(r)) {
      throw new ApiError('server', 'This appointment time has already passed, so it cannot be confirmed. Reject or cancel it instead.', 409);
    }
    r.status = status;
    r.updated_at = new Date().toISOString();
    return delay({ ...r, slot_passed: slotPassed(r) });
  },
};
