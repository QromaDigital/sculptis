// Sculptis in a browser, a worker or Node. It takes the same requests as `sculptis serve`, with no server.
//   const s = await load(); const r = s.eval({ code: 'a = box(1, 1, 1)', format: 'glb' });  // { ok, status, headers, bytes, json }
const utf8 = new TextEncoder(), text = new TextDecoder();

/** source: a URL, bytes, a Response or a compiled WebAssembly.Module. */
export async function load(source = new URL('./sculptis.wasm', import.meta.url)) {
  source = await source;
  if (source instanceof URL && source.protocol === 'file:') source = await (await import('node:fs/promises')).readFile(source);
  if (source instanceof URL || typeof source === 'string') source = await fetch(source);
  if (typeof Response !== 'undefined' && source instanceof Response) {
    if (!source.ok) throw new Error(`sculptis.wasm: HTTP ${source.status}`);
    source = await source.arrayBuffer();
  }
  const module = source instanceof WebAssembly.Module ? source : await WebAssembly.compile(source);
  let wasm;
  const start = async () => { wasm = (await WebAssembly.instantiate(module, { env: { now: () => performance.now(), log: () => {} } })).exports; wasm.__wasm_call_ctors?.(); };
  await start();
  let broken = false;

  function request(method, path, body) {
    // After a crash the memory cannot be trusted, so the next request gets a new copy.
    if (broken || wasm.memory.buffer.byteLength > 2 ** 30) { wasm = new WebAssembly.Instance(module, { env: { now: () => performance.now(), log: () => {} } }).exports; wasm.__wasm_call_ctors?.(); broken = false; }
    const bytes = utf8.encode(`${method} ${path} HTTP/1.1\r\n\r\n${body === undefined ? '' : JSON.stringify(body)}`);
    let out;
    try {
      const p = wasm.room(bytes.length) >>> 0;
      if (!p) throw new WebAssembly.RuntimeError('out of memory');
      new Uint8Array(wasm.memory.buffer, p, bytes.length).set(bytes);
      const at = wasm.answer(p, bytes.length) >>> 0;
      const [head, headLength, data, length] = new Uint32Array(wasm.memory.buffer, at, 4);
      out = { head: text.decode(new Uint8Array(wasm.memory.buffer, head, headLength)), bytes: new Uint8Array(wasm.memory.buffer, data, length).slice() };
    } catch (e) {
      broken = true;
      if (!(e instanceof WebAssembly.RuntimeError || e instanceof RangeError)) throw e;
      out = { head: 'HTTP/1.1 500 Internal Server Error\r\nContent-Type: application/json', bytes: utf8.encode('{"ok":false,"error":"internal error"}') };
    }
    const [first, ...lines] = out.head.trim().split('\r\n');
    const headers = Object.fromEntries(lines.map((l) => [l.slice(0, l.indexOf(':')).toLowerCase(), l.slice(l.indexOf(':') + 1).trim()]));
    const status = Number(first.split(' ')[1]);
    return { ok: status === 200, status, headers, bytes: out.bytes, get text() { return text.decode(out.bytes); }, get json() { return JSON.parse(text.decode(out.bytes)); } };
  }
  return {
    request,
    /** { code, format, strict, dialect, size, part, unit, scene, assets: { name: base64 } } */
    eval: (options) => request('POST', '/v1/eval', options),
    /** { asset_base64, input_format, output_format, scale, yup, center_z0, decimate, target_faces, size, unit } */
    process: (options) => request('POST', '/v1/process', options),
    spec: (topic = '') => request('GET', `/spec?topic=${topic}`).text,
  };
}
