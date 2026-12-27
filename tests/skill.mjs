// Test the documented agent recipes against the bundled engine.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { load } from '../web/sculptis.mjs';

const s = await load();
const recipes = [...readFileSync(new URL('../skills/sculptis/SKILL.md', import.meta.url), 'utf8').matchAll(/```pipe\n([\s\S]*?)```/g)].map(m => m[1]);
assert.equal(recipes.length, 3);
for (const code of recipes) {
  const r = s.eval({ code });
  assert.ok(r.ok, r.text);
  assert.ok(Object.values(r.json.parts).every(p => p.watertight));
  assert.deepEqual(r.json.warnings, []);
}
for (const format of ['step', '3mf']) assert.ok(s.eval({ code: recipes[0], format }).ok);
for (const view of ['front', 'right', 'top', 'iso']) {
  const r = s.eval({ code: recipes[0] + `\nrender(view="${view}")`, format: 'png', draft: true, size: 96 });
  assert.ok(r.ok, r.text);
  assert.equal(r.headers['content-type'], 'image/png');
}
const product = s.eval({ code: recipes[1], format: 'png', size: 96 });
assert.ok(product.ok);
assert.equal(product.headers['content-type'], 'image/png');
const glb = s.eval({ code: recipes[2], format: 'glb', scene: true });
assert.ok(glb.ok);
const n = new DataView(glb.bytes.buffer).getUint32(12, true);
assert.ok(JSON.parse(new TextDecoder().decode(glb.bytes.slice(20, 20 + n))).animations.length);
console.log('skill: CAD, draft views, product and animated GLB passed');
