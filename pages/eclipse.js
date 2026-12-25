// Pages-only visualizer. All signals stay in this browser.
'use strict';
const $ = id => document.getElementById(id);
const audio = document.querySelector('audio');
const canvas = document.querySelector('canvas');
const ctx = canvas.getContext('2d');
const tau = Math.PI * 2;
const clamp = n => Math.max(0, Math.min(1, n));
const mean = values => values.reduce((a,b) => a+b, 0) / values.length;
const bins = new Uint8Array(1024), samples = new Float32Array(2048);
const bands = new Float32Array(16);
const channels = Array.from({length:3}, () => ({history:Array(16).fill(0), slow:0, flash:0, energy:0}));
let ac, analyser, player, input, stream, url, generation = 0;
let source = 'preview', level = 0, frozen = matchMedia('(prefers-reduced-motion: reduce)').matches;

function reset() {
  generation++;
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
      await audio.play();
    } else {
      $('status').textContent = 'Waiting for microphone permission…';
      const live = await navigator.mediaDevices.getUserMedia({audio:true});
      if (token !== generation) return live.getTracks().forEach(track => track.stop());
      stream = live;
      input = ac.createMediaStreamSource(live);
      input.connect(analyser); // No microphone connection to speakers.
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
  if (source === 'preview') {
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
  channels.forEach((c,i) => {
    const v = mean(bands.subarray(i*5, i===2 ? 16 : i*5+5));
    // Sol v4.2 transient detector: asymmetric smoothing, 16-frame local mean.
    c.history.shift();
    c.history.push(v);
    c.slow += (v-c.slow)*(v>c.slow ? .1 : 1);
    const pulse = (v-c.slow)/(.9*10*(mean(c.history)+.001));
    c.flash = Math.max(c.flash*.85, clamp(pulse));
    c.energy = clamp(v**.85 + .45*c.flash);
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
function render(t) {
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
  const mode = $('mode').value;
  const eclipse = mode === 'eclipse';
  $('meter').textContent = 'M / M₀  '+mass.toFixed(3)+'   ·   RMS  '+level.toFixed(3);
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

let time = 0, last = 0;
function frame(now) {
  if (frozen) return;
  if (now-last >= 1000/60-1) {
    time += Math.min(.06,(now-last)/1000);
    last = now;
    render(time);
  }
  requestAnimationFrame(frame);
}
function toggle() {
  $('freeze').textContent = frozen ? 'Resume' : 'Freeze';
  if (!frozen) requestAnimationFrame(frame);
}
$('freeze').onclick = () => { frozen = !frozen; toggle(); };
$('depth').oninput = () => { $('pct').textContent = $('depth').value+'%'; render(time); };
$('mode').onchange = () => render(time);
new ResizeObserver(() => render(time)).observe(canvas);
toggle();
