// Zero-dependency dev server: serves ./ and proxies backend routes to FastAPI so the
// browser sees one origin (the backend has no CORS middleware, and WebRTC needs a
// secure context — http://localhost qualifies).
//
//   BACKEND_URL=http://127.0.0.1:8000 PORT=5173 node serve.mjs
import http from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { extname, join, normalize, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(fileURLToPath(new URL('.', import.meta.url)));
const PORT = Number(process.env.PORT || 5173);
const BACKEND = new URL(process.env.BACKEND_URL || 'http://127.0.0.1:8000');
const PROXIED = ['/api', '/chat', '/health', '/patients', '/appointment-requests', '/docs', '/openapi.json'];
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.json': 'application/json', '.png': 'image/png', '.ico': 'image/x-icon' };

http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://x');
  if (PROXIED.some((p) => url.pathname === p || url.pathname.startsWith(p + '/'))) return proxy(req, res);

  let file = normalize(join(root, decodeURIComponent(url.pathname)));
  if (!file.startsWith(root)) { res.writeHead(403).end('Forbidden'); return; }
  try { if ((await stat(file)).isDirectory()) file = join(file, 'index.html'); } catch { /* handled below */ }
  const blocked = /(^|[\\/])(serve\.mjs|check\.mjs|docs|README\.md|\.env.*)([\\/]|$)/.test(file.slice(root.length));
  try {
    if (blocked) throw new Error('blocked');
    const body = await readFile(file);
    res.writeHead(200, { 'Content-Type': TYPES[extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store' }).end(body);
  } catch {
    res.writeHead(404, { 'Content-Type': 'text/plain' }).end('Not found');
  }
}).listen(PORT, () => console.log(`Sarah frontend  → http://localhost:${PORT}\nProxying backend → ${BACKEND.origin}  (${PROXIED.join(', ')})`));

function proxy(req, res) {
  const up = http.request({ host: BACKEND.hostname, port: BACKEND.port || 80, path: req.url, method: req.method, headers: { ...req.headers, host: BACKEND.host } }, (r) => {
    res.writeHead(r.statusCode, r.headers); r.pipe(res);
  });
  up.on('error', () => { if (!res.headersSent) res.writeHead(502, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ detail: `Backend unreachable at ${BACKEND.origin}` })); });
  req.pipe(up);
}
