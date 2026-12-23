// The first move: a live Game of Life that stacks its own past. Tap squares, press play, and every turn lifts the tower by one.
{
const $=s=>document.querySelector(s),root=$('#toy'),cv=$('#board'),gl=cv.getContext('webgl2',{antialias:false,alpha:false,powerPreference:'high-performance'});
const calm=matchMedia('(prefers-reduced-motion: reduce)').matches,small=matchMedia('(max-width:800px)').matches||navigator.maxTouchPoints>2;
if(!gl){root.classList.add('nogl');$('#toy .intro p').textContent='The board needs WebGL 2, which is missing or switched off in this browser.'}else{
// ------------------------------------------------------------ the game
const N=512,C=N>>1,CAP=small?260000:760000,H=.5;
let cur=new Uint8Array(N*N),nxt=new Uint8Array(N*N),run=new Uint8Array(N*N),seed=[],turn=0,box=[C,C,C,C],alive=0,pops=[],settled=0;
const data=new Uint32Array(CAP*2);let layers=[],head=0,dirty=[];            // layers: {g,at,n}, oldest first, laid out in a ring
const rnd32=(x,y,g)=>{let h=Math.imul(x*73856093^y*19349663^g*83492791,0x5bd1e995);return (h^h>>>15)&255};
function layer(cells){                                                       // write this turn's squares; the oldest turns fall off when memory runs out
  const n=cells.length/2;if(head+n>CAP)head=0;while(layers.length&&layers[0].at<head+n&&layers[0].at+layers[0].n>head&&!(layers[0].at>=head+n))layers.shift();
  const L={g:turn,at:head,n};let k=head*2;
  for(let i=0;i<n;i++){const x=cells[2*i],y=cells[2*i+1],q=y*N+x,up=run[q]>1?1:0;let nb=0;for(let j=-1;j<2;j++)for(let m=-1;m<2;m++)nb+=(j||m)?cur[q+j*N+m]:0;
    data[k++]=x|y<<9|turn<<18;data[k++]=Math.min(31,run[q]-1)|nb<<5|(cur[q-1]?1:0)<<9|(cur[q+1]?1:0)<<10|(cur[q-N]?1:0)<<11|(cur[q+N]?1:0)<<12|up<<13|rnd32(x,y,turn)<<16;}
  layers.push(L);head+=n;dirty.push([L.at,n]);}
function start(cells){                                                       // a fresh board with these squares lit
  cur.fill(0);run.fill(0);turn=0;layers=[];head=0;dirty=[];pops=[];settled=0;seed=cells.slice();box=[C,C,C,C];alive=cells.length/2;
  for(let i=0;i<cells.length;i+=2){const x=cells[i],y=cells[i+1];cur[y*N+x]=1;run[y*N+x]=1;box=[Math.min(box[0],x),Math.max(box[1],x),Math.min(box[2],y),Math.max(box[3],y)];}
  layer(cells);glow(cells,1);}
function step(){
  const x0=Math.max(2,box[0]-1),x1=Math.min(N-3,box[1]+1),y0=Math.max(2,box[2]-1),y1=Math.min(N-3,box[3]+1),out=[];let a0=N,a1=0,b0=N,b1=0;
  for(let y=y0;y<=y1;y++){let b=y*N+x0,l=cur[b-1-N]+cur[b-1]+cur[b-1+N],m=cur[b-N]+cur[b]+cur[b+N];
    for(let x=x0;x<=x1;x++,b++){const r=cur[b+1-N]+cur[b+1]+cur[b+1+N],n=l+m+r-cur[b];if(n===3||(n===2&&cur[b])){nxt[b]=1;out.push(x,y);if(x<a0)a0=x;if(x>a1)a1=x;if(y<b0)b0=y;if(y>b1)b1=y;}l=m;m=r;}}
  const P=layers[layers.length-1];if(P)for(let i=0,k=P.at*2;i<P.n;i++,k+=2){const w=data[k],q=(w>>9&511)*N+(w&511);if(nxt[q])data[k+1]|=1<<14;else run[q]=0;cur[q]=0;}
  if(P)dirty.push([P.at,P.n]);
  for(let i=0;i<out.length;i+=2){const q=out[i+1]*N+out[i];run[q]=Math.min(255,run[q]+1);}
  const t=cur;cur=nxt;nxt=t;turn++;box=out.length?[a0,a1,b0,b1]:[C,C,C,C];alive=out.length/2;layer(out);glow(out,.16);
  pops.push(alive);if(pops.length>42)pops.shift();if(!settled&&pops.length>41&&pops.every((p,i)=>i<2||p===pops[i-2]))settled=turn-41;tick();}
// a blurred picture of where the board is hot lights the floor
const GN=64,gA=new Float32Array(GN*GN),gB=new Uint8Array(GN*GN);
function glow(c,k){const t=glow.t||(glow.t=new Float32Array(GN*GN));t.fill(0);for(let i=0;i<c.length;i+=2)t[(c[i+1]>>3)*GN+(c[i]>>3)]+=run[c[i+1]*N+c[i]]<7?1:.12;for(let i=0;i<GN*GN;i++)gA[i]+=(t[i]-gA[i])*k;glow.d=1;}
// ------------------------------------------------------------ drawing
const NOISE=`float h3(vec3 p){p=fract(p*.3183099+vec3(.1,.2,.3));p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fb(vec3 p){return .5*vn(p)+.25*vn(p*2.03+7.)+.125*vn(p*4.1+3.);}
vec3 bb(float t){return vec3(smoothstep(0.,.35,t),pow(smoothstep(.1,1.25,t),1.9)*.8,pow(smoothstep(.45,1.5,t),2.4)*.6)*(t*t*t*6.+t*.35);}
vec3 sky(vec3 d){float z=max(d.z,0.);return mix(mix(vec3(.026,.042,.082),vec3(.008,.017,.044),smoothstep(0.,.24,z)),vec3(.003,.007,.022),smoothstep(.1,.8,z));}`;
const sh=(t,s)=>{const o=gl.createShader(t);gl.shaderSource(o,'#version 300 es\nprecision highp float;precision highp int;'+s);gl.compileShader(o);if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(o));return o};
const prog=(v,f)=>{const p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,v));gl.attachShader(p,sh(gl.FRAGMENT_SHADER,f));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));const u={};for(let i=0,n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);i<n;i++){const q=gl.getActiveUniform(p,i).name;u[q]=gl.getUniformLocation(p,q)}return{p,u}};
const cube=prog(`layout(location=0) in uvec2 a;uniform mat4 VP;uniform vec3 eye;uniform float T,mir,HS;out vec3 wp,gp;flat out vec3 nn;flat out vec4 kk;out vec2 uv;
const vec2 Q[6]=vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
void main(){float x=float(a.x&511u)-256.,y=float(a.x>>9&511u)-256.,g=float(a.x>>18);int f=gl_VertexID/6;vec2 q=Q[gl_VertexID%6];uv=q;
  float z1=(T-g)*HS,z0=max(z1-HS,0.);vec3 c=vec3(x+.5,y+.5,(z0+z1)*.5),e=vec3(.5,.5,(z1-z0)*.5);vec3 ey=eye;ey.z*=mir;vec3 s=sign(ey-c);bool hide;vec3 n;vec3 p;
  if(f==0){n=vec3(s.x,0,0);p=vec3(s.x,q.x,q.y);hide=(a.y>>(s.x<0.?9u:10u)&1u)==1u;}else if(f==1){n=vec3(0,s.y,0);p=vec3(q.x,s.y,q.y);hide=(a.y>>(s.y<0.?11u:12u)&1u)==1u;}else{n=vec3(0,0,s.z);p=vec3(q.x,q.y,s.z);hide=(a.y>>(s.z>0.?13u:14u)&1u)==1u;}
  if(hide||z1<=0.){gl_Position=vec4(2,2,2,1);return;}
  wp=c+e*p;gp=vec3(wp.xy,g+(1.-(wp.z-z1+HS)/HS));nn=n;kk=vec4(T-g,float(a.y&31u),float(a.y>>5&15u),float(a.y>>16&255u)/255.);vec3 w=wp;w.z*=mir;gl_Position=VP*vec4(w,1);}`,
`in vec3 wp,gp;flat in vec3 nn;flat in vec4 kk;in vec2 uv;uniform vec3 eye;uniform float mir,HS,tm,hot,px,top,dim;uniform sampler2D G;out vec4 o;${NOISE}
void main(){vec3 E=eye;E.z*=mir;float d=length(wp-E),foot=d*px;vec3 v=(E-wp)/d;float ag=max(0.,gp.z-(kk.x>0.?gp.z:0.)+kk.x-1.);float he=exp(-ag/hot)*mix(1.,exp(-kk.y/7.),.9);
  vec3 q=vec3(gp.xy,gp.z*HS);float near=1.-smoothstep(.05,.3,foot);vec3 em=vec3(0);vec3 alb=mix(vec3(.78,.74,.68),vec3(.60,.55,.50),smoothstep(.2,.6,fb(q*.09)))*(.88+.2*kk.w);
  if(near>0.&&he<.5)alb*=mix(1.,.55+1.1*fb(q*3.1),near);
  if(he>.01){float h=he*(.9+.22*kk.w)*1.1,gn=1.;if(near>0.){vec3 r=q+kk.w*23.;float a=fb(r*1.9+vec3(0,0,tm*.1)),b=fb(r*1.9+vec3(5.2,1.3,-tm*.08));vec3 k=r*2.3+vec3(a,b,a-b)*2.1;float z=fb(k)*1.14,ve=smoothstep(.88,.995,1.-abs(2.*z-1.)),pl=smoothstep(.28,.6,fb(k*1.6+3.)*1.14);h*=(1.-near*.8*(.12+.46*pl)*(1.-ve))*(1.+near*.1*ve);gn=1.+1.4*near;}
    em=bb(h)*4.6*gn*dim;vec2 e=1.-abs(uv);em*=mix(1.,smoothstep(0.,.3,min(e.x,e.y)),.6);alb*=1.-.9*smoothstep(.03,.5,he);}
  float ao=(1.-.075*kk.z)*(nn.z!=0.?1.:.92);vec2 e=1.-abs(uv);float ed=mix(1.,.72+.28*smoothstep(0.,.16,min(e.x,e.y)),near);
  vec3 L=normalize(vec3(-.80,.30,.50)),L2=normalize(vec3(.7,-.6,.35));float nl=max(dot(nn,L),0.);vec3 c=alb*ao*ed*(nl*vec3(.66,.84,1.18)*2.1+max(dot(nn,L2),0.)*vec3(.50,.50,.62)*.42+vec3(.07,.10,.17)*(.6+.4*nn.z));
  float fl=texture(G,wp.xy/512.+.5).r;fl*=fl;c+=alb*ao*vec3(1.,.36,.09)*fl*3.4*exp(-wp.z/9.)*(.35+.65*max(0.,-nn.z)+.35*(1.-abs(nn.z)));
  c+=em;vec3 dir=-v;dir.z*=mir;c=mix(sky(vec3(dir.xy,abs(dir.z)*.3)),c,exp(-d*.00085));
  if(mir<0.)c*=.42*exp(-wp.z/(5.+top*.10))*(1.-abs(v.z)*.6);o=vec4(c,1);}`);
