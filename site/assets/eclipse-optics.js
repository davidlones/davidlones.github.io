window.eclipseLens = canvas => {
  const gl=canvas.getContext('webgl2',{antialias:false,alpha:false,preserveDrawingBuffer:true});
  if(!gl)return null;
  const program=gl.createProgram();
  function shader(type,body){
    const s=gl.createShader(type);
    gl.shaderSource(s,'#version 300 es\n'+body);gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program,s);gl.deleteShader(s);
  }
  shader(gl.VERTEX_SHADER,`void main(){
    vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
    gl_Position=vec4(p,0.,1.);
  }`);
  shader(gl.FRAGMENT_SHADER,`
  precision highp float;
  uniform vec2 size,mass;
  uniform float radius,sep,shift,phase,clock,shock,level,gravity,dispersion,resonance,
    exposure,bloom,fov,density,focus,rest,energy[16];
  uniform int count;
  out vec4 color;
  float sq(float x){return x*x;}
  float gauss(float x){return exp(-x*x);}
  float hash(vec2 v){
    vec3 p=fract(v.xyx*vec3(.1031,.1030,.0973));p+=dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
  }
  float stars(vec2 p){
    vec2 g=floor(p);float n=hash(g);
    vec2 d=fract(p)-(.17+.66*vec2(hash(g+17.),hash(g-37.)));
    return smoothstep(.87,1.,n)*gauss(length(d)*15.)*(.18+.8*hash(g+9.));
  }
  vec3 spectral(float x){
    // Overlapping linear-light responses with an extraspectral purple tail.
    return vec3(gauss((x-.17)*6.)+.68*gauss((x-.345)*9.)+.42*gauss((x-.98)*12.),
                gauss((x-.52)*7.)+.43*gauss((x-.615)*10.)+.38*gauss((x-.395)*10.),
                gauss((x-.79)*6.)+.56*gauss((x-.96)*10.)+.14*gauss(x*20.));
  }
  void main(){
    vec2 uv=(2.*gl_FragCoord.xy-size)/min(size.x,size.y)*fov;
    vec3 ray=normalize(vec3(uv,1.));
    vec2 p=ray.xy/ray.z-vec2(shift,0.);
    vec2 a=p+vec2(sep*.5,0.), b=p-vec2(sep*.5,0.);
    float r=length(p),th=atan(p.y,p.x+.000001),aa=2.*fov/min(size.x,size.y);
    float R=radius, bend=0.,fine=0.;
    // Each standing wave spans the entire apparent limb.
    for(int i=0;i<16;i++){
      float j=float(i),m=2.+floor(.13*j*j+.6*j);
      float mode=energy[i]*cos(m*th+phase*.42+j*2.4)*cos(clock*(.48+.071*j)+j);
      bend+=mode/(1.+j*.31);fine+=mode;
    }
    float wave=resonance*(.046*bend+.006*fine+.045*shock*cos(33.*r-6.*clock));
    float warp=R*clamp(wave+.024*phase*sin(th)*level,-.22,.22);
    float k=R*.51;
    float left=length(a)-.4*mass.x,right=length(b)-.4*mass.y;
    float sd=min(left,right)-.25*k*sq(max(0.,1.-abs(left-right)/k))+.25*k-warp;
    vec2 deflect=.61*gravity*R*R*(mass.x*a/(dot(a,a)+.003)+mass.y*b/(dot(b,b)+.003))/(.5*(mass.x+mass.y));
    vec2 source=p-deflect;
    vec3 light=vec3(.00065,.00085,.0024);
    light+=vec3(.68,.8,1.)*(stars(source*21.)+.34*stars(source*43.));
    float h=max(sd,0.)/R;
    float strength=rest==2.?.16:rest==3.?.4:1.;
    float D=dispersion*(rest==1.?.11:1.);
    float edge=exp(-h*6.);
    if(h<1.9){
      vec3 flux=vec3(0.);
      for(int j=0;j<48;j++){
        if(j>=count)break;
        float x=(float(j)+.5)/float(count),bin=x*15.;
        int i=int(bin);
        float e=mix(energy[i],energy[min(15,i+1)],fract(bin));
        float activeBand=focus<0.?1.:gauss((focus-x)*16.)*6.;
        float chroma=D*((.5-x)*.58+.042*e+.028*sin(th*3.+x*5.+phase)*level);
        vec2 hit=source-deflect*chroma-normalize(p+vec2(.000001))*warp*(1.3+e);
        float dist=length(hit)/R;
        float core=1.-smoothstep(.085,.105+aa/R,dist);
        float arc=gauss(dist*density*7.5)+.13*gauss((dist-.19)*35.);
        vec3 tint=spectral(x);
        flux+=tint*activeBand*(.78+e*6.)*(core+arc+bloom*.14*exp(-dist*4.));
      }
      light+=strength*flux*4./float(count);
      light+=vec3(1.,.96,.9)*strength*(gauss(length(source)/R*23.)*.9+
        .32*gauss(h*95.)+bloom*(.11*edge+.014*exp(-h*2.)));
      light+=vec3(.13,.17,.23)*bloom*exp(-h*3.)*(.45+.55*sq(cos(th*2.+.23)));
    }
    light=mix(vec3(.00015,.00019,.00045),light,smoothstep(-aa,aa,sd));
    color=vec4(pow(1.-exp(-light*exposure),vec3(.454545)),1.);
  }`);
  gl.linkProgram(program);
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  const loc={};
  const at=k=>loc[k]??=gl.getUniformLocation(program,k);
  return {destroy:()=>gl.deleteProgram(program),draw(state){
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.uniform2f(at('size'),canvas.width,canvas.height);
    for(const [k,v] of Object.entries(state)){
      if(k==='count')gl.uniform1i(at(k),v);
      else if(k==='energy')gl.uniform1fv(at(k),v);
      else if(k==='mass')gl.uniform2fv(at(k),v);
      else gl.uniform1f(at(k),v);
    }
    gl.drawArrays(gl.TRIANGLES,0,3);
  }};
};
