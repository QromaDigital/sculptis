// Optional browser inspection tools for the engine's existing self-contained HTML output.
// No changes to the native renderer or WASM. Both scripts are covered by the page's CSP.
export async function enhance(html) {
  const script = '(' + inspection.toString() + ')();';
  const crypto = globalThis.crypto || (await import('node:crypto')).webcrypto;
  const hash = async s => btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)))));
  const original = html.match(/<script>([\s\S]*?)<\/script>/);
  const policy = html.match(/script-src 'sha256-([A-Za-z0-9+/=]+)'(?=;)/);
  if (!original || !policy || !html.includes('id="saved"') || !original[1].includes('function drawBatch(') || await hash(original[1]) !== policy[1])
    throw new Error('Expected Sculptis HTML with its original viewer and content policy.');
  let base = original[1];
  const change = (before, after) => {
    if (!base.includes(before)) throw new Error('Unsupported Sculptis viewer version.');
    base = base.replace(before, () => after);
  };
  // Tune only moving frames, never idle or the exported model. Use refresh intervals,
  // not synchronous GPU readbacks; reset after pauses and move in discrete steps.
  change('function frame(now){', `const motionScales=[.5,.6,.7,.85,1], frameTimes=new Float32Array(120);
  let scaleIndex=2, goodFrames=0, slowFrames=0, prevMotion=0, sampleCount=0;
  function motionScale(now, active) {
    const ms=prevMotion ? now-prevMotion : 0;
    prevMotion=active ? now : 0;
    if(!active || !ms || ms>250) {goodFrames=slowFrames=0;return active?motionScales[scaleIndex]:1;}
    frameTimes[sampleCount++ % frameTimes.length]=ms;
    if(ms>23) {goodFrames=0;if(++slowFrames>=3){scaleIndex=Math.max(0,scaleIndex-1);slowFrames=0;}}
    else if(ms<18) {slowFrames=0;if(++goodFrames>=12){scaleIndex=Math.min(motionScales.length-1,scaleIndex+1);goodFrames=0;}}
    else {goodFrames=slowFrames=0;}
    return motionScales[scaleIndex];
  }
  window.sculptisPerformance=()=>{
    const samples=Array.from(frameTimes.slice(0,Math.min(sampleCount,frameTimes.length))).sort((a,b)=>a-b);
    const percentile=p=>samples.length?samples[Math.ceil(samples.length*p)-1]:null;
    return {samples:samples.length,p50:percentile(.5),p95:percentile(.95),p99:percentile(.99),motionScale:motionScales[scaleIndex]};
  };
  function frame(now) {`);
  change('const dpr=Math.min(devicePixelRatio||1,2),', `const active=playing||ptr.size||['yaw','pitch','dist','tan','aspect'].some(q=>Math.abs(goal[q]-cam[q])/(q==='dist'?goal.dist:1)>1e-4)||len(sub(goal.at,cam.at))/goal.dist>1e-4;
    const dpr=Math.min(devicePixelRatio||1,2)*motionScale(now,active),`);
  change('if(rest>1e-4)draw();else snap();', 'if(rest>1e-4)draw();else{snap();if(active&&!playing&&!ptr.size)draw();}');
  // Filament-style normal-derivative roughness filtering, plus optional glTF normal maps.
  change('uniform bool pat; uniform sampler2D map;', 'uniform bool pat, hasNormalMap; uniform sampler2D map, normalMap; uniform float normalScale;');
  change('float nv = clamp(dot(n, v),', `if (hasNormalMap) {
    vec3 dpdx = dFdx(P), dpdy = dFdy(P);
    vec2 dtdx = dFdx(T), dtdy = dFdy(T);
    float det = dtdx.x*dtdy.y - dtdx.y*dtdy.x;
    vec3 texNormal = texture(normalMap, T).xyz*2. - 1.;
    if (abs(det) > 1e-12) {
      vec3 tangent = (dpdx*dtdy.y-dpdy*dtdx.y)*sign(det);
      tangent -= n*dot(n,tangent);
      if (dot(tangent,tangent) > 1e-24) {
        tangent = normalize(tangent);
        vec3 bitangent = cross(n,tangent);
        if (dot(bitangent,(dpdy*dtdx.x-dpdx*dtdy.x)*sign(det)) < 0.) bitangent = -bitangent;
        texNormal.xy *= normalScale;
        vec3 mapped = mat3(tangent,bitangent,n)*texNormal;
        if (dot(mapped,mapped) > 1e-12) n = normalize(mapped);
      }
    }
  }
  float nv = clamp(dot(n, v),`);
  change('float f = (ior - 1.)', `vec3 dn1 = dFdx(n), dn2 = dFdy(n);
  rough = sqrt(min(1.,rough*rough+min(.3*(dot(dn1,dn1)+dot(dn2,dn2)),.18)));
  float f = (ior - 1.)`);
  change("pic:pic&&g.textures[pic.index].source,glass:", "pic:pic&&g.textures[pic.index].source,normal:(m.normalTexture?.texCoord||0)===0&&m.normalTexture?g.textures[m.normalTexture.index]?.source:undefined,normalScale:m.normalTexture?.scale??1,glass:");
  change('s.pics=[];', 's.pics=[];s.normals=[];const colors=new Set(s.batches.map(b=>b.p.mat.pic)),normals=new Set(s.batches.filter(b=>b.p.uv).map(b=>b.p.mat.normal));');
  change('const v=s.g.bufferViews[im.bufferView];', 'if(!colors.has(i)&&!normals.has(i))return;const v=s.g.bufferViews[im.bufferView];');
  change(`const t=s.pics[i]=gl.createTexture();s.texs.push(t);gl.activeTexture(gl.TEXTURE4);gl.bindTexture(gl.TEXTURE_2D,t);
gl.texImage2D(gl.TEXTURE_2D,0,gl.SRGB8_ALPHA8,gl.RGBA,gl.UNSIGNED_BYTE,b);gl.generateMipmap(gl.TEXTURE_2D);
gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);draw();`, `for(const [table,used,format] of [[s.pics,colors,gl.SRGB8_ALPHA8],[s.normals,normals,gl.RGBA8]])if(used.has(i)){
    const t=table[i]=gl.createTexture();s.texs.push(t);gl.activeTexture(gl.TEXTURE4);gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texImage2D(gl.TEXTURE_2D,0,format,gl.RGBA,gl.UNSIGNED_BYTE,b);gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  }b.close();draw();`);
  change('set(main,m.u);set(main,{pat:', 'const nm=b.p.uv&&s.normals[m.normal];gl.activeTexture(gl.TEXTURE5);gl.bindTexture(gl.TEXTURE_2D,nm||white);set(main,{normalMap:5,hasNormalMap:nm?1:0,normalScale:m.normalScale});set(main,m.u);set(main,{pat:');
  return html.replace(policy[0], "script-src 'sha256-" + await hash(base) + "' 'sha256-" + await hash(script) + "'")
    .replace(original[0], () => '<script>' + base + '</script><script>' + script + '</script>');
}