const floorP=prog(`layout(location=1) in vec2 b;uniform mat4 VP;out vec2 p;void main(){p=b*2600.;gl_Position=VP*vec4(p,0,1);}`,
`in vec2 p;uniform vec3 eye;uniform float px,edit,refl;uniform vec3 pick;uniform sampler2D G;out vec4 o;${NOISE}
void main(){vec3 w=vec3(p,0),v=eye-w;float d=length(v);v/=d;vec2 t=p/512.+.5;float g=all(lessThan(abs(t-.5),vec2(.5)))?texture(G,t).r:0.;g*=g;vec2 q=abs(fract(p)-.0);q=min(q,1.-q);float wd=max(.022,d*px*1.3),li=(1.-smoothstep(wd*.4,wd,min(q.x,q.y)))*min(1.,.03/wd);
  float f=pow(1.-max(v.z,0.),5.);vec3 c=vec3(.006,.007,.009)+vec3(1.,.42,.12)*g*.30*(1.-.65*edit)+li*(vec3(.05,.055,.07)*(.25+edit)+vec3(1.,.5,.18)*g*1.1);c+=sky(vec3(-v.xy,v.z))*f*.8;
  if(pick.z>0.){vec2 m=abs(p-pick.xy-.5);float r=max(m.x,m.y);c+=vec3(.75,.88,1.)*(.55*(1.-smoothstep(.02,.05,abs(r-.47)))+.07*step(r,.5));}
  float k=exp(-d*.0011);c=mix(sky(vec3(-v.xy,0.)),c,k);o=vec4(c,mix(1.,mix(.80,.35,f),refl*k));}`);
