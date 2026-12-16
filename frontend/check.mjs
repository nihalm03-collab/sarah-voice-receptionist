// Cross-platform syntax check (Windows PowerShell, CMD, macOS, Linux). No dependencies.
import { readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';

const files = ['serve.mjs', 'check.mjs'];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (p.endsWith('.js') || p.endsWith('.mjs')) files.push(p);
  }
})('src');

let bad = 0;
for (const f of files) {
  const r = spawnSync(process.execPath, ['--check', f], { encoding: 'utf8' });
  if (r.status !== 0) { bad++; console.error(`FAIL ${f}\n${r.stderr}`); }
}
console.log(bad ? `${bad} file(s) failed` : `OK: ${files.length} files passed the syntax check`);
process.exit(bad ? 1 : 0);
