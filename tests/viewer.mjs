// Dependency-free checks for the optional viewer and live CLI.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { get } from 'node:http';
import { Script, createContext } from 'node:vm';
import { enhance } from '../web/viewer.mjs';
import { load } from '../web/sculptis.mjs';

const engine = await load(), code = 'a = box(2,1,1)\nb = box(1,1,1) | move(2,0,0)';
const original = engine.eval({code,format:'html',scene:true,draft:true}).text, html = await enhance(original);
const scripts = s => [...s.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const [base, extra] = scripts(html);
assert.notEqual(base,scripts(original)[0]); assert.ok(extra);
assert.match(base,/motionScale\(now,active\)/); assert.match(base,/rough = sqrt/); assert.match(base,/normalMap/);
for (const script of [base,extra]) { new Script(script); assert.ok(html.includes("'sha256-"+createHash('sha256').update(script).digest('base64')+"'")); }
await assert.rejects(enhance(original.replace('function drawBatch(', 'function changed(')), /Expected Sculptis HTML/);
assert.match(html,/default-src 'none'/); assert.doesNotMatch(html,/unsafe-inline|unsafe-eval/);

// Test the actual governor with synthetic frame intervals, including idle gaps.
const governor = createContext({window:{}});
new Script(base.slice(base.indexOf('const motionScales='),base.indexOf('function frame(now)'))).runInContext(governor);
const scale = (now,active=true) => governor.motionScale(now,active);
let now=100;
assert.equal(scale(now),.7);
for(let i=0;i<6;i++) scale(now+=33);
assert.equal(scale(now+=33),.5);
assert.equal(scale(now+=16,false),1);
assert.equal(scale(now+=1000),.5);
for(let i=0;i<48;i++) scale(now+=16);
assert.equal(scale(now+=16),1);
const timing=governor.window.sculptisPerformance();
assert.ok(timing.samples<=120 && timing.p50===16 && timing.p99===33);
assert.equal(scale(now+=16,false),1);

// Exercise the companion's controls using the real viewer's vector math and a small stand-in
// for its DOM and renderer. Shader compilation and pixels still need a WebGL2 browser.
const els = [], ids = new Map();
class Element {
  style={}; children=[]; attrs={}; listeners={}; hidden=false; value=''; textContent='';
  setAttribute(k,v){this.attrs[k]=String(v);}
  append(...nodes){this.children.push(...nodes);}
  prepend(...nodes){this.children.unshift(...nodes);}
  add(n){this.append(n);}
  addEventListener(name,cb){this.listeners[name]=cb;}
  after(){}
  click(){this.onclick?.();}
}
const element = () => {const e=new Element();els.push(e);return e;};
const $ = id => { if(!ids.has(id)) ids.set(id,element());return ids.get(id);};
const canvas = $('view'); canvas.clientWidth=800; canvas.clientHeight=600;
const part = (name,x) => ({name,show:true,lo:[x,0,0],hi:[x+1,1,1],world:[1,0,0,0,0,1,0,0,0,0,1,0,x,0,0,1]});
const scene = {parts:[part('a',0),part('b',2)],clips:[],batches:[],lo:[0,0,0],hi:[3,1,1],mid:[1.5,.5,.5],rad:2};
let lastHit, focus, shaders=[];
const context=createContext({$,canvas,scene,document:{createElement:element,createElementNS:(ns)=>Object.assign(element(),{namespaceURI:ns})},Option:class{},gl:{},
  frame(){},draw(){},fit(){},play(){},prog:{}, FRAG:'in vec3 P;void main(){}',LINES:'in vec3 P;void main(){}',NONE:'void main(){}',
  program(v,f){shaders.push(f);return{};},VERT:'vertex',drawBatch(){},set(){},cast(s,eye,d){lastHit=eye;return{at:eye};},
  pick(x,y){return {at:[x,y,0]};},tap:{t:0},lastTap:null,ptr:new Map(),unit:x=>[x,'m'],playing:false,focusPart:n=>{focus=n;},size:()=> '1x1x1 m'});
// Original viewer math, not a second implementation.
const math=base.slice(base.indexOf('const add='),base.indexOf('function mul('));
new Script(math+extra).runInContext(context);
const button=t=>els.find(e=>e.textContent===t), byLabel=t=>els.find(e=>e.attrs['aria-label']===t);
const message=()=>els.find(e=>e.attrs.role==='status').textContent;
button('Measure').click();
for(const [x,y] of [[0,0],[3,4]]) { context.tap={t:0};canvas.listeners.pointerup({timeStamp:1,clientX:x,clientY:y,stopImmediatePropagation(){}}); }
assert.equal(message(),'Distance: 5 m');
button('Measure').click();
const assembled=JSON.stringify(scene.parts.map(n=>n.world));
button('Explode').click();assert.notEqual(JSON.stringify(scene.parts.map(n=>n.world)),assembled);
button('Explode').click();assert.equal(JSON.stringify(scene.parts.map(n=>n.world)),assembled);
const section=byLabel('Section plane');section.value='0';section.onchange();assert.equal(shaders.length,3);assert.ok(shaders.every(s=>s.includes('if(dot(cutPlane.xyz,P)>cutPlane.w)discard;')));
assert.ok(context.cast(scene,[3,0,0],[-1,0,0]));assert.ok(lastHit[0]<1.5);assert.equal(context.cast(scene,[3,0,0],[1,0,0]),null);
section.value='';section.onchange();button('Tour').click();byLabel('Next part').click();assert.equal(focus.name,'a');byLabel('Next part').click();assert.equal(focus.name,'b');

const dir=await mkdtemp(join(tmpdir(),'sculptis-view-'));
async function withView(file, test) {
  const child=spawn(process.execPath,[fileURLToPath(new URL('../bin/sculptis.mjs',import.meta.url)),'view',file],{stdio:['ignore','pipe','inherit']});
  try {
    const url=await new Promise((resolve,reject)=>{
      let buf='';const timer=setTimeout(()=>reject(new Error('View did not start')),10000);
      child.stdout.on('data',b=>{buf+=b;const match=buf.match(/http:\/\/127\.0\.0\.1:\d+/);if(match){clearTimeout(timer);resolve(match[0]);}});
      child.once('exit',()=>{clearTimeout(timer);reject(new Error('View exited'));});
    });
    await test(url,async()=>await(await fetch(url+'/state')).json(),async()=>await(await fetch(url+'/model')).text());
  } finally { if(child.exitCode===null){child.kill();await once(child,'exit');} }
}
try {
  const file=join(dir,'part.pipe');
  await writeFile(file,code);
  await withView(file,async(url,state,model)=>{
    assert.deepEqual(await state(),{rev:1,error:''});
    const first=await model();assert.ok(first.includes('Exploded display only'));
    await writeFile(file,'a = missing(1)');const failed=await state();assert.equal(failed.rev,1);assert.ok(failed.error);assert.equal(await model(),first);
    await writeFile(file,'a = box(3,2,1)');assert.deepEqual(await state(),{rev:2,error:''});assert.notEqual(await model(),first);
    assert.equal((await fetch(url+'/state',{method:'POST'})).status,403);
    assert.equal((await fetch(url+'/anything-else')).status,404);
    const hostile = await new Promise((resolve,reject)=>get(url+'/state',{headers:{Host:'example.invalid'}},res=>{res.resume();resolve(res.statusCode);}).on('error',reject));
    assert.equal(hostile,403);
  });

  const path=join(dir,'mesh.glb'), bytes=engine.eval({code,format:'glb',scene:true}).bytes;
  await writeFile(path,bytes);
  await withView(path,async(url,state,model)=>{
    assert.deepEqual(await state(),{rev:1,error:''});
    const first=await model();assert.match(first,/"name":"mesh"/);
    assert.deepEqual(await state(),{rev:1,error:''}); // no re-evaluation when unchanged
    await writeFile(path,'invalid');const failed=await state();assert.equal(failed.rev,1);assert.match(failed.error,/Not a GLB/);assert.equal(await model(),first);
    await writeFile(path,bytes);assert.deepEqual(await state(),{rev:2,error:''});assert.equal(await model(),first);
  });
} finally { await rm(dir,{recursive:true,force:true}); }
console.log('viewer: CSP, controls, script/GLB live reload and last-good model passed');
