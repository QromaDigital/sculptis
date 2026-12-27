// A documentation-derived catalogue: the engine's own spec remains the single source of truth.
function split(s, separator) {
  let start = 0, depth = 0, quote = '', out = [];
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (quote) { if (c === '\\') i++; else if (c === quote) quote = ''; }
    else if (c === '"') quote = c;
    else if ('(['.includes(c)) depth++;
    else if (')]'.includes(c)) depth--;
    else if (!depth && c === separator) { out.push(s.slice(start, i).trim()); start = i + 1; }
  }
  return [...out, s.slice(start).trim()];
}

function parameter(syntax) {
  const p = { syntax }, m = /^(\w+)(?:=(.*))?$/.exec(syntax);
  if (m) {
    p.name = m[1];
    const value = m[2], range = /^(-?\d+(?:\.\d+)?)\.\.(-?\d+(?:\.\d+)?)$/.exec(value);
    if (range) [p.minimum, p.maximum] = range.slice(1).map(Number);
    else if (value && /^\w+(?:\|\w+)+$/.test(value)) p.choices = value.split('|');
    else if (value && /^(?:-?\d+(?:\.\d+)?|true|false|"[^"]*")$/.test(value)) p.default = JSON.parse(value);
  }
  return p;
}

function catalogue(spec) {
  const operations = new Map();
  let topic = 'language', example = false;
  for (let line of spec.split('\n')) {
    line = line.trim();
    if (line.startsWith('@')) { topic = line.slice(1); example = false; continue; }
    if (line.startsWith('Example')) example = true;
    if (example || ['cli', 'compact', 'gbnf'].includes(topic)) continue;
    line = line.replace(/^(?:Ops|Checks|2D|Blends|Mend|Points|Read|Script|Colour|More shapes|Notes):\s*/, '').replace(/^def |^(?:part|sketch|detail) \| /, '');
    if (!/^\w+\(|^assert /.test(line)) continue;
    // A colon outside argument lists starts prose, not another signature.
    line = split(line, ':')[0];
    const calls = /\b([a-z][a-z_0-9]*)\(/g;
    for (let match; (match = calls.exec(line));) {
      const name = match[1], start = match.index + match[0].length;
      let depth = 1, end = start, quote = false;
      for (; end < line.length; end++) {
        const c = line[end];
        if (quote && c === '\\') { end++; continue; }
        if (c === '"') quote = !quote;
        else if (!quote && c === '(') depth++;
        else if (!quote && c === ')' && --depth === 0) break;
      }
      if (depth) break;
      calls.lastIndex = end + 1; // Skip nested calls/tuples.
      const args = line.slice(start, end);
      const signature = `${name}(${args})`;
      const entries = operations.get(name) ?? [];
      if (!entries.some(e => e.signature === signature)) entries.push({ topic, signature, parameters: args ? split(args, ',').map(parameter) : [] });
      operations.set(name, entries);
      if (topic === 'stdlib') break; // Only the declaration, not its implementation.
    }
  }
  return operations;
}

const catalogues = new WeakMap();
export function discover(engine, { query, search = '', part, fields }, report) {
  if (query === 'operations') {
    let ops = catalogues.get(engine);
    if (!ops) { ops = catalogue(engine.spec('all')); catalogues.set(engine, ops); }
    if (typeof search !== 'string') throw new Error('search must be text');
    const key = search.trim().toLowerCase(), operations = [];
    for (const [name, signatures] of ops) {
      const topics = [...new Set(signatures.map(s => s.topic))];
      if (!key || name.includes(key) || topics.some(t => t.includes(key))) {
        operations.push(key ? { name, signatures, ...(name === key ? { documentation: engine.spec(name) } : {}) } : { name, topics });
      }
    }
    return { operations };
  }
  if (query !== 'scene') throw new Error('query must be operations or scene');
  if (!report?.ok) throw new Error(report?.error ?? 'no scene report');
  if (fields !== undefined && (!Array.isArray(fields) || fields.some(f => typeof f !== 'string'))) throw new Error('fields must be a list of property names');
  // Select from the engine report itself; do not infer geometry or expose arbitrary paths.
  if (part !== undefined && !Object.hasOwn(report.parts, part)) throw new Error(`no part '${part}'`);
  const parts = Object.fromEntries(Object.entries(report.parts).filter(([name]) => part === undefined || name === part).map(([name, data]) => {
    if (!fields) return [name, data];
    return [name, Object.fromEntries(fields.map(f => {
      if (!Object.hasOwn(data, f)) throw new Error(`no property '${f}' on part '${name}'`);
      return [f, data[f]];
    }))];
  }));
  return { parts, lights: report.lights, warnings: report.warnings };
}
