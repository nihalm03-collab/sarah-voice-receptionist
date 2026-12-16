import { h, mount } from '../lib/dom.js';
import { icon } from '../lib/icons.js';
import { config } from '../lib/config.js';
import { login } from '../lib/auth.js';

const CSS = `
.login-wrap{min-height:100vh;display:grid;place-items:center;padding:24px}
.login-card{width:100%;max-width:400px;padding:32px;border-radius:16px;background:var(--surface,#fff);border:1px solid var(--line,#d6ddd7);box-shadow:0 10px 30px rgba(0,0,0,.08)}
.login-brand{display:flex;align-items:center;gap:12px;margin-bottom:22px}
.login-brand b{display:block;font-size:18px}
.login-brand span{font-size:13px;color:var(--muted,#5d6b62)}
.login-card h1{font-size:22px;margin:0 0 4px}
.login-card .login-sub{margin:0 0 20px;color:var(--muted,#5d6b62);font-size:14px}
.login-field{display:grid;gap:6px;margin-bottom:14px}
.login-field label{font-size:13px;font-weight:600}
.login-input{padding:11px 12px;border:1px solid var(--line,#c9d1ca);border-radius:10px;font:inherit;background:transparent;color:inherit}
.login-input:focus{outline:2px solid var(--accent,#2f6f4f);outline-offset:1px}
.login-error{color:#b3261e;font-size:14px;min-height:20px;margin-bottom:10px}
.login-notice{background:rgba(179,38,30,.08);color:#7a1d17;border-radius:10px;padding:10px 12px;font-size:13px;margin-bottom:16px}
.login-card .btn{width:100%;justify-content:center}
.user-chip{font-size:13px;color:var(--muted,#5d6b62);margin-right:10px}
`;

function ensureStyles() {
  if (document.getElementById('sarah-login-style')) return;
  const s = document.createElement('style');
  s.id = 'sarah-login-style';
  s.textContent = CSS;
  document.head.append(s);
}
ensureStyles();

export function mountLogin(container, { notice = '', onSuccess }) {
  const email = h('input', { id: 'login-email', type: 'email', name: 'email', class: 'login-input' });
  email.autocomplete = 'username';
  email.required = true;

  const password = h('input', { id: 'login-password', type: 'password', name: 'password', class: 'login-input' });
  password.autocomplete = 'current-password';
  password.required = true;

  const errorBox = h('div', { class: 'login-error', role: 'alert' });
  const submit = h('button', { type: 'submit', class: 'btn btn-primary' }, 'Sign in');

  const form = h('form', null,
    h('div', { class: 'login-field' }, h('label', { for: 'login-email' }, 'Email'), email),
    h('div', { class: 'login-field' }, h('label', { for: 'login-password' }, 'Password'), password),
    errorBox, submit);
  form.noValidate = false;

  let busy = false;
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    if (busy) return;
    busy = true;
    mount(errorBox);
    submit.disabled = true;
    submit.textContent = 'Signing in…';
    try {
      const { user } = await login(email.value.trim(), password.value);
      if (!user) throw new Error('Sign-in did not complete. Please try again.');
      onSuccess();
    } catch (err) {
      password.value = '';
      mount(errorBox, err.message);
    } finally {
      busy = false;
      submit.disabled = false;
      submit.textContent = 'Sign in';
    }
  });

  mount(container,
    h('div', { class: 'login-wrap' },
      h('div', { class: 'login-card' },
        h('div', { class: 'login-brand' },
          h('span', { class: 'brand-mark' }, icon('tooth', 20)),
          h('div', null, h('b', null, 'Sarah'), h('span', null, config.clinic.name))),
        h('h1', null, 'Sign in'),
        h('p', { class: 'login-sub' }, 'Clinic staff only.'),
        notice && h('div', { class: 'login-notice', role: 'status' }, notice),
        form)));

  email.focus();
}