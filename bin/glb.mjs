// Open a self-contained GLB without passing it through the mesh importer,
// which currently drops its embedded image textures.
import { deflateRawSync } from 'node:zlib';

export function embedGLB(html, bytes, name) {
  const b = Buffer.from(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (b.length < 28 || b.toString('ascii', 0, 4) !== 'glTF' || b.readUInt32LE(4) !== 2 || b.readUInt32LE(8) !== b.length)
    throw new Error('Not a GLB 2.0 file');
  const n = b.readUInt32LE(12), at = 28 + n;
  if (n % 4 || at > b.length || b.toString('ascii', 16, 20) !== 'JSON' || b.readUInt32LE(at - 4) !== 0x004e4942 || b.readUInt32LE(at - 8) !== b.length - at)
    throw new Error('Expected a self-contained GLB with JSON and binary chunks');
  const g = JSON.parse(b.toString('utf8', 20, 20 + n));
  const natural = v => Number.isSafeInteger(v) && v >= 0;
  if (g.buffers?.length !== 1 || g.buffers[0].uri || g.buffers[0].byteLength > b.length - at ||
      g.images?.some(i => i.uri || !g.bufferViews?.[i.bufferView] || !['image/png','image/jpeg'].includes(i.mimeType)))
    throw new Error('Viewer supports embedded PNG/JPEG textures and one binary buffer only');
  if (g.accessors?.some(a => a.sparse || !natural(a.count) || !g.bufferViews?.[a.bufferView] || !natural(a.byteOffset ?? 0) || a.count > b.length - at) || g.bufferViews?.some(v => v.buffer !== 0 || v.extensions?.EXT_meshopt_compression ||
      !natural(v.byteOffset ?? 0) || !natural(v.byteLength) || (v.byteOffset || 0) + v.byteLength > b.length - at) || g.meshes?.some(m => m.primitives.some(p => (p.mode ?? 4) !== 4 || p.extensions?.KHR_draco_mesh_compression)))
    throw new Error('Viewer supports uncompressed triangle meshes without sparse accessors');
  if (!g.nodes?.some(n => n.mesh !== undefined)) throw new Error('GLB has no mesh nodes');
  const saved = /(<script[^>]*id="saved"[^>]*>)[\s\S]*?(<\/script>)/;
  if (!saved.test(html)) throw new Error('Sculptis viewer template is invalid');
  const state = JSON.stringify({ name, parts: {}, warnings: [], hints: { ground: [.6,.6,.62] }, model: deflateRawSync(b).toString('base64') })
    .replaceAll('<', '\\u003c');
  return html.replace(saved, (_, start, end) => start + state + end);
}
