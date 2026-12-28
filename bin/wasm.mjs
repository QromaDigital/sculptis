// A small host for the packaged WASM engine, not a second implementation of geometry.
import { readFileSync, realpathSync, lstatSync } from 'node:fs';
import { resolve, relative, isAbsolute, dirname, basename, extname } from 'node:path';
import { createInterface } from 'node:readline';
import { once } from 'node:events';
import { discover } from './discovery.mjs';
import { writeOutputs } from './output.mjs';
import { load } from '../web/sculptis.mjs';

const version = JSON.parse(readFileSync(new URL('../package.json', import.meta.url))).version;
const formats = 'glb gltf obj stl 3mf step stp ply off dxf svg png usda usdz dae amf x3d wrl vox html'.split(' ');
const err = message => { throw new Error(message); };
const list = x => Array.isArray(x) && x.every(v => typeof v === 'string') ? x : err('expected a list of strings');
const ext = path => extname(path).slice(1).toLowerCase();
const validSize = n => Number.isInteger(n) && n >= 16 && n <= 4096;
const empty = () => ({ code: '', dialect: 'pipe', assets: [] });

// Resolve actual locations, including symlinks. WASM only sees explicitly supplied assets.
function within(path, root, output = false) {
  const target = resolve(path);
  if (!root) return target;
  let actual;
  try { actual = realpathSync(target); }
  catch (e) {
    if (!output || e.code !== 'ENOENT') throw e;
    // A dangling symlink would otherwise escape the root when written.
    if (lstatSync(target, { throwIfNoEntry: false })) throw e;
    actual = resolve(realpathSync(dirname(target)), basename(target));
  }
  const from = relative(root, actual);
  if (from === '..' || from.startsWith('../') || from.startsWith('..\\') || isAbsolute(from)) err(`${path} is outside the folder this server may use`);
  return actual;
}
function assets(paths, root) {
  if (paths.length > 200) err('at most 200 assets');
  return Object.fromEntries(paths.map(asset => {
    const path = typeof asset === 'string' ? asset : asset.path;
    // Blood scripts use forward slashes; convert/inspect use a private virtual name.
    const name = typeof asset === 'string' ? (process.platform === 'win32' ? path.replaceAll('\\', '/') : path) : asset.name;
    return [name, readFileSync(within(path, root)).toString('base64')];
  }));
}
function response(r) {
  if (!r.ok) { let message = r.text; try { message = r.json.error || message; } catch {} err(message); }
  return r;
}
function spec(s, topic = '') {
  const topics = topic.split(/[ ,]+/).filter(Boolean);
  return [...new Set((topics.length ? topics : ['language']).flatMap(t => response(s.request('GET', `/spec?topic=${t === 'language' ? '' : t}`)).text.split('\n')))].join('\n');
}
function edit(code, edits) {
  if (!Array.isArray(edits)) err('edits must be [old, new] pairs');
  if (typeof edits[0] === 'string') edits = [edits];
  for (const pair of edits) {
    if (!Array.isArray(pair) || pair.length !== 2 || typeof pair[0] !== 'string' || !pair[0] || typeof pair[1] !== 'string') err('each edit must be [old, new]');
    const [old, next] = pair, i = code.indexOf(old);
    if (i < 0 || code.indexOf(old, i + old.length) >= 0) err('edit old text must occur exactly once; nothing was changed');
    code = code.slice(0, i) + next + code.slice(i + old.length);
  }
  return code;
}
function options(state, a, root) {
  if (a.size !== undefined && (Array.isArray(a.size) ? a.size.length !== 2 || a.size.some(x => !validSize(x)) : !validSize(a.size))) err('size goes from 16 to 4096');
  if (a.dialect && a.dialect !== state.dialect) err('dialect cannot change in the current scene');
  if (a.view && !['front', 'back', 'left', 'right', 'top', 'iso'].includes(a.view)) err('WASM view supports front, back, left, right, top and iso (not quad)');
  if (a.view && state.dialect === 'compact') err('WASM view requires the pipe dialect');
  return { code: state.code || '# empty scene', dialect: state.dialect, assets: assets(state.assets, root),
    strict: a.strict, scene: a.scene, part: a.part, size: a.size, unit: a.unit, fast: a.fast, draft: a.draft, preview: a.preview };
}
// The existing renderer supports these views in script; render-only additions never modify persistent code.
function renderCode(q, a) {
  const params = [];
  if (a.view) params.push(`view="${a.view}"`);
  if (a.spp !== undefined) {
    if (!Number.isInteger(a.spp) || a.spp < 1) err('bad sample count');
    params.push(`spp=${a.spp}`);
  }
  if (params.length && q.dialect === 'compact') err('WASM custom render options require pipe code');
  return q.code + (params.length ? `\nrender(${params})` : '');
}
// Each level starts from the original mesh, avoiding accumulated simplification error.
function lods(s, q, a, paths, root) {
  if (!Number.isInteger(a.lods) || a.lods < 2 || a.lods > 8) err('LOD levels must be 2 through 8');
  const ratio = a.ratio ?? .5;
  if (typeof ratio !== 'number' || !(ratio > 0 && ratio < 1)) err('LOD ratio must be between 0 and 1');
  if (paths.length !== 1 || ext(paths[0]) !== 'glb' || a.scene || q.dialect !== 'pipe' || !/^[a-zA-Z]\w*$/.test(a.part || '')) err('LODs need one GLB output, a named pipe part, and no --scene');
  const report = response(s.eval(q)).json, original = report.parts[a.part];
  if (!original?.watertight) err('LOD source must be a closed part');
  let name = 'sculptisLOD';
  while (Object.hasOwn(report.parts, name) || q.code.includes(name)) name += '_';
  const output = [], levels = [];
  for (let i = 0; i < a.lods; ++i) {
    const code = i ? q.code + '\n' + name + ' = ' + a.part + ' | decimate(' + ratio ** i + ')' : q.code;
    const part = i ? name : a.part;
    const r = i ? response(s.eval({ ...q, code, part })).json : report, mesh = r.parts[part];
    if (!mesh?.watertight || mesh.components !== original.components || mesh.genus !== original.genus || (i && mesh.tris >= levels[i-1].triangles)) err('Could not make closed, progressively lighter LOD ' + i + '; try fewer levels or a different ratio');
    const path = paths[0].slice(0, -4) + '.lod' + i + '.glb';
    const bytes = response(s.eval({ ...q, code, part, format: 'glb' })).bytes;
    output.push([within(path, root, true), bytes]);
    levels.push({ path, triangles: mesh.tris, volume: mesh.volume, warnings: r.warnings });
  }
  writeOutputs(output);
  return { ...report, written: levels.map(x => x.path), lods: levels };
}