const spark=prog(`uniform mat4 VP;uniform float tm,R,Hh,sz,ph;uniform vec3 eye;out vec3 c;${NOISE}
void main(){float i=float(gl_VertexID),l=2.8+4.2*h3(vec3(i,3,9)),q=tm/l+h3(vec3(i,4,9)),k=floor(q),a=q-k;vec3 s=vec3(i,k,5.);float r=R*sqrt(h3(s+1.)),th=6.283*h3(s+2.),w=R*.45*a;vec3 p=vec3(r*cos(th)+w*sin(6.283*(a*(.7+h3(s+4.))+h3(s+5.))),r*sin(th)+w*cos(6.283*(a*(.6+h3(s+7.))+h3(s+8.))),.4+Hh*(.35+.65*h3(s+3.))*a*(1.3-.3*a));
  gl_Position=VP*vec4(p,1);gl_PointSize=clamp(sz*(.5+h3(s+6.))/gl_Position.w,1.4*ph,9.*ph);c=bb(1.2*pow(1.-a,1.1)*smoothstep(0.,.05,a)+.1)*2.4*smoothstep(0.,.12,1.-a);}`,
`in vec3 c;out vec4 o;void main(){vec2 q=gl_PointCoord*2.-1.;o=vec4(c*exp(-dot(q,q)*3.),1);}`);
const quadV=`layout(location=1) in vec2 b;out vec2 t;void main(){t=b*.5+.5;gl_Position=vec4(b,0,1);}`;
const skyP=prog(quadV,`in vec2 t;uniform mat3 R;uniform float th,asp;out vec4 o;${NOISE}void main(){vec3 d=normalize(R*vec3((t.x*2.-1.)*asp*th,(t.y*2.-1.)*th,-1.));vec3 c=sky(d);vec3 q=floor(d*190.);if(h3(q)>.9975&&d.z>0.)c+=.5*h3(q+3.)*smoothstep(.5,0.,length(fract(d*190.)-.5));vec3 L=normalize(vec3(-.80,.30,.50));float m=dot(d,L);c+=vec3(.5,.68,1.)*(.10*exp(-(1.-m)*60.)+1.6*smoothstep(.99985,.99990,m));o=vec4(c,1);}`);
const down=prog(quadV,`in vec2 t;uniform sampler2D S;uniform vec2 r;out vec4 o;void main(){o=.25*(texture(S,t+r*vec2(-1,-1))+texture(S,t+r*vec2(1,-1))+texture(S,t+r*vec2(-1,1))+texture(S,t+r*vec2(1,1)));o=min(o,vec4(40.));}`);
const up=prog(quadV,`in vec2 t;uniform sampler2D S;uniform vec2 r;out vec4 o;void main(){o=vec4(0);for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++)o+=texture(S,t+r*vec2(i,j))*(i==0?2.:1.)*(j==0?2.:1.)/16.;o*=.82;}`);
const post=prog(quadV,`in vec2 t;uniform sampler2D S,B;uniform float n,ex,tm;uniform vec2 res;out vec4 o;
vec3 aces(vec3 c){c=mat3(.59719,.076,.0284,.35458,.90834,.13383,.04823,.01566,.83777)*c;c=(c*(c+.0245786)-.000090537)/(c*(.983729*c+.432951)+.238081);return clamp(mat3(1.60475,-.10208,-.00327,-.53108,1.10813,-.07276,-.07367,-.00605,1.07602)*c,0.,1.);}
void main(){vec3 c=mix(texture(S,t).rgb,texture(B,t).rgb/n,.13);vec2 q=(t-.5)*vec2(res.x/res.y,1.);c=aces(c*ex/(1.+.5*dot(q,q)));c=mix(c*12.92,1.055*pow(max(c,1e-5),vec3(1./2.4))-.055,step(.0031308,c));float r=fract(sin(dot(gl_FragCoord.xy+fract(tm)*61.,vec2(12.9898,78.233)))*43758.5);o=vec4(c+(r-.5)*.016,1);}`);
const vaoC=gl.createVertexArray(),buf=gl.createBuffer();gl.bindVertexArray(vaoC);gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,CAP*8,gl.DYNAMIC_DRAW);gl.enableVertexAttribArray(0);gl.vertexAttribDivisor(0,1);
const vaoQ=gl.createVertexArray();gl.bindVertexArray(vaoQ);gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,2,gl.FLOAT,false,0,0);
const HDR=gl.getExtension('EXT_color_buffer_float')||gl.getExtension('EXT_color_buffer_half_float'),IF=HDR?gl.RGBA16F:gl.RGBA8;gl.getExtension('OES_texture_float_linear');
const tex=(w,h,f,l)=>{const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texStorage2D(gl.TEXTURE_2D,1,f,w,h);for(const k of[gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,k,gl.LINEAR);for(const k of[gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE);return t};
const gT=tex(GN,GN,gl.R8);let F=null,scale=small?1:1.25,W=0,Hh=0;
function targets(){const r=cv.getBoundingClientRect(),k=Math.min(devicePixelRatio||1,small?1.6:2),w=Math.max(2,Math.round(r.width*Math.min(k,scale*1.6))),h=Math.max(2,Math.round(r.height*Math.min(k,scale*1.6)));if(F&&w===W&&h===Hh)return;W=cv.width=w;Hh=cv.height=h;
  if(F){gl.deleteFramebuffer(F.ms);gl.deleteRenderbuffer(F.c);gl.deleteRenderbuffer(F.z);F.l.forEach(q=>{gl.deleteTexture(q.t);gl.deleteFramebuffer(q.f)})}
  F={ms:gl.createFramebuffer(),c:gl.createRenderbuffer(),z:gl.createRenderbuffer(),l:[]};const S=Math.min(4,gl.getInternalformatParameter(gl.RENDERBUFFER,IF,gl.SAMPLES)[0]||0);
  gl.bindRenderbuffer(gl.RENDERBUFFER,F.c);gl.renderbufferStorageMultisample(gl.RENDERBUFFER,S,IF,w,h);gl.bindRenderbuffer(gl.RENDERBUFFER,F.z);gl.renderbufferStorageMultisample(gl.RENDERBUFFER,S,gl.DEPTH_COMPONENT24,w,h);gl.bindFramebuffer(gl.FRAMEBUFFER,F.ms);gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.RENDERBUFFER,F.c);gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,F.z);
  let a=w,b=h;for(let i=0;i<8&&a>3&&b>3;i++){const t=tex(a,b,IF),f=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,f);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t,0);F.l.push({t,f,w:a,h:b});a>>=1;b>>=1;}}
