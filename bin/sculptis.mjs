#!/usr/bin/env node
// Starts the Windows program that comes with the npm package.
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
if (process.platform !== 'win32' || process.arch !== 'x64') {
  console.error("sculptis: the program runs on 64-bit Windows only. On other systems, import 'sculptis' in Node or a browser.");
  process.exit(1);
}
const child = spawn(fileURLToPath(new URL('../build/sculptis.exe', import.meta.url)), process.argv.slice(2), { stdio: 'inherit' });
process.on('SIGINT', () => {}); // Ctrl+C reaches the program itself; wait for it to finish.
child.on('error', (e) => { console.error(`sculptis: ${e.message}`); process.exit(1); });
child.on('exit', (code) => process.exit(code ?? 1));
