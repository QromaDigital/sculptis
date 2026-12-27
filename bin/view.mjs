import { createServer } from 'node:http';
import { readFile, stat } from 'node:fs/promises';
import { basename, extname } from 'node:path';
import { once } from 'node:events';
import { createHash } from 'node:crypto';
import { load } from '../web/sculptis.mjs';
import { enhance } from '../web/viewer.mjs';
import { embedGLB } from './glb.mjs';

// A local-only live view of a script or GLB. No file service, no dependency, no changes to the engine.
const css = ':root{color-scheme:light dark}body{margin:0;display:grid;grid-template-rows:auto 1fr;height:100dvh;font:14px system-ui}p{margin:0;padding:6px 12px;white-space:pre-wrap;overflow-wrap:anywhere}iframe{border:0;width:100%;height:100%}';
const script = `let rev=0;async function tick(){try{const s=await(await fetch('/state',{cache:'no-store'})).json();document.querySelector('p').textContent=s.error||'Live · saving the file updates this view';if(s.rev!==rev){rev=s.rev;document.querySelector('iframe').src='/model?v='+rev}}catch{document.querySelector('p').textContent='Viewer disconnected'}finally{setTimeout(tick,1000)}}tick()`;
const hash = s => "'sha256-" + createHash('sha256').update(s).digest('base64') + "'";
const page = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Sculptis live</title><style>${css}</style><p role="status">Loading…</p><iframe title="3D model" sandbox="allow-scripts allow-downloads"></iframe><script>${script}</script></html>`;

export async function main(args) {
  if (args.includes('--help') || args.includes('-h')) { console.log('sculptis view SCRIPT|MODEL.glb [--port N] (local live browser view; Ctrl+C to stop)'); return; }
  const [file, flag, raw] = args;
  const port = flag === '--port' ? Number(raw) : 0;
  if (!file || args.length !== (flag ? 3 : 1) || (flag && flag !== '--port') || !Number.isInteger(port) || port < 0 || port > 65535)
    throw new Error('Usage: sculptis view SCRIPT|MODEL.glb [--port N]');
  const glb = extname(file).toLowerCase() === '.glb';
  await stat(file); // fail early for a typo
  const engine = await load();
  const template = glb ? await enhance(engine.eval({code:'a = box(1,1,1)',format:'html',draft:true}).text) : null;
  let stamp, last, html = '', error = '', rev = 0, updating;
  async function refresh() {
    if (updating) return updating;
    updating = (async () => {
      let current;
      try {
        if (glb) {
          const s = await stat(file), next = [s.ino,s.size,s.mtimeMs,s.ctimeMs].join(':');
          if (next === stamp) return;
          current = await readFile(file); stamp = next;
          if (last && current.equals(last)) return;
        } else {
          current = await readFile(file, 'utf8');
          if (current === last) return;
        }
      } catch (e) { error = e.message; last = stamp = undefined; return; }
      last = current;
      try {
        if (glb) html = embedGLB(template,current,basename(file,extname(file)));
        else {
          const result = engine.eval({ code:current, format:'html', scene:true, draft:true, size:320 });
          if (!result.ok) { error = result.json.error; return; }
          html = await enhance(result.text);
        }
        error = ''; rev++;
      } catch (e) { error = e.message; }
    })();
    try { await updating; } finally { updating = null; }
  }

  const server = createServer(async (req, res) => {
    const send = (status, type, body, headers = {}) => {
      res.writeHead(status, { 'Content-Type':type, 'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff', ...headers }); res.end(body);
    };
    if (req.method !== 'GET' || req.headers.host !== '127.0.0.1:' + server.address().port)
      return send(403, 'text/plain', 'Local GET requests only.');
    const path = req.url.split('?')[0];
    if (path === '/') return send(200,'text/html; charset=utf-8',page,{
      'Content-Security-Policy':`default-src 'none'; script-src ${hash(script)}; style-src ${hash(css)}; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`
    });
    if (path === '/state') {
      await refresh();
      return send(200, 'application/json', JSON.stringify({ rev, error }));
    }
    if (path === '/model' && html) return send(200,'text/html; charset=utf-8',html);
    return send(404,'text/plain','Not found.');
  });
  server.listen(port,'127.0.0.1'); await once(server,'listening');
  console.log('Sculptis live: http://127.0.0.1:' + server.address().port + '/ (Ctrl+C to stop)');
}
