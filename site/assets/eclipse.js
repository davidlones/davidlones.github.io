// Shared visualizer. All signals stay in this browser.
'use strict';
const $ = id => document.getElementById(id);
const audio = document.querySelector('audio');
const canvas = $('classic');
const ctx = canvas.getContext('2d');
const tau = Math.PI * 2;
const clamp = n => Math.max(0, Math.min(1, n));
const mean = values => values.reduce((a,b) => a+b, 0) / values.length;
const bins = new Uint8Array(1024), samples = new Float32Array(2048);
const bands = new Float32Array(16);
const channels = Array.from({length:3}, () => ({flash:0, energy:0}));
let waiting = false;
let transient = EclipseOrb.processor();
let ac, analyser, player, input, stream, url, generation = 0;
let source = 'preview', level = 0, frozen = matchMedia('(prefers-reduced-motion: reduce)').matches;

function reset() {
  generation++;
  waiting = false;
  transient = EclipseOrb.processor();
  releaseTap();
  stream?.getTracks().forEach(track => track.stop());
  input?.disconnect();
  input = stream = null;
  audio.pause();
  audio.removeAttribute('src');
  audio.load();
  audio.hidden = true;
  if (url) URL.revokeObjectURL(url);
  url = null;
  source = 'preview';
  $('mic').textContent = 'Microphone';
  $('status').textContent = 'Silent preview · Audio stays on this device';
}
async function start(file) {
  reset();
  const token = generation;
  try {
    if (!ac) {
      ac = new (window.AudioContext || window.webkitAudioContext)();
      analyser = ac.createAnalyser();
      analyser.fftSize = samples.length;
      analyser.smoothingTimeConstant = .6;
      player = ac.createMediaElementSource(audio);
      player.connect(ac.destination);
      player.connect(analyser);
    }
    await ac.resume();
    if (token !== generation) return;
    if (file) {
      source = 'file';
      audio.src = url = URL.createObjectURL(file);
      audio.hidden = false;
      $('status').textContent = file.name;
      attach(player);
      await audio.play();
    } else {
      $('status').textContent = 'Waiting for microphone permission…';
      const live = await navigator.mediaDevices.getUserMedia({audio:{channelCount:{ideal:2},echoCancellation:false,noiseSuppression:false,autoGainControl:false}});
      if (token !== generation) return live.getTracks().forEach(track => track.stop());
      stream = live;
      input = ac.createMediaStreamSource(live);
      attach(input); input.connect(analyser); // No microphone connection to speakers.
      live.getAudioTracks()[0].onended = () => { if (token === generation) reset(); };
      source = 'mic';
      $('mic').textContent = 'Stop mic';
      $('status').textContent = 'Microphone active · Local analysis only';
    }
  } catch (err) {
    if (token !== generation) return;
    if (file && url && err.name === 'NotAllowedError') {
      $('status').textContent = 'Press play to start the file.';
      return;
    }
    reset();
    $('status').textContent = file ? 'Unable to play this file. Try another format.' : 'Microphone unavailable. Check browser permissions.';
  }
}
$('pick').onclick = () => $('file').click();
$('file').onchange = e => {
  if (e.target.files.length) start(e.target.files[0]);
  e.target.value = '';
};
$('mic').onclick = () => stream ? reset() : start();
$('demo').onclick = reset;
window.addEventListener('pagehide', reset);
document.addEventListener('visibilitychange', () => {
  if (document.hidden && (stream || source === 'preview')) reset();
});

