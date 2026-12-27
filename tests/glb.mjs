// Direct GLB viewing retains the file's images and texcoords without remeshing.
import assert from 'node:assert/strict';
import { inflateRawSync } from 'node:zlib';
import { load } from '../web/sculptis.mjs';
import { embedGLB } from '../bin/glb.mjs';

const engine = await load(), template = engine.eval({code:'a=box(1)',format:'html',draft:true}).text;
const glb = Buffer.from(engine.eval({code:'a=box(1)|mat("walnut")',format:'glb'}).bytes);
const n = glb.readUInt32LE(12), json = JSON.parse(glb.toString('utf8',20,20+n));
const imageMaterial = json.materials.find(m => m.pbrMetallicRoughness?.baseColorTexture);
assert.ok(imageMaterial && json.images.length);
imageMaterial.normalTexture = {index:imageMaterial.pbrMetallicRoughness.baseColorTexture.index};
function build() {
  const raw = JSON.stringify(json), data = Buffer.from(raw.padEnd(Math.ceil(Buffer.byteLength(raw)/4)*4,' '));
  const head = Buffer.from(glb.subarray(0,20)), result = Buffer.concat([head,data,glb.subarray(20+n)]);
  result.writeUInt32LE(result.length,8); result.writeUInt32LE(data.length,12); return result;
}
const file = build(), name = '</script><script>alert(1)</script>';
const html = embedGLB(template,file,name), state = JSON.parse(html.match(/<script[^>]*id="saved"[^>]*>([\s\S]*?)<\/script>/)[1]);
assert.equal(state.name,name); assert.ok(!html.includes(name));
assert.deepEqual(inflateRawSync(Buffer.from(state.model,'base64')),file);
json.images[0].uri='https://example.invalid/texture.png';
assert.throws(()=>embedGLB(template,build(),'bad'),/embedded PNG\/JPEG/);
assert.throws(()=>embedGLB(template,Buffer.from('not a GLB'),'bad'),/Not a GLB/);
console.log('GLB: embedded base colour and normal maps preserved; external textures rejected');
