#!/usr/bin/env node
// Use the packed native engine where available; everywhere else use the same engine in WASM.
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
const args = process.argv.slice(2);
const wasm = args[0] === '--wasm';
if (wasm) args.shift();
if (args[0] === 'view') {
  try { process.exitCode = await (await import('./view.mjs')).main(args.slice(1)); }
  catch (e) { console.error(`sculptis: ${e.message}`); process.exitCode = 1; }
} else if (!wasm && process.platform === 'win32' && process.arch === 'x64' && process.env.SCULPTIS_WASM !== '1') {
  const child = spawn(fileURLToPath(new URL('../build/sculptis.exe', import.meta.url)), args, { stdio: 'inherit' });
  process.on('SIGINT', () => {}); // Ctrl+C reaches the program itself.
  child.on('error', (e) => { console.error(`sculptis: ${e.message}`); process.exit(1); });
  child.on('exit', (code) => process.exit(code ?? 1));
} else {
  try { process.exitCode = await (await import('./wasm.mjs')).main(args); }
  catch (e) { console.error(`sculptis: ${e.message}`); process.exitCode = 1; }
}
