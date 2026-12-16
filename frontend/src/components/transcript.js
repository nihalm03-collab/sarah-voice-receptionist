import { h } from '../lib/dom.js';
import { fmtTime } from '../lib/format.js';

// Malayalam block U+0D00–U+0D7F. Only messages containing it are marked lang="ml".
const isMalayalam = (t) => /[\u0D00-\u0D7F]/.test(t || '');

// role "assistant" → Sarah, "user" → Caller (roles as stored by the backend).
export function messageEl(m) {
  const sarah = m.role !== 'user';
  const name = sarah ? 'Sarah' : 'Caller';
  const ml = isMalayalam(m.content);
  return h('div', { class: `msg ${sarah ? 'sarah' : 'caller'}` },
    h('div', { class: 'avatar', 'aria-hidden': 'true' }, sarah ? 'S' : 'C'),
    h('div', null,
      h('div', { class: 'who' }, h('span', null, name), m.created_at && h('span', null, fmtTime(m.created_at))),
      h('div', { class: ml ? 'bubble ml' : 'bubble', lang: ml ? 'ml' : 'en' }, m.content)));
}
export const transcript = (messages) => h('div', { class: 'transcript', role: 'log', 'aria-label': 'Conversation transcript' }, ...messages.map(messageEl));

export function transcriptToText(messages, header = '') {
  return (header ? header + '\n\n' : '') + messages.map((m) => `${m.role === 'user' ? 'Caller' : 'Sarah'}: ${m.content}`).join('\n');
}