// ------------------------------------------------------------ camera
let mode='edit',T=1,rate=0,since=0,yaw=-1.42,yawV=0,pitch=0,zoom=1,cam=null,tall=1,wide=0,maxRate=60,playing=false,hover=null,cursor=[C,C],keys=false;
const ease=(a,b,k)=>a+(b-a)*k,cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],nrm=a=>{const l=Math.hypot(...a)||1;return a.map(x=>x/l)},dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
function view(dt){
  const asp=W/Hh,h=T*H;tall=ease(tall,h,1-Math.exp(-dt*1.5));let w;
  if(mode==='edit')w={d:asp>1?17:27/Math.max(.62,asp)*.8,el:1.02+pitch*.5,tz:.2,fov:.62};else{const s=Math.max(tall,5);wide=ease(wide,Math.min(s*.5,Math.max(C-box[0],box[1]-C,C-box[2],box[3]-C)),1-Math.exp(-dt*1.5));w={d:(s*1.36+14+wide*.9)/Math.min(1,asp*.95+.1)*zoom,el:Math.max(.02,.13+pitch),tz:s*.47,fov:.80};}   // far enough back for the whole tower, from the spire to the nearest foot
  if(!cam)cam={...w};const k=1-Math.exp(-dt*2.2);for(const q in w)cam[q]=ease(cam[q],w[q],k);
  if(playing&&!calm&&!drag)yaw+=dt*.10;yaw+=yawV*dt;yawV*=Math.exp(-dt*3);
  const e=[cam.d*Math.cos(cam.el)*Math.cos(yaw),cam.d*Math.cos(cam.el)*Math.sin(yaw),cam.tz+cam.d*Math.sin(cam.el)],f=nrm([-e[0],-e[1],cam.tz-e[2]]),r=nrm(cross(f,[0,0,1])),u=cross(r,f);e[2]=Math.max(e[2],1.2);
  const t=Math.tan(cam.fov/2),n=Math.max(.3,cam.d*.02),z=9000,A=[1/(t*asp),0,0,0,0,1/t,0,0,0,0,-(z+n)/(z-n),-1,0,0,-2*z*n/(z-n),0],V=[r[0],u[0],-f[0],0,r[1],u[1],-f[1],0,r[2],u[2],-f[2],0,-dot(r,e),-dot(u,e),dot(f,e),1],M=new Float32Array(16);
  for(let i=0;i<4;i++)for(let j=0;j<4;j++){let s=0;for(let k=0;k<4;k++)s+=A[k*4+j]*V[i*4+k];M[i*4+j]=s;}return{M,e,r,u,f,t,asp};}
