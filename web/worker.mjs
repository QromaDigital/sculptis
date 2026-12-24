import { load } from './sculptis.mjs';
const engine = load();
onmessage = async ({ data: { id, options } }) => {
  try { const { ok, bytes, headers } = (await engine).eval(options); postMessage({ id, ok, bytes, headers }, [bytes.buffer]); }
  catch (e) { postMessage({ id, ok: false, bytes: new TextEncoder().encode(JSON.stringify({ error: String(e.message ?? e) })) }); }
};
