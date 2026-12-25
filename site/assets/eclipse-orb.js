// Canvas interpretation of the archived v4.2 processor. No audio graph ownership.
window.EclipseOrb = (() => {
  const clamp = x => Math.min(1, Math.max(0, x));
  function processor() {
    const states = Array.from({length:3}, () => ({history:Array(16).fill(0), slow:0}));
    return levels => states.map((state,i) => {
      const v = clamp(levels[i]);
      state.history.shift();
      state.history.push(v);
      state.slow += (v - state.slow) * (v > state.slow ? .1 : 1);
      const mean = state.history.reduce((a,b) => a+b, 0) / 16;
      return Math.max(0, v-state.slow) / ((mean+.001)*10*.9);
    });
  }

  function draw(ctx, mode, radius, levels, time) {
    const peak = Math.max(.01,...levels);
    const rgb = levels.map(x => Math.round(255*(.12+.88*x/peak))).join(',');
    const tau = 2*Math.PI;
    ctx.save();
    ctx.scale(radius,radius);
    ctx.globalCompositeOperation = 'lighter';
    function gaussian(x,y,r,color,alpha) {
      const gradient = ctx.createRadialGradient(x,y,0,x,y,r);
      for (let i=0;i<=24;i++) {
        const u = i/24;
        gradient.addColorStop(u,'rgba('+color+','+(alpha*Math.exp(-5*u*u))+')');
      }
      ctx.fillStyle = gradient;
      ctx.fillRect(x-r,y-r,2*r,2*r);
    }
    gaussian(0,0,2.4,rgb,.38);
    if (mode === 'v42') {
      // Three independently driven circles share a single additive tint.
      for (const level of levels) {
        const r = .36+.86*level;
        gaussian(0,0,r,rgb,.62);
        gaussian(-.19*r,-.21*r,.42*r,'255,255,255',.46);
      }
      // Narrow caustic with spectrally separated fringes.
      ctx.save();
      ctx.scale(1.18,.81);
      ['255,96,75','110,255,184','112,148,255'].forEach((color,i) => {
        ctx.strokeStyle = 'rgba('+color+','+(.08+.3*peak)+')';
        ctx.lineWidth = .021;
        ctx.beginPath();
        ctx.arc(0,0,.76+.4*peak+i*.035,0,tau);
        ctx.stroke();
      });
      ctx.restore();
    }
    for (let i=0;i<96;i++) {
      ctx.rotate(tau/96);
      const beam = .5+.5*Math.sin(i*71.2+time*.8);
      const length = 1.1+beam*peak;
      const g = ctx.createLinearGradient(0,0,length,0);
      g.addColorStop(0,'rgba('+rgb+','+(.13+beam*.42)+')');
      g.addColorStop(1,'rgba('+rgb+',0)');
      ctx.fillStyle = g;
      ctx.fillRect(0,-.009,length,.018);
    }
    if (mode === 'eclipse') {
      ctx.globalCompositeOperation = 'source-over';
      ctx.fillStyle = '#040310';
      ctx.beginPath();
      ctx.arc(0,0,.78,0,tau);
      ctx.fill();
      gaussian(-.55,-.55,.32,'255,245,210',.95);
    }
    ctx.restore();
  }
  return {processor,draw};
})();