function analyse(t) {
  let rms = 0;
  if (source === 'still') bands.fill(0);
  else if (source === 'host') {
    rms=(signal.l.rms+signal.r.rms)/2; bands.set(energy);
  } else if (source === 'preview') {
    for (let i=0; i<16; i++) bands[i] = .32 + .22*Math.sin(t*1.7+i*.6) + .12*Math.cos(t*3-i);
    rms = .1 + .055*Math.sin(t*1.7) + .025*Math.cos(t*3);
  } else {
    analyser.getFloatTimeDomainData(samples);
    analyser.getByteFrequencyData(bins);
    for (const x of samples) rms += x*x;
    rms = Math.sqrt(rms/samples.length);
    // Approximate Quartz's spectrum input with logarithmic Web Audio bins.
    let first = 1;
    for (let i=0; i<16; i++) {
      const last = Math.max(first+1, Math.round(bins.length ** ((i+1)/16)));
      bands[i] = mean(bins.subarray(first,last))/255;
      first = last;
    }
  }
  // SOL floating orb envelope.
  level += .16*(rms-level);
  const levels = channels.map((_,i) => mean(bands.subarray(i*5, i===2 ? 16 : i*5+5)));
  const pins = transient(levels);
  channels.forEach((c,i) => {
    c.flash = Math.max(c.flash*.85, clamp(pins[i]));
    c.energy = clamp(levels[i]**.85 + .45*c.flash);
    c.quartz = clamp(pins[i]*2.8);
  });
  return clamp(level*4.2)**.72;
}

const stars = Array.from({length:850}, () => [Math.random()-.5, Math.random()-.5, Math.random()]);
const rays = Array.from({length:1350}, () => Math.random()**2);
function glow(r, stops) {
  const g = ctx.createRadialGradient(0,0,0,0,0,r);
  for (const [at,color] of stops) g.addColorStop(at,color);
  ctx.fillStyle = g;
  ctx.fillRect(-r,-r,2*r,2*r);
}
function disc(r, color) {
  ctx.beginPath();
  ctx.arc(0,0,r,0,tau);
  ctx.fillStyle = color;
  ctx.fill();
}
function classic(t,fallback) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const scale = Math.min(devicePixelRatio,2);
  if (canvas.width !== Math.round(w*scale) || canvas.height !== Math.round(h*scale)) {
    canvas.width = Math.round(w*scale);
    canvas.height = Math.round(h*scale);
  }
  ctx.setTransform(scale,0,0,scale,w*scale/2,(h*.53)*scale);
  ctx.clearRect(-w,-h,w*2,h*2);
  const amp = analyse(t);
  const mass = 1 + amp*Number($('depth').value)/100;
  const r = Math.min(w,h)*.185*mass;
  const mode = fallback?'eclipse':$('mode').value;
  const eclipse = mode === 'eclipse';
  $('meter').textContent = 'M / M₀  '+mass.toFixed(3)+'   ·   RMS  '+level.toFixed(3);
  if (mode === 'v42') {
    const rgb = channels.map(c => c.quartz);
    ctx.fillStyle = 'rgb('+rgb.map(v => Math.round(12+v*38)).join(',')+')';
    ctx.fillRect(-w,-h,w*2,h*2);
    EclipseOrb.draw(ctx,mode,r,rgb,t);
    return;
  }
  glow(Math.min(w,h)*.6, [[0,'#472565'],[.5,'#21103e'],[1,'#06051200']]);
  // Radial displacement is a visual analogy, not a physical lens solution.
  for (const [u,v,b] of stars) {
    const x = u*w, y = v*h;
    const lens = eclipse ? Math.sqrt(1+.94*r*r/(x*x+y*y+1)) : 1;
    ctx.fillStyle = 'rgba(222,218,255,'+b*b*.85+')';
    ctx.fillRect(x*lens,y*lens,b*1.45,b*1.45);
  }
  ctx.globalCompositeOperation = 'lighter';
  const rgb = channels.map(c => c.energy);
  const peak = Math.max(...rgb,.01);
  if (mode === 'hue') {
    const mix = clamp((amp-.06)/.55)**.45;
    const color = rgb.map(v => Math.round(255*(1-mix+mix*v/peak))).join(',');
    glow(r*2, [[0,'white'],[.38,'rgb('+color+')'],[.5,'rgba('+color+',.38)'],[1,'transparent']]);
  } else {
    channels.forEach((c,i) => {
      const radius = eclipse ? r*(1.015+.09*c.energy) : r*(.45+.93*c.energy);
      const color = ['255,38,22','20,255,52','36,70,255'][i];
      const light = a => 'rgba('+color+','+a+')';
      glow(radius*2, [[0,light(.72)],[.45,light(.42)],[.5,light(.5+c.flash*.4)],[.56,light(.12)],[1,light(0)]]);
    });
    if (eclipse) {
      for (let i=0; i<rays.length; i++) {
        const a = i*tau/rays.length, k = i*16/rays.length;
        const j = Math.floor(k);
        const energy = bands[j]+(bands[(j+1)%16]-bands[j])*(k-j);
        const flare = (.6+.24*Math.sin(7*a+t*.55)+.16*Math.cos(17*a-t))*(.32+energy);
        const length = r*(.035+rays[i]*flare);
        const x = Math.cos(a), y = Math.sin(a);
        ctx.strokeStyle = 'rgba(255,190,132,'+(.026+.12*energy)+')';
        ctx.lineWidth = .5+rays[i];
        ctx.beginPath();
        ctx.moveTo(x*r,y*r);
        ctx.quadraticCurveTo(x*(r+length*.55),y*(r+length*.55),x*(r+length)-y*length*.12,y*(r+length)+x*length*.12);
        ctx.stroke();
      }
      glow(r*1.4, [[0,'transparent'],[.71,'#fffde7'],[.73,'#ffb950aa'],[.83,'#ff793211'],[1,'transparent']]);
      ctx.save();
      ctx.translate(r*Math.cos(t*.18),r*Math.sin(t*.18));
      glow(r*.55,[[0,'white'],[.08,'#ffefbd'],[.33,'#ff9c5455'],[1,'transparent']]);
      ctx.restore();
    }
  }
  ctx.globalCompositeOperation = 'source-over';
  if (eclipse) disc(r,'#03020a');
}