let last=null;
const at=(x,y)=>{if(!last)return null;const b=cv.getBoundingClientRect(),X=((x-b.left)/b.width*2-1)*last.t*last.asp,Y=(1-(y-b.top)/b.height*2)*last.t,d=[0,1,2].map(i=>last.f[i]+last.r[i]*X+last.u[i]*Y);if(d[2]>=-.02)return null;let k=(H-last.e[2])/d[2],c=[Math.floor(last.e[0]+d[0]*k)+C,Math.floor(last.e[1]+d[1]*k)+C];if(!cur[c[1]*N+c[0]]){k=-last.e[2]/d[2];c=[Math.floor(last.e[0]+d[0]*k)+C,Math.floor(last.e[1]+d[1]*k)+C];}return Math.abs(c[0]-C)<60&&Math.abs(c[1]-C)<60?c:null;};
function draw(now,dt){
  targets();const v=last=view(dt),px=2*v.t/Hh;
  gl.bindBuffer(gl.ARRAY_BUFFER,buf);let lo=1e9,hi=-1;for(const[a,n]of dirty){if(hi>=0&&(a>hi+4e4||a+n<lo-4e4)){gl.bufferSubData(gl.ARRAY_BUFFER,lo*8,data,lo*2,(hi-lo)*2);lo=1e9;hi=-1;}lo=Math.min(lo,a);hi=Math.max(hi,a+n);}if(hi>lo)gl.bufferSubData(gl.ARRAY_BUFFER,lo*8,data,lo*2,(hi-lo)*2);dirty=[];
  if(glow.d){for(let i=0;i<GN*GN;i++){let s=0,w=0;const x=i%GN,y=i/GN|0;for(let j=-2;j<3;j++)for(let k=-2;k<3;k++){const X=x+k,Y=y+j;if(X<0||Y<0||X>=GN||Y>=GN)continue;const g=Math.exp(-(k*k+j*j)*.55);s+=gA[Y*GN+X]*g;w+=g;}gB[i]=255*Math.min(1,Math.sqrt(s/w*.16));}gl.bindTexture(gl.TEXTURE_2D,gT);gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);gl.texSubImage2D(gl.TEXTURE_2D,0,0,0,GN,GN,gl.RED,gl.UNSIGNED_BYTE,gB);glow.d=0;}
  gl.bindFramebuffer(gl.FRAMEBUFFER,F.ms);gl.viewport(0,0,W,Hh);gl.disable(gl.BLEND);gl.disable(gl.DEPTH_TEST);gl.activeTexture(gl.TEXTURE0);gl.clear(gl.DEPTH_BUFFER_BIT);
  gl.bindVertexArray(vaoQ);gl.useProgram(skyP.p);gl.uniformMatrix3fv(skyP.u.R,false,[...v.r,...v.u,...v.f.map(x=>-x)]);gl.uniform1f(skyP.u.th,v.t);gl.uniform1f(skyP.u.asp,v.asp);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
  gl.enable(gl.DEPTH_TEST);gl.bindTexture(gl.TEXTURE_2D,gT);
  const hot=mode==='edit'?1e6:Math.min(38,3.2+T*.35),cells=(mir,from)=>{const u=cube.u;gl.useProgram(cube.p);gl.uniformMatrix4fv(u.VP,false,v.M);gl.uniform3fv(u.eye,v.e);gl.uniform1f(u.T,T);gl.uniform1f(u.mir,mir);gl.uniform1f(u.HS,H);gl.uniform1f(u.tm,now);gl.uniform1f(u.hot,hot);gl.uniform1f(u.px,px);gl.uniform1f(u.top,tall);gl.uniform1f(u.dim,ease(.30,1,Math.min(1,Math.max(0,(T-1)/14))));gl.uniform1i(u.G,0);gl.bindVertexArray(vaoC);gl.bindBuffer(gl.ARRAY_BUFFER,buf);
    let a=-1,b=-1;const go=()=>{if(b>a&&a>=0){gl.vertexAttribIPointer(0,2,gl.UNSIGNED_INT,8,a*8);gl.drawArraysInstanced(gl.TRIANGLES,0,18,b-a);}};for(const L of layers){if(L.g<from)continue;if(L.at===b)b+=L.n;else{go();a=L.at;b=L.at+L.n;}}go();};
  if(v.e[2]>0){cells(-1,turn-(small?40:110));}
  gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.depthFunc(gl.ALWAYS);gl.depthMask(true);gl.bindVertexArray(vaoQ);gl.useProgram(floorP.p);{const u=floorP.u;gl.uniformMatrix4fv(u.VP,false,v.M);gl.uniform3fv(u.eye,v.e);gl.uniform1f(u.px,px);gl.uniform1f(u.edit,mode==='edit'?1:0);gl.uniform1f(u.refl,1);const p=mode==='edit'?(keys?cursor:hover):null;gl.uniform3f(u.pick,p?p[0]-C:0,p?p[1]-C:0,p?1:0);gl.uniform1i(u.G,0);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);}
  gl.depthFunc(gl.LESS);gl.disable(gl.BLEND);cells(1,0);
  if(alive&&(playing||mode==='edit')){gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.depthMask(false);gl.useProgram(spark.p);const u=spark.u,s=Math.min(1,tall/90);gl.uniformMatrix4fv(u.VP,false,v.M);gl.uniform1f(u.tm,now);gl.uniform1f(u.R,ease(1.8,46,s));gl.uniform1f(u.Hh,ease(4.5,130,s));gl.uniform1f(u.sz,Hh/v.t*ease(.022,.5,s));gl.uniform1f(u.ph,Hh/900);gl.drawArrays(gl.POINTS,0,small?50:130);gl.depthMask(true);gl.disable(gl.BLEND);}
  gl.disable(gl.DEPTH_TEST);const l=F.l;gl.bindFramebuffer(gl.READ_FRAMEBUFFER,F.ms);gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,l[0].f);gl.blitFramebuffer(0,0,W,Hh,0,0,W,Hh,gl.COLOR_BUFFER_BIT,gl.NEAREST);gl.bindVertexArray(vaoQ);
  gl.useProgram(down.p);for(let i=1;i<l.length;i++){gl.bindFramebuffer(gl.FRAMEBUFFER,l[i].f);gl.viewport(0,0,l[i].w,l[i].h);gl.bindTexture(gl.TEXTURE_2D,l[i-1].t);gl.uniform2f(down.u.r,.5/l[i-1].w,.5/l[i-1].h);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);}
  gl.useProgram(up.p);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);let nm=1;for(let i=l.length-1;i>1;i--){gl.bindFramebuffer(gl.FRAMEBUFFER,l[i-1].f);gl.viewport(0,0,l[i-1].w,l[i-1].h);gl.bindTexture(gl.TEXTURE_2D,l[i].t);gl.uniform2f(up.u.r,1/l[i].w,1/l[i].h);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);nm=1+nm*.82;}gl.disable(gl.BLEND);
  gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,W,Hh);gl.useProgram(post.p);gl.bindTexture(gl.TEXTURE_2D,l[0].t);gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,l[1].t);gl.uniform1i(post.u.S,0);gl.uniform1i(post.u.B,1);gl.uniform1f(post.u.n,nm);gl.uniform1f(post.u.ex,1.5);gl.uniform1f(post.u.tm,now);gl.uniform2f(post.u.res,W,Hh);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);gl.activeTexture(gl.TEXTURE0);}
