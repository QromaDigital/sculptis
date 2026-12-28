// A repeatable large-mesh benchmark without a browser or a native build.
import { load } from '../web/sculptis.mjs';
import { availableParallelism, cpus, totalmem } from 'node:os';
import { performance } from 'node:perf_hooks';

const count = Number(process.argv[2] || 4), reps = Number(process.argv[3] || 7);
if (!Number.isInteger(count) || count < 1 || count > 16 || !Number.isInteger(reps) || reps < 1 || reps > 100)
  throw new Error('Usage: node bench/portable.mjs [sphere copies 1..16] [repetitions 1..100]');
const start = performance.now(), engine = await load(), startup_ms = performance.now() - start;
const code = 'a=icosphere(1,subdiv=6)' + (count > 1 ? ' | array(' + count + ',(3,0,0))' : '');
const results = {};
for (const format of ['json','glb']) {
  const times = [];
  let size, triangles;
  for (let i = -1; i < reps; i++) {
    const then = performance.now(), result = engine.eval({ code, format });
    const ms = performance.now() - then;
    if (!result.ok) throw new Error(result.text);
    if (format === 'json') {
      const mesh = result.json.parts.a;
      if (!mesh.watertight || mesh.tris !== count * 81920) throw new Error('Unexpected benchmark geometry');
      triangles = mesh.tris;
    }
    size = result.bytes.length;
    if (i >= 0) times.push(ms);
  }
  times.sort((a,b)=>a-b);
  const p = v => +times[Math.ceil(times.length*v)-1].toFixed(2);
  results[format] = { triangles: triangles ?? count*81920, bytes:size, p50_ms:p(.5), p95_ms:p(.95), p99_ms:p(.99), peak_rss_kib:process.resourceUsage().maxRSS };
}
console.log(JSON.stringify({ platform:process.platform, arch:process.arch, node:process.version, cpu:cpus()[0]?.model,
  threads:availableParallelism?.() ?? cpus().length, ram_bytes:totalmem(), startup_ms:+startup_ms.toFixed(2), count,reps,results },null,2));