const engine=window.EclipseStereo, lens=$('lens'), energy=new Float32Array(16);
let tap, tapped, signal, renderer, lost=false, time=0, last=0, pending=0;
let ms=17, frames=0, quality=16, resolution=1, shock=0, phase=0, width=0;
function releaseTap(){tap?.close(); tap=tapped=null}
function attach(node){
  releaseTap(); tapped=node; tap=engine.connect(node,+$('fft').value);
}
$('fft').onchange=()=>{if(tapped)attach(tapped)};
$('still').onclick=()=>{reset(); source='still';$('status').textContent='Silent equilibrium';render(time)};
const config={
  gravity:[1,0,2],dispersion:[1,0,2],sensitivity:[6,1,16],smoothing:[.68,.1,.94],
  resonance:[1,0,3],separation:[1,0,2],calibration:[1,.5,2],exposure:[1.2,.1,3],
  bloom:[.65,0,2],density:[1,.4,3],fov:[1,.7,1.8],wavelength:[0,0,780]
};
for(const [name,[v,min,max]] of Object.entries(config)){
  const el=document.createElement('label');
  el.innerHTML=(name==='fov'?'Field of view':name)+'<input type="range" id="'+name+'" min="'+min+'" max="'+max+'" step="'+(name==='wavelength'?1:.01)+'" value="'+v+'"><span>'+v+'</span>';
  $('controls').append(el);
  $(name).oninput=()=>{if(name==='wavelength' && +$(name).value<380)$(name).value=+$(name).value>190?380:0;
    el.lastChild.textContent=$(name).value; if(frozen)render(time,true)};
}
const keys=[...Object.keys(config),'quality','rest','depth','mode','fft','ray'];
const settings=()=>Object.fromEntries(keys.map(k=>[k,$(k).value]));
const defaults=settings();
function apply(values){
  for(const k of keys){
    if(typeof values[k]!=='string')continue;
    const el=$(k);
    if(el.options&&![...el.options].some(o=>o.value===values[k]))continue;
    el.value=values[k];
    if(config[k])el.nextElementSibling.textContent=el.value;
  }
  $('fft').onchange();$('depth').oninput();$('mode').onchange();
}
$('reset').onclick=()=>apply(defaults);
$('save').onclick=()=>{try{localStorage.setItem('sol-lens-1',JSON.stringify(settings()));$('save').textContent='Saved locally'}catch{$('save').textContent='Storage unavailable'}};
$('load').onclick=()=>{try{apply(JSON.parse(localStorage.getItem('sol-lens-1'))||defaults)}catch{$('load').textContent='Unavailable'}};
function init(){
  try{renderer=window.eclipseLens(lens)}catch(e){console.warn(e);renderer=null}
}
lens.onwebglcontextlost=e=>{e.preventDefault();lost=true;render(time,true)};
lens.onwebglcontextrestored=()=>{lost=false;init();render(time,true)};
function diagnose(d,g,c,state){
  const scope=$('scope').getContext('2d');scope.clearRect(0,0,720,134);
  const lines=[state+' · '+(d.rate?d.rate+' Hz':'simulated / silent')+' · '+ms.toFixed(1)+' ms/frame'];
  [d.l,d.r].forEach((s,i)=>{
    scope.strokeStyle=i?'#ffaf83':'#8deaff';scope.beginPath();
    s.wave.forEach((v,j)=>scope.lineTo(720*j/s.wave.length,27+52*i-v*24));scope.stroke();
    lines.push((i?'R':'L')+'  RMS '+s.rms.toFixed(3)+'  peak '+s.peak.toFixed(3)+'  envelope '+s.env.toFixed(3)+
      '  mass '+g.mass[i].toFixed(2)+'  Ø '+(.8*g.mass[i]).toFixed(2)+
      (s.dominant?'  '+Math.round(s.dominant)+' Hz → '+Math.round(engine.wavelength(s.dominant,c.calibration))+' nm  centroid '+Math.round(s.centroid)+' Hz':''));
  });
  energy.forEach((v,j)=>{scope.fillStyle='hsl('+j*18+' 84% 68%)';scope.fillRect(45*j,134,42,-32*v)});
  lines.push('Correlation '+d.corr.toFixed(2)+'  width '+d.width.toFixed(2)+'  separation '+g.separation.toFixed(3)+'  phase proxy '+d.phase.toFixed(2)+' rad',
    'Mid / side '+d.mid.toFixed(4)+' / '+d.side.toFixed(4)+'  active harmonics '+energy.filter(v=>v>.03).length+'/16');
  $('readout').textContent=lines.join('\n');
  if(!$('diagram').open)return;
  const a=$('rays').getContext('2d');a.clearRect(0,0,720,180);a.font='16px system-ui';
  for(const [x,y,r,color,label] of [[34,90,14,'#528ac2','Earth'],[335,90,55*g.radius,'#39354f','Lens'],[680,90,9,'white','Sun']]){
    a.fillStyle=color;a.beginPath();a.arc(x,y,r,0,tau);a.fill();a.fillStyle='white';a.fillText(label,x-21,174);
  }
  const y=+$('ray').value/100;
  for(const x of c.wavelength?[(780-c.wavelength)/400]:[.12,.5,.88]){
    a.strokeStyle='hsl('+x*280+' 90% 69%)';a.beginPath();a.moveTo(34,90);a.lineTo(335,90-55*y);
    if(Math.abs(y)>g.radius)a.lineTo(680,90-55*(y-1.22*g.radius**2*c.gravity*y/(y*y+.003)*(1+c.dispersion*(.5-x)*.58)));
    a.stroke();
  }
}
function render(t,hold=false){
  if(document.hidden)return;
  const mode=$('mode').value, modern=['mono','binary','resonant','lab'].includes(mode);
  if(modern && renderer===undefined)init();
  const gpu=modern && !!renderer && !lost;
  canvas.hidden=gpu; lens.hidden=!gpu;
  const c=Object.fromEntries([...Object.keys(config),'depth','rest'].map(k=>[k,+$(k).value]));
  if(!hold||!signal){
    signal=tap?tap.read(c.smoothing,c.calibration):engine.preview(t,source==='still');
    for(let j=0;j<16;j++)energy[j]=(signal.l.bands[j]+signal.r.bands[j])*.5;
    shock=Math.max(shock*.92,signal.l.hit,signal.r.hit);
    phase+=(signal.phase-phase)*.1;width+=(signal.width-width)*.2;
  }
  const g=engine.geometry({...signal,width},c,mode==='mono');
  let state='Canvas2D';
  if(!gpu){
    classic(t,modern);
    if(modern)$('meter').textContent+=' · Canvas fallback';
  }else{
    const w=lens.clientWidth,h=lens.clientHeight;
    if(!w||!h)return;
    const scale=Math.min(devicePixelRatio,1.6,Math.sqrt(1500000/(w*h)))*resolution;
    if(lens.width!==Math.round(w*scale))lens.width=Math.round(w*scale);
    if(lens.height!==Math.round(h*scale))lens.height=Math.round(h*scale);
    const count=+$('quality').value||quality;
    const {gravity,dispersion,bloom,fov,density,exposure,rest}=c;
    renderer.draw({...g,sep:g.separation,gravity,dispersion,bloom,fov,density,exposure,rest,energy,count,clock:t,
      shock,phase:mode==='mono'?0:phase,focus:c.wavelength?(780-c.wavelength)/400:-1,
      resonance:c.resonance*(mode==='resonant'?2:1)});
    state='WebGL2 · '+count+' λ · '+lens.width+'×'+lens.height;
    $('meter').textContent='M / M₀  '+(g.radius/.4).toFixed(3)+' · '+state;
  }
  if($('lab').open)diagnose(signal,g,c,state);
}
function schedule(){
  if(!pending&&!frozen&&!document.hidden)pending=requestAnimationFrame(frame);
}
function frame(now){
  pending=0;if(frozen||document.hidden)return;
  const dt=now-last;
  if(dt>=(ms>31?32:15)){
    if(last)ms+=.1*(Math.min(200,dt)-ms);
    time+=Math.min(.06,dt/1000);last=now;
    if(++frames%36===0){
      if(ms>37){resolution=Math.max(.48,resolution*.8);if(resolution<.6)quality=3}
      if(ms<23){resolution=Math.min(1,resolution*1.1);quality=16}
    }
    render(time);
  }
  schedule();
}
function toggle(){
  $('freeze').textContent=frozen?'Resume':'Freeze';
  if(frozen){cancelAnimationFrame(pending);pending=0}else schedule();
}
$('freeze').onclick=()=>{frozen=!frozen;toggle()};
$('depth').oninput=()=>{$('pct').textContent=$('depth').value+'%';render(time,true)};
$('mode').onchange=()=>{if($('mode').value==='lab')$('lab').open=$('diagram').open=true;render(time,true)};
for(const id of ['quality','rest','ray','lab','diagram'])$(id).addEventListener(id==='ray'?'input':id==='quality'||id==='rest'?'change':'toggle',()=>render(time,true));
function exit(){document.body.classList.remove('theater');if(document.fullscreenElement)document.exitFullscreen().catch(()=>{})}
$('full').onclick=()=>{document.body.classList.add('theater');document.documentElement.requestFullscreen?.()?.catch(()=>{})};
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement)exit()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')exit()});
document.querySelector('section').onclick=exit;
new ResizeObserver(()=>render(time,true)).observe(document.querySelector('section'));
document.addEventListener('visibilitychange',()=>{last=0;if(!document.hidden)schedule()});
window.addEventListener('pagehide',()=>{renderer?.destroy();renderer=undefined;ac?.close();ac=player=analyser=null});
window.addEventListener('pageshow',()=>{render(time);schedule()});
if (parent !== window && document.referrer && new URL(document.referrer).origin === location.origin) {
  const host = $('desktop');
  host.hidden = false;

  function listen() {
    if (!waiting || !parent.solEclipseBus) return;
    waiting = false;
    attach(parent.solEclipseBus);
    source = 'host';
    $('status').textContent = 'Host playback · Analysis only';
  }
  host.onclick = () => {
    reset();
    waiting = true;
    $('status').textContent = 'Waiting for host playback…';
    listen();
  };
  const subscribe = () => parent.addEventListener('sol-eclipse-ready',listen);
  subscribe();
  window.addEventListener('pageshow',subscribe);
  window.addEventListener('pagehide',()=>parent.removeEventListener('sol-eclipse-ready',listen));
  if (location.hash === '#host') host.click();
}
render(0);toggle();