// ------------------------------------------------------------ sound: five squares, five notes; fast enough, and the turns themselves become one
let ac=null,bus,hum,humG,quiet=true;const TUNE=[440,523.25,659.26,587.33,493.88];
function audio(){if(ac)return;ac=new (self.AudioContext||self.webkitAudioContext)();bus=ac.createGain();bus.gain.value=.5;const cv_=ac.createConvolver(),n=ac.sampleRate*3.2,ir=ac.createBuffer(2,n,ac.sampleRate);for(let c=0;c<2;c++){const d=ir.getChannelData(c);for(let i=0;i<n;i++)d[i]=(Math.random()*2-1)*Math.exp(-i/n*6.5);}cv_.buffer=ir;const wet=ac.createGain();wet.gain.value=.5;bus.connect(ac.destination);bus.connect(cv_);cv_.connect(wet);wet.connect(ac.destination);hum=ac.createOscillator();hum.type='triangle';humG=ac.createGain();humG.gain.value=0;hum.connect(humG);humG.connect(bus);hum.start();}
function pluck(f,g){const t=ac.currentTime,o=ac.createOscillator(),q=ac.createGain(),o2=ac.createOscillator();o.frequency.value=f;o2.type='triangle';o2.frequency.value=f/2;q.gain.setValueAtTime(0,t);q.gain.linearRampToValueAtTime(g,t+.006);q.gain.exponentialRampToValueAtTime(.0004,t+1.3);o.connect(q);o2.connect(q);q.connect(bus);o.start(t);o2.start(t);o.stop(t+1.4);o2.stop(t+1.4);}
function tick(){if(quiet||!ac)return;if(rate<16||turn%Math.ceil(rate/16)===0)pluck(TUNE[turn%5]*(turn%10>4?1:.5),.10);}
// ------------------------------------------------------------ words and controls
const say=$('#say'),nT=$('#n-turn'),nA=$('#n-alive'),bP=$('#b-play');let told='';
const tell=s=>{if(s!==told){told=s;say.textContent=s;}};
function label(){bP.textContent=playing?'Pause':turn?'Play on':'Play';bP.setAttribute('aria-pressed',playing);root.classList.toggle('run',turn>0);nT.textContent=turn.toLocaleString('en-US');nA.textContent=alive.toLocaleString('en-US');}
function edit(cells){start(cells);mode='edit';playing=false;T=1;rate=0;since=0;pitch=0;zoom=1;yaw=-1.42;tell(cells.length?'Tap squares to change the first move, then press play.':'Tap any squares to light them. That is your first move.');label();}
function play(on){if(on&&!alive&&!turn){tell('Light at least three squares first.');return;}if(on&&mode==='edit'){mode='grow';since=0;rate=0;tell('Now it plays itself.');}playing=on;if(!on&&humG)humG.gain.setTargetAtTime(0,ac.currentTime,.05);label();}
const gen=(k,seedN)=>{let s=seedN>>>0;const r=()=>{s=s+0x6D2B79F5|0;let t=Math.imul(s^s>>>15,1|s);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};const o=new Set(),p=.30+.18*r();for(let i=0;i<k;i++)for(let j=0;j<=i;j++)if(r()<p)for(const[a,b]of[[i,j],[j,i]])for(const x of[a,-1-a])for(const y of[b,-1-b])o.add((C+y)*N+C+x);return[...o].flatMap(q=>[q%N,q/N|0]);};
const rle=(s,ox,oy)=>{const o=[];let x=0,y=0,n='';for(const c of s){if(c>='0'&&c<='9'){n+=c;continue;}const k=+n||1;n='';if(c==='o')for(let i=0;i<k;i++)o.push(C+ox+x+i,C+oy-y);if(c==='$'){y+=k;x=0;}else x+=k;}return o;};
const GOOD=self.CATHEDRALS||[1];let gi=Math.random()*GOOD.length|0;
const SET={five:()=>[C,C+1,C+1,C+1,C-1,C,C,C,C,C-1],acorn:()=>rle('bo$3bo$2o2b3o',-3,1),gun:()=>rle('24bo$22bobo$12b2o6b2o12b2o$11bo3bo4b2o12b2o$2o8bo5bo3b2o$2o8bo3bob2o4bobo$10bo5bo7bo$11bo3bo$12b2o',-18,4),mirror:()=>gen(7,GOOD[gi=(gi+1)%GOOD.length]),clear:()=>[]};
for(const b of root.querySelectorAll('[data-set]'))b.onclick=()=>{root.querySelectorAll('[data-set]').forEach(q=>q.setAttribute('aria-pressed',q===b));edit(SET[b.dataset.set]());if(b.dataset.set!=='clear')tell({five:'Five squares. They will take 1,103 turns to settle.',acorn:'Seven squares. They keep going for 5,206 turns.',gun:'Thirty-six squares that fire a glider every thirty turns, for ever.',mirror:'Begin with symmetry, and it never breaks.'}[b.dataset.set]);};
bP.onclick=()=>play(!playing);$('#b-again').onclick=()=>edit(seed);$('#b-step').onclick=()=>{if(!alive&&!turn)return play(true);if(mode==='edit'){mode='grow';}playing=false;step();goal=turn+1;label();};
const sp=$('#speed'),spO=$('#speed-o'),setS=()=>{maxRate=Math.round(2**(+sp.value));spO.textContent=maxRate+(maxRate>1?' turns a second':' turn a second');};sp.oninput=setS;setS();
$('#b-sound').onclick=e=>{audio();ac.resume();quiet=!quiet;e.currentTarget.setAttribute('aria-pressed',!quiet);e.currentTarget.textContent=quiet?'Sound off':'Sound on';if(quiet)humG.gain.setTargetAtTime(0,ac.currentTime,.05);};
let drag=null,moved=0,goal=1;const pts=new Map();let pinch=0;
cv.addEventListener('pointerdown',e=>{cv.setPointerCapture(e.pointerId);pts.set(e.pointerId,[e.clientX,e.clientY]);keys=false;if(pts.size===2){const[a,b]=[...pts.values()];pinch=Math.hypot(a[0]-b[0],a[1]-b[1])*zoom;}drag=[e.clientX,e.clientY];moved=0;});
cv.addEventListener('pointermove',e=>{if(pts.has(e.pointerId))pts.set(e.pointerId,[e.clientX,e.clientY]);if(!drag){hover=mode==='edit'&&e.pointerType==='mouse'?at(e.clientX,e.clientY):null;return;}
  if(pts.size===2){const[a,b]=[...pts.values()];zoom=Math.max(.35,Math.min(2.2,pinch/Math.hypot(a[0]-b[0],a[1]-b[1])));moved=99;return;}
  const x=e.clientX-drag[0],y=e.clientY-drag[1];moved+=Math.abs(x)+Math.abs(y);if(moved>7){yaw-=x*.006;yawV=-x*.12;pitch=Math.max(-.12,Math.min(1.2,pitch+y*.005));}drag=[e.clientX,e.clientY];});
