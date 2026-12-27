// Tests against the shipped WASM spec and geometry reports, no mock engine required.
import assert from 'node:assert/strict';
import { load } from '../web/sculptis.mjs';
import { discover } from '../bin/discovery.mjs';

const engine = await load(), operations = search => discover(engine, { query: 'operations', search }).operations;
const names = operations().map(o => o.name);
assert(names.includes('box') && names.includes('map_surface') && names.includes('cbore_hole'));
assert.equal(new Set(names).size, names.length);
assert(!names.includes('rgb') && !names.includes('range'));
const box = operations('box').find(o => o.name === 'box');
assert.deepEqual(box.signatures[0].parameters.map(p => p.name), ['sx', 'sy', 'sz']);
assert(box.documentation.includes('box(sx,sy=sx,sz=sy)'));
assert(operations('shapes').some(o => o.name === 'nurbs'));
assert.deepEqual(operations('no_such_operation'), []);
const terrain = operations('terrain').find(o => o.name === 'terrain').signatures[0];
assert.deepEqual(terrain.parameters.find(p => p.name === 'falloff'), { syntax: 'falloff=0..0.5', name: 'falloff', minimum: 0, maximum: 0.5 });
assert.equal(terrain.parameters.find(p => p.name === 'res').default, 128);
const mapping = operations('map_surface').find(o => o.name === 'map_surface').signatures[0];
assert.deepEqual(mapping.parameters.find(p => p.name === 'mode').choices, ['project', 'wrap', 'radial']);
const light = operations('light').find(o => o.name === 'light').signatures[1];
assert(light.parameters.some(p => p.syntax === 'size=m|(w,h) area w across'));
const report = engine.eval({ code: 'units("mm")\na = box(10,20,30)\nb = box(1,2,3)' }).json;
assert.deepEqual(discover(engine, { query: 'scene' }, report).parts, report.parts);
assert.deepEqual(discover(engine, { query: 'scene', part: 'a', fields: ['volume', 'bbox_max'] }, report).parts, { a: { volume: 6000, bbox_max: [5,10,15] } });
assert.throws(() => discover(engine, { query: 'scene', part: 'missing' }, report), /no part/);
assert.throws(() => discover(engine, { query: 'scene', fields: ['constructor'] }, report), /no property/);
assert.throws(() => discover(engine, { query: 'scene' }, { ok: false, error: 'bad scene' }), /bad scene/);
console.log(`discovery: ${names.length} documented operations; scene queries pass`);
