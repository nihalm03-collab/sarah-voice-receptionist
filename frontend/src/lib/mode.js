// Demo mode swaps the API layer for clearly-labelled sample data (src/mocks).
// It is OFF by default and only turned on explicitly by the user.
const KEY = 'sarah.demo';
export function isDemo() {
  try {
    const q = new URLSearchParams(location.search).get('demo');
    if (q === '1') localStorage.setItem(KEY, '1');
    if (q === '0') localStorage.removeItem(KEY);
    return localStorage.getItem(KEY) === '1';
  } catch { return new URLSearchParams(location.search).get('demo') === '1'; }
}
export function setDemo(on) {
  try { on ? localStorage.setItem(KEY, '1') : localStorage.removeItem(KEY); } catch { /* storage unavailable */ }
  location.reload();
}