async function run(s, state, a, paths, root, { images = true, textOnly = false, quiet = false } = {}) {
  const q = options(state, a, root);
  if (a.lods !== undefined) {
    const report = lods(s, q, a, paths, root);
    return { report, content: [{ type: 'text', text: JSON.stringify(report) }], q };
  }
  if (a.ratio !== undefined) err('ratio requires lods');
  const targets = paths.map(path => {
    const format = ext(path);
    if (!formats.includes(format)) err(`WASM cannot export .${format}`);
    return { path: within(path, root, true), format };
  });
  if (textOnly && !paths.length) return { text: response(s.eval({ ...q, format: 'text' })).text };
  // Each output runs the script again, so a quiet export needs no report of its own.
  const report = quiet && paths.length ? {} : response(s.eval(q)).json;
  const output = [], made = new Map();
  for (const { path, format } of targets) {
    if (!made.has(format)) {
      const code = format === 'png' ? renderCode(q, a) : q.code;
      const result = response(s.eval({ ...q, code, format }));
      made.set(format, format === 'html' && a.interactive ? await (await import('../web/viewer.mjs')).enhance(result.text) : result.bytes);
    }
    output.push([path, made.get(format), format]);
  }
  writeOutputs(output);
  report.written = paths.filter(p => ext(p) !== 'png');
  const content = [{ type: 'text', text: JSON.stringify(report) }];
  if (images) for (const [, bytes, format] of output) if (format === 'png') content.push({ type: 'image', mimeType: 'image/png', data: Buffer.from(bytes).toString('base64') });
  return { report, content, q };
}
const str = { type: 'string' }, bool = { type: 'boolean' }, strings = { type: 'array', items: str };
const shared = { part: str, scene: bool, strict: bool, dialect: { type: 'string', enum: ['pipe', 'compact'] }, size: { type: 'integer', minimum: 16, maximum: 4096 }, view: { type: 'string', enum: ['front','back','left','right','top','iso'] }, fast: bool, draft: bool, interactive: bool, spp: { type: 'integer', minimum: 1 }, assets: strings };
const tool = (name, description, properties, required = []) => ({ name, description, inputSchema: { type: 'object', properties, required } });
const tools = [
  tool('eval', 'Run or incrementally edit a persistent script, committing only successful evaluations. Supply file paths explicitly in assets.', { ...shared, code: str, edits: { type: 'array', items: strings }, out: strings }),
  tool('inspect', 'Read the language or scene report. part adds geometric features; lint returns basic diagnostics, not native craftsmanship checks.', { topic: str, part: str, lint: bool, query: { type: 'string', enum: ['operations','scene'] }, search: str, fields: strings }),
  tool('tx', 'Checkpoint, rollback, undo or reset the script.', { action: { type: 'string', enum: ['checkpoint','rollback','undo','reset'] }, tag: str }, ['action']),
  tool('export', 'Write one part or the scene to files; PNG also returns an image. For a named closed part, lods makes progressively lighter GLBs.', { ...shared, path: str, paths: strings, lods: { type: 'integer', minimum: 2, maximum: 8 }, ratio: { type: 'number', exclusiveMinimum: 0, exclusiveMaximum: 1 } }),
];
const pathsOf = a => [...(a.path ? [a.path] : []), ...list(a.out || []), ...list(a.paths || [])];
const said = text => [{ type: 'text', text }];
async function mcp(s, root) {
  let state = empty(), undo = [], marks = new Map(), cached;
  const historyLimit = 16 * 1024 * 1024;
  const total = states => states.reduce((n, x) => n + x.code.length, 0);
  const set = next => {
    undo.push(state);
    while (undo.length > 64 || total(undo) > historyLimit) undo.shift();
    state = next; cached = undefined;
  };
  async function call(name, a) {
    switch (name) {
      case 'eval': {
        const dialect = a.dialect || state.dialect;
        if (!['pipe','compact'].includes(dialect) || state.code && dialect !== state.dialect) err('reset the scene before changing dialect');
        if (a.code !== undefined && typeof a.code !== 'string' || !a.code && a.edits === undefined) err('eval needs code or edits');
        const code = [a.edits === undefined ? state.code : edit(state.code, a.edits), a.code || ''].filter(Boolean).join('\n');
        if (code.length > historyLimit) err('script too large');
        const next = { code, dialect, assets: [...new Set([...state.assets, ...list(a.assets || [])])] };
        const { content, report } = await run(s, next, a, pathsOf(a), root);
        set(next);
        if (!next.assets.length && a.strict !== false) cached = { ...report, written: [] };
        return content;
      }
      case 'inspect': {
        if (a.query === 'operations') return said(JSON.stringify(discover(s, a)));
        if (a.topic) return said(spec(s, a.topic));
        const q = options(state, a, root);
        if (!a.query && a.part && state.dialect === 'pipe') {
          if (!/^[a-zA-Z_]\w*$/.test(a.part)) err('part must be a script identifier');
          q.code += `\nfeatures(${a.part})`;
        }
        const report = cached && (!a.part || a.query) ? { ...cached } : response(s.eval(q)).json;
        if (!state.assets.length && !a.part && !cached) cached = { ...report };
        if (a.query) return said(JSON.stringify(discover(s, a, report)));
        if (a.lint) report.lint = 'Basic topology and script warnings only (native craftsmanship lint is unavailable in WASM)';
        return said(JSON.stringify(report));
      }
      case 'tx':
        switch (a.action) {
          case 'checkpoint': {
            const tag = a.tag || '', old = marks.get(tag);
            if (!old && marks.size >= 64 || total([...marks.values()]) - (old?.code.length || 0) + state.code.length > historyLimit) err('checkpoint limit reached');
            marks.set(tag, state); break;
          }
          case 'rollback': if (!marks.has(a.tag || '')) err('no checkpoint'); set(marks.get(a.tag || '')); break;
          case 'undo': if (!undo.length) err('nothing to undo'); state = undo.pop(); cached = undefined; break;
          case 'reset': set(empty()); break;
          default: err('unknown transaction action');
        }
        return said('ok');
      case 'export': {
        const paths = pathsOf(a);
        if (!paths.length) err('export needs path or paths');
        return (await run(s, { ...state, assets: [...new Set([...state.assets, ...list(a.assets || [])])] }, a, paths, root)).content;
      }
      default: err('unknown tool');
    }
  }
  for await (const line of createInterface({ input: process.stdin, crlfDelay: Infinity })) {
    if (!line.trim()) continue;
    let j, answer;
    try { if (Buffer.byteLength(line) > 16777216) err('message too long'); j = JSON.parse(line); }
    catch { answer = { error: { code: -32700, message: 'not JSON or message too long' } }; }
    if (!answer && (!j || typeof j !== 'object' || Array.isArray(j))) answer = { error: { code: -32600, message: 'invalid request' } };
    if (!answer && !Object.hasOwn(j, 'id')) continue;
    if (!answer) {
      let result;
      switch (j.method) {
        case 'initialize': result = { protocolVersion: '2024-11-05', capabilities: { tools: {} }, serverInfo: { name: 'sculptis', version } }; break;
        case 'ping': result = {}; break;
        case 'tools/list': result = { tools }; break;
        case 'tools/call':
          try { result = { content: await call(j.params?.name, j.params?.arguments || {}), isError: false }; }
          catch (e) { result = { content: said(e.message), isError: true }; }
          break;
        default: answer = { error: { code: -32601, message: 'unknown method' } };
      }
      answer ||= { result };
    }
    if (!process.stdout.write(JSON.stringify({ jsonrpc: '2.0', id: j?.id ?? null, ...answer }) + '\n')) await once(process.stdout, 'drain');
  }
}
const usage = `Sculptis ${version} (WASM)
sculptis eval|render|draw [--out FILE] [--asset FILE] [--json|--full] [-q] [--scene] [--part NAME]
  [--strict|--no-strict] [--size WxH] [--preview|--fast|--draft] [--view front|back|left|right|top|iso]
  [--lods N --ratio R --part NAME --out MODEL.glb]
  [--spp N] [--interactive] [--dialect pipe|compact] [--unit U] [--fs-root DIR] [script|-]
sculptis convert INPUT OUTPUT... [--from U] [--to U]   sculptis inspect FILE [--json]
sculptis mcp [--local|--fs-root DIR]   sculptis spec [topic]   sculptis version
sculptis view SCRIPT|MODEL.glb
WASM is single-threaded. Explicit --asset paths (MCP: assets) are needed for script file I/O.
MCP keeps up to 64 undo steps and 64 checkpoints (16M characters of each).
Native-only options (including quad, video, serve, ledger, and advanced lint) are not supported.`;
export async function main(argv) {
  const [command, ...args] = argv;
  if (['--version', '-V', 'version'].includes(command)) { console.log(`sculptis ${version}\nhttps://github.com/QromaDigital/sculptis`); return; }
  if (!command || ['help', '-h', '--help'].includes(command) || args.includes('--help')) { console.log(usage); return; }
  const s = await load();
  if (command === 'spec') { console.log(spec(s, args[0] === '--gbnf' ? 'gbnf' : args[0] === '--topic' ? args[1] || err('--topic needs a name') : args.join(' '))); return; }
  if (command === 'mcp') {
    if (args.length && !(args.length === 1 && args[0] === '--local') && !(args.length === 2 && args[0] === '--fs-root')) err('mcp accepts --local or --fs-root DIR');
    return mcp(s, args.length ? realpathSync(args[0] === '--local' ? process.cwd() : args[1]) : undefined);
  }
  if (!['eval','render','draw','inspect','convert','lint'].includes(command)) err(`${command} is not supported by WASM; see --help`);
  const a = {}, paths = [], files = [], supplied = [];
  let root, quiet = false, json = false, nofs = false, from, to;
  for (let i = 0; i < args.length; i++) {
    const flag = args[i], val = () => args[++i] ?? err(`${flag} needs a value`);
    if (['--out','-o','--render','--draw'].includes(flag)) paths.push(val());
    else if (flag === '--asset') supplied.push(val());
    else if (flag === '--fs-root') root = realpathSync(val());
    else if (flag === '--no-fs') nofs = true;
    else if (flag === '--from') from = val();
    else if (flag === '--to') to = val();
    else if (['--part','--view','--unit','-u','--dialect','-d'].includes(flag)) a[flag === '-u' ? 'unit' : flag === '-d' ? 'dialect' : flag.slice(2)] = val();
    else if (flag === '--size') { const dim = val().split('x').map(Number); if (dim.length > 2 || dim.some(x => !validSize(x))) err('size goes from 16 to 4096'); a.size = dim.length === 1 ? dim[0] : dim; }
    else if (flag === '--lods' || flag === '--ratio') a[flag.slice(2)] = Number(val());
    else if (flag === '--spp') { a.spp = Number(val()); if (!Number.isInteger(a.spp) || a.spp < 1) err('bad sample count'); }
    else if (['--fast','--draft','--preview','--scene','--strict','--no-strict','--interactive'].includes(flag)) a[flag === '--no-strict' ? 'strict' : flag.slice(2)] = flag !== '--no-strict';
    else if (['--json','--full'].includes(flag)) json = true;
    else if (['--quiet','-q'].includes(flag)) quiet = true;
    else if (flag.startsWith('-') && flag !== '-') err(`${flag} is not supported by WASM`);
    else files.push(flag);
  }
  if (command === 'convert') { paths.push(...files.splice(1)); if (a.scene === undefined) a.scene = true; }
  if (files.length > 1 || (command === 'convert' || command === 'inspect') && !files.length) err('expected one input file');
  if (command === 'convert' && !paths.length) err('convert needs an output file');
  if (command === 'render' && !paths.some(p => ext(p) === 'png')) err('render needs --out FILE.png');
  if (command === 'draw' && !paths.some(p => ext(p) === 'svg')) err('draw needs --out FILE.svg');
  if (a.dialect && !['pipe','compact'].includes(a.dialect)) err('dialect must be pipe or compact');
  if (a.lods !== undefined && command !== 'eval') err('--lods is for eval');
  const file = files[0] || '-';
  let code;
  if (file !== '-' && ext(file) !== 'pipe' && ['convert','inspect'].includes(command)) {
    if (nofs) err('reading assets is disabled');
    if (!'glb gltf obj stl 3mf ply off dxf svg usda usdz dae amf x3d wrl vox'.split(' ').includes(ext(file))) err('unsupported mesh input format');
    const name = basename(file).replace(/["'\\\r\n]/g, '_');
    supplied.push({ path: file, name });
    code = `load("${name}",parts=true${from ? ',from='+JSON.stringify(from) : ''}${to ? ',to='+JSON.stringify(to) : ''})`;
  } else code = readFileSync(file === '-' ? 0 : within(file, root), 'utf8');
  if (nofs && supplied.length) err('reading assets is disabled');
  const { report, text } = await run(s, { code, dialect: a.dialect || 'pipe', assets: supplied }, a, paths, root, { images: false, textOnly: !json && !quiet && command !== 'lint', quiet });
  if (text !== undefined) { console.log(text.trimEnd()); return; }
  if (command === 'lint') report.lint = 'Basic topology and script warnings only (native craftsmanship lint is unavailable in WASM)';
  if (!quiet && (json || a.lods !== undefined)) console.log(JSON.stringify(report));
  else if (!quiet) {
    console.log(`OK [${report.elapsed_ms.toFixed(2)}ms] parts=${Object.keys(report.parts).length}`);
    for (const [name, p] of Object.entries(report.parts)) console.log(`- ${name}: F=${p.faces} WT=${p.watertight ? 'ok' : 'NO'} vol=${p.volume} bbox=[${p.bbox_min}]..[${p.bbox_max}]`);
    for (const w of [...report.warnings, ...report.log]) console.log(w);
    if (report.lint) console.log(report.lint);
  }
}