const lift=e=>{pts.delete(e.pointerId);if(drag&&moved<=7&&e.type==='pointerup'&&mode==='edit'){const c=at(e.clientX,e.clientY);if(c)flip(c);}if(!pts.size)drag=null;};cv.addEventListener('pointerup',lift);cv.addEventListener('pointercancel',lift);cv.addEventListener('pointerleave',()=>hover=null);
cv.addEventListener('wheel',e=>{if(mode==='edit'||!(e.ctrlKey||e.metaKey))return;e.preventDefault();zoom=Math.max(.35,Math.min(2.2,zoom*Math.exp(e.deltaY*.004)));},{passive:false});
function flip(c){const s=[];let had=false;for(let i=0;i<seed.length;i+=2)if(seed[i]===c[0]&&seed[i+1]===c[1])had=true;else s.push(seed[i],seed[i+1]);if(!had)s.push(c[0],c[1]);const y=yaw,p=pitch;edit(s);yaw=y;pitch=p;root.querySelectorAll('[data-set]').forEach(q=>q.setAttribute('aria-pressed',false));if(!quiet&&ac)pluck(TUNE[s.length/2%5],.12);}
cv.addEventListener('keydown',e=>{const m={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,1],ArrowDown:[0,-1]}[e.key];if(m&&mode==='edit'){keys=true;cursor=[cursor[0]+m[0],cursor[1]+m[1]];e.preventDefault();}else if(m){yaw+=m[0]*.12;pitch=Math.max(-.12,Math.min(1.2,pitch+m[1]*.06));e.preventDefault();}else if(e.key===' '&&mode==='edit'){keys=true;flip(cursor);e.preventDefault();}else if(e.key==='Enter'){play(!playing);e.preventDefault();}});
// ------------------------------------------------------------ the clock
let prev=0,seen=false,acc=0,slow=0,frames=0;
function frame(ms){if(!seen){prev=0;return;}requestAnimationFrame(frame);const now=ms/1000,dt=Math.min(.2,prev?now-prev:.016),real=prev?now-prev:.016;prev=now;
  if(playing){since+=dt;rate=Math.min(maxRate,1.4*Math.exp(since*.62));let budget=performance.now()+9;
    T+=rate*dt;let k=0;while(T>turn+1){if(performance.now()>budget&&k){T=turn+1;break;}step();k++;if(turn>=16380){play(false);break;}}
    if(hum&&!quiet){const f=Math.max(20,rate);hum.frequency.setTargetAtTime(f,ac.currentTime,.05);humG.gain.setTargetAtTime(rate>22?.16:0,ac.currentTime,.2);}
    if(!alive){tell(turn<2?'It died at once. Three neighbors make a birth: try a small clump.':`It died on turn ${turn.toLocaleString('en-US')}.`);play(false);}
    else if(settled){tell(`Settled on turn ${settled.toLocaleString('en-US')}. Nothing new will ever happen here.`);if(turn>settled+140){play(false);}}
    label();}
  else if(mode==='grow')T=ease(T,Math.max(T,turn+1),1-Math.exp(-dt*9));
  draw(now,dt);
  if(real>.030&&document.visibilityState==='visible')slow++;frames++;if(frames===50){if(slow>26&&scale>.55)scale*=.8;frames=slow=0;}}
new IntersectionObserver(e=>{const s=e[0].isIntersecting;if(s&&!seen){seen=true;requestAnimationFrame(frame);}else if(!s){seen=false;}},{threshold:.05}).observe(cv);
cv.addEventListener('webglcontextlost',e=>{e.preventDefault();seen=false;tell('The graphics card took a break. Reload the page to bring the board back.');});
edit(SET.five());tell('Five squares. They will take 1,103 turns to settle.');self.toy={cam:dt=>view(dt),step,play,edit,get turn(){return turn},get alive(){return alive},get settled(){return settled},draw:t=>draw(t,.016),set T(v){T=v},get layers(){return layers}};
}}