function inspection() {
  if (!gl) return;
  // Put a separate toolbar above the old one; no new framework or geometry copy.
  const bar = document.createElement('div');
  bar.className = 'card'; Object.assign(bar.style,{display:'flex',alignItems:'center',flexWrap:'wrap',justifyContent:'center',padding:'4px',maxWidth:'100%'});
  $('low').prepend(bar);
  const button = (title, action) => {
    const b = document.createElement('button'); b.textContent = title; b.onclick = action; bar.append(b); return b;
  };
  const measure = button('Measure', () => {
    if (!scene) return;
    measuring = !measuring; measure.setAttribute('aria-pressed', measuring);
    if (measuring) { if (tourIndex !== null) tour.click(); setExplode(0); play(false); }
    clearPoints(); message(measuring ? 'Pick two surface points' : ''); draw();
  });
  measure.setAttribute('aria-pressed', false);
  const section = document.createElement('select');
  section.setAttribute('aria-label', 'Section plane');
  for (const [name, value] of [['Section off', ''], ['Section X', 0], ['Section Y', 2], ['Section Z', 1]]) section.add(new Option(name, value));
  bar.append(section);
  const level = document.createElement('input'); level.type = 'range'; level.min = 0; level.max = 1; level.step = .01; level.value = .5;
  level.hidden = true; level.setAttribute('aria-label', 'Section position'); bar.append(level);
  const explode = button('Explode', () => {
    if (!scene) return;
    if (scene.clips.length || scene.batches.some(b => b.skin) || scene.parts.length < 2) return message('Explode requires a static assembly of multiple parts.');
    if (measuring) measure.click();
    setExplode(expanded ? 0 : .8);
  });
  explode.setAttribute('aria-pressed', false);
  const tour = button('Tour', () => {
    if (!scene) return;
    tourIndex = tourIndex === null ? -1 : null; tourStep(0);
  });
  const prev = button('‹', () => tourStep(-1)), next = button('›', () => tourStep(1));
  prev.setAttribute('aria-label', 'Previous part'); next.setAttribute('aria-label', 'Next part'); prev.hidden = next.hidden = true;
  const status = document.createElement('span'); status.setAttribute('role','status'); Object.assign(status.style,{padding:'0 8px',maxWidth:'100%',overflowWrap:'anywhere'}); status.hidden = true; bar.append(status);
  function message(text) { status.textContent = text; status.hidden = !text; }

  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('aria-hidden', 'true');
  Object.assign(svg.style,{position:'absolute',inset:0,width:'100%',height:'100%',pointerEvents:'none',overflow:'hidden'});
  canvas.after(svg);
  const shape = (name, attrs) => {
    const x = document.createElementNS(svg.namespaceURI, name);
    for (const [k, v] of Object.entries(attrs)) x.setAttribute(k, v);
    svg.append(x); return x;
  };
  const line = shape('line', {stroke:'#ef892b','stroke-width':1.5,'stroke-dasharray':'4 3'}),
    marks = Array.from({length:2}, () => shape('circle',{r:4,fill:'#ef892b',stroke:'white','stroke-width':1.5}));
  let points = [], measuring = false, expanded = false, tourIndex = null, plane = null, programs;
  function clearPoints() { points = []; line.style.display = 'none'; marks.forEach(m => m.style.display = 'none'); }
  clearPoints();
  const baseFrame = frame;
  frame = now => {
    baseFrame(now);
    if (!points.length) return;
    const eye = eyeOf(cam), f = mulv(dirOf(cam), -1), r = [Math.cos(cam.yaw), 0, -Math.sin(cam.yaw)], u = cross(r, f),
      w = canvas.clientWidth, h = canvas.clientHeight, t = halfTan(cam, aspect());
    svg.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
    const projected = points.map(p => {
      const q = sub(p, eye), d = dot(q, f);
      return d > 0 ? [(w + h * dot(q, r) / (d * t)) / 2, h * (1 - dot(q, u) / (d * t)) / 2] : null;
    });
    marks.forEach((m, i) => { const p = projected[i]; m.style.display = p ? '' : 'none'; if (p) { m.setAttribute('cx', p[0]); m.setAttribute('cy', p[1]); } });
    line.style.display = projected.length === 2 && projected.every(Boolean) ? '' : 'none';
    if (line.style.display !== 'none') projected.forEach((p,i) => { line.setAttribute('x'+(i+1),p[0]); line.setAttribute('y'+(i+1),p[1]); });
  };
  for (const e of ['pointerup','pointercancel']) canvas.addEventListener(e,draw);
  canvas.addEventListener('pointerup', e => {
    if (!measuring || !scene || !tap || e.timeStamp - tap.t >= 500) return;
    e.stopImmediatePropagation(); ptr.delete(e.pointerId); tap = lastTap = null;
    const h = pick(e.clientX, e.clientY);
    if (!h) { draw(); return; }
    if (points.length === 2) clearPoints();
    points.push(h.at);
    if (points.length === 2) { const d = unit(len(sub(points[1], points[0]))); message('Distance: ' + (+d[0].toPrecision(6)) + ' ' + d[1]); }
    else message('Pick the second point');
    draw();
  }, true);
  for (const [id,event] of [['play','click'],['scrub','input'],['clip','change']])
    $(id).addEventListener(event, () => { if (measuring) measure.click(); }, true);

  // The clipping uniform is used in the actual triangle, wire and shadow passes,
  // and the picking ray is clipped to the same kept half-space.
  const originalBatch = drawBatch, originalCast = cast, applied = new WeakMap();
  const clipped = source => source.replace('void main()', 'uniform vec4 cutPlane; void main()').replace(/void main\(\)\s*\{/, '$& if(dot(cutPlane.xyz,P)>cutPlane.w)discard;');
  function useSection() {
    if (!scene) return;
    if (section.value !== '' && !programs) {
      const original = [prog.main, prog.line, prog.depth];
      const next = [FRAG, LINES, NONE.replace('void main()', 'in vec3 P; void main()')].map(f => program(VERT, clipped(f)));
      programs = {original, next};
    }
    const enabled = section.value !== '';
    level.hidden = !enabled;
    if (programs) [prog.main, prog.line, prog.depth] = enabled ? programs.next : programs.original;
    plane = null;
    if (enabled) {
      const k = +section.value, sign = k === 2 ? -1 : 1, v = sign > 0 ? +level.value : 1 - level.value;
      plane = [0,0,0, sign * (scene.lo[k] + v * (scene.hi[k] - scene.lo[k]))]; plane[k] = sign;
    }
    clearPoints(); if (measuring) message('Pick two surface points');
    scene.dirty = true; draw();
  }
  drawBatch = (p, b, lines) => { if (plane && applied.get(p) !== plane) { set(p, {cutPlane:plane}); applied.set(p,plane); } originalBatch(p,b,lines); };
  cast = (s, eye, d, anyHit = false) => {
    if (!plane || s !== scene) return originalCast(s,eye,d,anyHit);
    const a = dot(plane, eye) - plane[3], b = dot(plane, d);
    // Starting on the discarded side: skip up to the plane instead of accepting an invisible near hit.
    if (a > 0) { if (b >= 0) return null; eye = add(eye,d,-a/b + scene.rad*1e-8); }
    const hit = originalCast(s,eye,d,false);
    if (hit && dot(plane,hit.at) <= plane[3]+scene.rad*1e-7) return anyHit ? true : hit;
    return null;
  };
  section.onchange = level.oninput = useSection;
  canvas.addEventListener('webglcontextrestored', () => { programs = null; useSection(); });

  function setExplode(amount) {
    if (!scene || expanded === !!amount) return;
    const s = scene;
    if (amount) {
      if (s.clips.length || s.batches.some(b => b.skin)) return;
      const mid = s.mid;
      s.assembly = {lo:s.lo,hi:s.hi,mid:s.mid,rad:s.rad};
      s.parts.forEach((n,i) => {
        const center = mulv(add(n.lo,n.hi),.5), d = sub(center,mid);
        const offset = mulv(len(d) > s.rad*.01 ? norm(d) : [Math.cos(i*2.4),0,Math.sin(i*2.4)], amount*s.rad);
        n.assembled = [n.world,n.lo,n.hi]; n.world = n.world.slice();
        for (let j=0;j<3;j++) n.world[12+j] += offset[j];
        n.lo = add(n.lo,offset); n.hi = add(n.hi,offset);
      });
      s.lo = s.lo.slice(); s.hi = s.hi.slice();
      for (const n of s.parts) for (let i=0;i<3;i++) { s.lo[i]=Math.min(s.lo[i],n.lo[i]); s.hi[i]=Math.max(s.hi[i],n.hi[i]); }
      s.mid = mulv(add(s.lo,s.hi),.5); s.rad = Math.max(len(sub(s.hi,s.lo))/2,1e-6);
    } else {
      s.parts.forEach(n=>{ [n.world,n.lo,n.hi]=n.assembled; delete n.assembled; });
      Object.assign(s,s.assembly); delete s.assembly;
    }
    expanded = !!amount; explode.setAttribute('aria-pressed', expanded);
    clearPoints(); s.dirty = true; useSection(); fit(s.lo,s.hi);
    message(expanded ? 'Exploded display only; exports are unchanged.' : '');
  }
  function tourStep(move) {
    const active = tourIndex !== null;
    tour.setAttribute('aria-pressed',active); prev.hidden = next.hidden = !active;
    if (!active) { message(''); if (scene) $('frame').click(); return; }
    if (measuring) measure.click();
    if (playing) play(false);
    const parts = scene.parts.filter(n=>n.show);
    tourIndex = Math.max(-1,Math.min(parts.length-1,tourIndex+move));
    prev.disabled = tourIndex < 0; next.disabled = tourIndex >= parts.length-1;
    if (tourIndex < 0) { $('frame').click(); message('Overview · ' + parts.length + ' visible parts'); }
    else { const n=parts[tourIndex]; focusPart(n); message((tourIndex+1)+' / '+parts.length+' · '+n.name+' · '+size(n)); }
  }
}
