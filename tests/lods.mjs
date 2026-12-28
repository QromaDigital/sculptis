// Exercise the real CLI and MCP; all failure cases leave existing exports intact.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const entry = fileURLToPath(new URL('../bin/sculptis.mjs',import.meta.url));
const root = mkdtempSync(join(tmpdir(),'sculptis-lods-'));
const code = 'ball=icosphere(1,subdiv=4)';
function cli(args,input='',expected=0) {
  const out = spawnSync(process.execPath,[entry,'--wasm',...args],{cwd:root,input,encoding:'utf8',timeout:60000});
  assert.equal(out.status,expected,out.stderr || out.error?.message);
  return out.stdout;
}
try {
  const args=['eval','--json','--fs-root','.','--part','ball','--lods','4','--out','ball.glb','-'];
  const result=JSON.parse(cli(args,code));
  assert.deepEqual(result.lods.map(x=>x.triangles),[5120,2560,1280,640]);
  for (const [i,level] of result.lods.entries()) {
    assert.equal(level.path,'ball.lod'+i+'.glb');
    const found=JSON.parse(cli(['inspect','--json',level.path])).parts;
    const meshes=Object.values(found);
    assert.equal(meshes.length,1);
    assert.ok(meshes[0].watertight);
    assert.equal(meshes[0].tris,level.triangles);
    assert.ok(Math.abs(level.volume/result.lods[0].volume-1)<.06);
  }
  const old=readFileSync(join(root,'ball.lod0.glb'));
  for(const bad of [
    [...args.slice(0,-1),'--ratio','1','-'],
    args.map(x=>x==='4'?'9':x),
    args.map(x=>x==='ball.glb'?'../escape.glb':x),
    args.map(x=>x==='ball'?'unknown':x),
    [...args.slice(0,-1),'--scene','-'],
  ]) {
    cli(bad,code,1);
    assert.deepEqual(readFileSync(join(root,'ball.lod0.glb')),old);
  }
  mkdirSync(join(root,'occupied.glb'));
  writeFileSync(join(root,'old.glb'),'previous data');
  cli(['eval','--out','old.glb','--out','occupied.glb','-'],code,1);
  assert.equal(readFileSync(join(root,'old.glb'),'utf8'),'previous data');
  cli(['eval','--out','old.glb','--out','missing/part.glb','-'],code,1);
  assert.equal(readFileSync(join(root,'old.glb'),'utf8'),'previous data');
  cli(['eval','--out','old.glb','--out','old.glb','-'],code,1);
  assert.equal(readFileSync(join(root,'old.glb'),'utf8'),'previous data');
  cli(['eval','--out','old.glb','-'],code);
  assert.equal(readFileSync(join(root,'old.glb')).subarray(0,4).toString(),'glTF');
  assert.ok(!readdirSync(root).some(x=>x.startsWith('.sculptis-')));
  const rpc=(id,name,args)=>JSON.stringify({jsonrpc:'2.0',id,method:'tools/call',params:{name,arguments:args}});
  const batch=[rpc(1,'eval',{code}),rpc(2,'export',{part:'ball',path:'mcp.glb',lods:3,ratio:.6}),rpc(3,'inspect',{}),rpc(4,'export',{part:'ball',path:'../escape.glb',lods:2})].join('\n')+'\n';
  const [evaled,exported,inspected,escaped]=cli(['mcp','--local'],batch).trim().split('\n').map(x=>JSON.parse(x).result);
  assert.equal(evaled.isError,false); assert.equal(exported.isError,false);
  assert.ok(existsSync(join(root,'mcp.lod2.glb')));
  const report=JSON.parse(exported.content[0].text);
  assert.equal(report.lods.length,3);
  assert.deepEqual(JSON.parse(inspected.content[0].text).parts,JSON.parse(evaled.content[0].text).parts);
  assert.equal(escaped.isError,true);
  console.log('lods: closed progressively lighter exports, atomic staging and unchanged MCP state passed');
} finally {rmSync(root,{recursive:true,force:true});}
