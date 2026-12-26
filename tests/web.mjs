// web.mjs: the web build gives the same answers as the program. node tests/web.mjs [PROGRAM]
import { execFileSync } from 'node:child_process'; import { readFileSync } from 'node:fs'; import { load } from '../web/sculptis.mjs';
const exe = process.argv[2] ?? 'build/sculptis.exe', s = await load(); let bad = 0;
const check = (name, got, want) => { if (JSON.stringify(got) !== JSON.stringify(want)) { bad++; console.log(`WRONG: ${name}: want ${JSON.stringify(want)}, got ${JSON.stringify(got)}`.slice(0, 400)); } };
const cases = readFileSync(new URL('./cases.sh', import.meta.url), 'utf8').split(/^t '/m).slice(1).map((c) => c.slice(0, c.indexOf("'"))).filter((c) => !/load|include|csv/.test(c));
for (const code of cases) {
  let want; try { want = JSON.parse(execFileSync(exe, ['eval', '--full', '--strict', '-'], { input: code, stdio: ['pipe', 'pipe', 'ignore'] })); } catch (e) { want = JSON.parse(e.stdout); }
  const got = s.eval({ code }).json; check(code, [got.ok, got.error, got.parts], [want.ok, want.error, want.parts]);
}
for (const [f, w] of [['glb', 'glTF'], ['3mf', 'PK'], ['png', '\u0089PNG'], ['step', 'ISO'], ['usdz', 'PK'], ['html', '<!DOCTYPE html>']]) { const r = s.eval({ code: 'a = box(2,1,1)', format: f, size: 64 }); check(f, [r.status, String.fromCharCode(...r.bytes.slice(0, w.length))], [200, w]); }
check('bad code', s.eval({ code: 'a = nothing(1)' }).status, 422); check('files', s.eval({ code: 'a = load("C:/x.glb")' }).status, 422); check('spec', s.spec('compact').includes('new ID'), true);
// Long and deeply nested scripts must not run out of stack.
for (const code of [`a = box(1,1,1)${'|move(1,0,0)'.repeat(500)}`, `x = ${'['.repeat(150)}1${']'.repeat(150)}\na = box(1,1,1)`]) check(code.slice(0, 40), s.eval({ code }).status, 200);
let t = performance.now(); for (let i = 0; i < 200; i++) s.eval({ code: 'a = box(1,1,1) | cut(cyl(0.2,2))', format: 'glb' }); console.log(`${((performance.now() - t) / 200).toFixed(2)} ms a request`);
console.log(`web: ${cases.length} scripts, ${bad} wrong`); process.exit(bad ? 1 : 0);
