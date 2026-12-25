// An analysis-only branch. It never connects to an AudioDestinationNode.
window.EclipseStereo = (() => {
  const edges = [20,60,250,500,1000,2000,4000,8000,16000,20000];
  const nm = [780,680,625,590,560,505,480,445,410,380];
  function wavelength(f, scale=1) {
    const x = Math.min(20000, Math.max(20, f/scale));
    const i = edges.findIndex((v,j)=>j && v>=x);
    return nm[i-1]+(nm[i]-nm[i-1])*Math.log(x/edges[i-1])/Math.log(edges[i]/edges[i-1]);
  }
  const sum = a => a.reduce((x,y)=>x+y,0);
  function pair(l,r) {
    let a=0,b=0,c=0,q=0,p=0;
    for(let i=1;i<l.length;i++){
      a+=l[i]*l[i]; b+=r[i]*r[i]; c+=l[i]*r[i];
      q+=l[i]*r[i-1]-r[i]*l[i-1]; p+=Math.abs(l[i]*r[i-1]-r[i]*l[i-1]);
    }
    const corr=a*b>1e-16?Math.max(-1,Math.min(1,c/Math.sqrt(a*b))):a+b<1e-9?1:0;
    const mid=Math.max(0,(a+b+2*c)/(4*(l.length-1))), side=Math.max(0,(a+b-2*c)/(4*(l.length-1)));
    return {corr,mid,side,width:Math.sqrt(side/(mid+side+1e-12)),phase:Math.acos(corr)*(p && q<0?-1:1)};
  }
  function connect(node,fft=4096) {
    const ac=node.context, rate=ac.sampleRate;
    // Explicit speaker upmix makes a one-channel microphone centered.
    const bus=ac.createGain(), split=ac.createChannelSplitter(2);
    bus.channelCountMode='explicit'; bus.channelCount=2; node.connect(bus); bus.connect(split);
    function channel(i){
      function tap(n){
        const a=ac.createAnalyser(); a.fftSize=n; a.smoothingTimeConstant=0;
        split.connect(a,i);return a;
      }
      const fast=tap(1024), wide=tap(fft), wave=new Float32Array(1024);
      const db=new Float32Array(fft/2),prev=new Float32Array(db.length), bands=new Float32Array(16);
      let env=0;
      return (smooth,cal)=>{
        fast.getFloatTimeDomainData(wave); wide.getFloatFrequencyData(db);
        let energy=0, peak=0, weight=0, total=0,flux=0,dominant=0,max=0;
        const next=new Float32Array(16);
        for(const x of wave){energy+=x*x;peak=Math.max(peak,Math.abs(x))}
        const rms=Math.sqrt(energy/wave.length), rise=Math.max(0,rms-env);
        env+=(rms-env)*(rms>env?Math.max(.25,1-smooth):1-smooth);
        for(let j=1;j<db.length;j++){
          const f=j*rate/fft, v=10**(db[j]/20);
          flux+=Math.max(0,v-prev[j])**2;prev[j]=v;
          if(f<20 || f>20000)continue;
          if(v>max){max=v;dominant=f}
          weight+=v*v*f;total+=v*v;
          const x=(780-wavelength(f,cal))*15/400,k=Math.floor(x);
          next[k]+=v*v*(1-x+k);if(k<15)next[k+1]+=v*v*(x-k);
        }
        for(let j=0;j<16;j++)bands[j]+=(Math.min(1,4*Math.sqrt(next[j]))-bands[j])*(1-smooth);
        const harmonics=Array.from({length:8},(_,j)=>dominant?prev[Math.round(dominant*(j+1)*fft/rate)]||0:0);
        return {wave,db,bands,rms,peak,env,dominant,centroid:weight/(total+1e-12),harmonics,flux:Math.sqrt(flux),hit:Math.min(1,5*rise+Math.sqrt(flux))};
      };
    }
    const left=channel(0),right=channel(1);
    return {read(smooth,cal){
      const l=left(smooth,cal),r=right(smooth,cal);
      return {l,r,rate,...pair(l.wave,r.wave)};
    },close(){try{node.disconnect(bus)}catch{} bus.disconnect();split.disconnect()}};
  }
  function preview(t,still){
    function channel(s){
      const bands=Float32Array.from({length:16},(_,j)=>still?0:.08+.53*Math.pow(.5+.5*Math.sin(j*.84+t*1.2+s),4));
      const env=still?0:.12+.07*Math.cos(t*1.5+s);
      return {env,rms:env,peak:env*1.5,bands,hit:0,dominant:0,centroid:0,wave:[],harmonics:[]};
    }
    return {l:channel(0),r:channel(1.7),width:still?0:.59+.18*Math.cos(t*.6),corr:still?1:.25,phase:still?0:1,mid:0,side:0,rate:0};
  }
  function geometry(d,c,mono){
    const gain=v=>1-Math.exp(-v*c.sensitivity);
    let l=gain(d.l.env),r=gain(d.r.env);
    if(mono)l=r=(l+r)/2;
    const mass=[1+l*c.depth/100,1+r*c.depth/100];
    const radius=.4*(mass[0]+mass[1])/2;
    const separation=mono?0:c.separation*radius*d.width*(1-d.corr*.6)*Math.max(l,r);
    return {mass,radius,separation,shift:(r-l)*.22,level:(l+r)/2};
  }
  return {wavelength,pair,connect,preview,geometry};
})();
