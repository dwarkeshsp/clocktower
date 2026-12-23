// The path tracer. Plain data and inline functions: g++ and nvcc compile the same film.
// The board is the floor (z=0). Every turn the whole past is lifted, and the next turn is played underneath it.
#pragma once
#include "grid.h"
#define PI_ 3.14159265358979f
struct Light{uint32_t x,y;int z;float cdf;};
struct Ember{f3 p,v,c;float r;};
struct Params{
  int W,H,spp,frame,maxB;
  f3 co,cf,cu,dco,dcf,dcu;float fov,aper,focus,shift,clip;
  Grid g;int hasAux;Grid aux;f3 auxO,auxU,auxV,auxN;float auxS;f3 auxCol;  // aux: numerals standing in the scene, built from cells too
  float cx,cy,hs,T,dT,depth,crumble;
  f3 sunDir,sunCol;float sunR,skyGlow,stars;f3 skyTop,skyMid,skyHor;
  float fogC,fogD,fogH,fogG,fogN,fogS;f3 fogAlb,fogOff;const float*noise;
  float floorOn,floorRough,floorLine;f3 floorAlb;
  float hotPow,hotLen,actLen,actMix,litK;f3 stone,stone2,metalC;float gold,stoneRough,metalRough;f3 hotTint;float hueMix;
  const Light*lights;int nLights;float wTotal;
  float expo,bloom,grain,vig,sat,power,tm,edge,sunDisc;f3 slope;
  float xT,xW;const float*digits;float digA,digLive,digBorn,digDie;f3 digCol,lineCol;float lineR,auxZ0,auxZ1;const float*signs;float pu0,pu1,pu2,pu3,pu4,sgN,sgA;float litR,tileIn,tileEdge,tileR,digR,boxX,boxY,boxA,boxN,signNear,signOn,signGhost,signX,signV,signP,signY,signZ,signH,signUp,signDir,signOff,signLo,signHi;f3 signCol,signCold;
  f3 cnO,dcnO,cnU,cnV,cs0,cs1,cs2,cs3,cs4,cs5,cs6,cs7,cs8,cs9;float cnH,cnW,cnA,cnK,cnB,cnC,cnS;int cnN;float frA,frZ,frU,frD,frR,frN;  // the turn counter: numerals on the floor beside the tower
  float crust,crT,crD,stoneTex,emb,embR,embH,embS,embZ,embI;const Ember*embL;int nEmb;
};
struct Surf{f3 p,n,ng,alb,emit;float rough,metal,f0;};
HD f3 toG(const Params&P,f3 w,float T){return F3(w.x+P.cx,w.y+P.cy,T-w.z/P.hs);}
HD f3 dirG(const Params&P,f3 d){return F3(d.x,d.y,-d.z/P.hs);}
HD float vnoise(f3 p){int ix=(int)floorf(p.x),iy=(int)floorf(p.y),iz=(int)floorf(p.z);float fx=p.x-ix,fy=p.y-iy,fz=p.z-iz;fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy);fz=fz*fz*(3-2*fz);
  float r=0;for(int k=0;k<8;k++){float w=((k&1)?fx:1-fx)*((k&2)?fy:1-fy)*((k&4)?fz:1-fz);r+=w*hashf(hash3(ix+(k&1),iy+((k>>1)&1),iz+(k>>2)));}return r;}
HD float fbm(f3 p,int o){float a=.5f,r=0;for(int i=0;i<o;i++){r+=a*vnoise(p);p=p*2.03f+F3(17.3f,9.1f,4.7f);a*=.5f;}return r;}
HD float tex3(const float*t,f3 p){const int N=128;int x=(int)floorf(p.x),y=(int)floorf(p.y),z=(int)floorf(p.z);float fx=p.x-x,fy=p.y-y,fz=p.z-z;const int m=N-1;int x1=(x+1)&m,y1=(y+1)&m,z1=(z+1)&m;x&=m;y&=m;z&=m;
  #define T_(a,b,c) t[((c)*N+(b))*N+(a)]
  float r=mixf(mixf(mixf(T_(x,y,z),T_(x1,y,z),fx),mixf(T_(x,y1,z),T_(x1,y1,z),fx),fy),mixf(mixf(T_(x,y,z1),T_(x1,y,z1),fx),mixf(T_(x,y1,z1),T_(x1,y1,z1),fx),fy),fz);
  #undef T_
  return r;}
HD f3 blackbody(float t){f3 c=F3(smooth(0.f,.35f,t),powf(smooth(.10f,1.25f,t),1.9f)*.80f,powf(smooth(.45f,1.5f,t),2.4f)*.60f);return c*(t*t*t*6.f+t*.35f);}
HD f3 skyCol(const Params&P,f3 d,bool primary){
  float z=d.z;f3 c=z>0?mix3(mix3(P.skyHor,P.skyMid,smooth(0.f,.24f,z)),P.skyTop,smooth(.10f,.8f,z)):P.skyHor*mixf(1.f,.3f,sat(-z*4));
  float s=dot(d,P.sunDir);if(primary&&P.sunDisc>0){float a=acosf(clampf(s,-1.f,1.f));c+=P.sunCol*(P.sunDisc*(1-smooth(P.sunR*.85f,P.sunR*1.1f,a)));}if(P.skyGlow>0&&s>0){float a=acosf(fminf(1.f,s));c+=P.sunCol*(P.skyGlow*(.05f*expf(-a*a*7.f)+.22f*expf(-a*16.f)+.5f*expf(-a*60.f)));}
  if(primary&&P.stars>0&&z>-.05f){for(int L=0;L<2;L++){f3 q=d*(L?520.f:210.f);int x=(int)floorf(q.x),y=(int)floorf(q.y),k=(int)floorf(q.z);uint32_t h=hash3(x+L*977,y,k);if((h&1023)<(L?5u:2u)){f3 o=F3(x+.5f,y+.5f,k+.5f)-q;float r2=dot(o,o);c+=mix3(F3(1.f,.82f,.66f),F3(.7f,.84f,1.f),hashf(hash1(h+5)))*(P.stars*expf(-r2*22.f)*(.12f+2.4f*powf(hashf(hash1(h)),7.f))*smooth(-.02f,.2f,z));}}}
  return c;}
HD int runLen(const Grid&g,int x,int y,int z,int dz,int n,int zmin,int zmax){int k=0;while(k<n){z+=dz;if(z<zmin||z>zmax||!occ(g,x,y,z))break;k++;}return k;}
// A fire that climbs the shaft after the camera: hottest at its own height, licking upward in tongues, dying off above and more slowly below.
HD float fireFront(const Params&P,int x,int y,float age){
  float dx=x+.5f-P.cx,dy=y+.5f-P.cy,r=sqrtf(dx*dx+dy*dy);if(r>P.frR)return 0;float h=age*P.hs-P.frZ-P.frN*(vnoise(F3(x*.31f,y*.31f,P.crT*2.2f))-.5f);
  return P.frA*expf(h>0?-h/P.frU:h/P.frD)*(1-smooth(P.frR*.6f,P.frR,r));}
// Heat: every birth is hot and cools with age, so what is busy glows and what has settled goes dark, even in the present.
HD float heatAt(const Params&P,const Grid&g,int x,int y,int z,float age,int zmin){
  float k=expf(-fmaxf(age,0.f)/P.hotLen),fr=P.frA>0?fireFront(P,x,y,age):0.f;if(k<.004f)return fr<.004f?0.f:fr;float act=1;if(P.actMix>0){int L=runLen(g,x,y,z,-1,24,zmin,z);act=mixf(1.f,expf(-L/P.actLen),P.actMix);}return fmaxf(k*act,fr);}
HD f3 emitOf(const Params&P,float heat,int x,int y,int z){
  f3 e=blackbody(heat*(.9f+.22f*hashf(hash3(x,y,z)))*1.15f);if(P.hueMix>0){float l=lum(e);e=mix3(e,P.hotTint*l*1.4f,P.hueMix);}if(z==0&&(P.pu0>0||P.pu1>0||P.pu2>0||P.pu3>0||P.pu4>0)){float a=(x==513&&y==514)?P.pu0:(x==513&&y==513)?P.pu1:(x==512&&y==513)?P.pu2:(x==513&&y==512)?P.pu3:(x==514&&y==512)?P.pu4:0.f;e*=1+a;}return e*P.hotPow;}
#define DIG 384
#ifndef CRG
#define CRG 1.75f
#endif
HD float glyph(const float*d,int n,float u,float v){u=u*DIG-.5f;v=v*DIG-.5f;int x=(int)floorf(u),y=(int)floorf(v);float fx=u-x,fy=v-y;auto g=[&](int i,int j){return (i<0||j<0||i>=DIG||j>=DIG)?0.f:d[(n*DIG+j)*DIG+i];};return mixf(mixf(g(x,y),g(x+1,y),fx),mixf(g(x,y+1),g(x+1,y+1),fx),fy);}
HD int around(const Grid&g,int x,int y,int z){int c=0;for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++)if((i||j)&&occ(g,x+i,y+j,z))c++;return c;}
HD float digFade(const Params&P,float x,float y){return P.digA*(P.digR>0?1-smooth(P.digR-1.2f,P.digR,sqrtf(x*x+y*y)):1.f);}
HD float boxGlow(const Params&P,float gx,float gy){   // one square looks at its eight neighbours, clockwise from the top left
  float dx=gx-P.boxX,dy=gy-P.boxY,m=fmaxf(fabsf(dx),fabsf(dy));if(m>1.62f)return 0;float ring=1-smooth(.0f,.03f,fabsf(m-1.5f)-.010f),in=1-smooth(.0f,.03f,fabsf(m-.5f)-.012f),s=0;int i=(int)floorf(dx+.5f),j=(int)floorf(dy+.5f);
  if((i||j)&&m<1.5f){int k=j==1?i+1:i==1?3-j:j==-1?5-i:7;float a=P.boxN-k,e=.5f-fmaxf(fabsf(dx-i),fabsf(dy-j));if(a>=0)s=smooth(.03f,.07f,e)*(.10f+.95f*expf(-a*1.15f))*fminf(1.f,a*6);}
  return P.boxA*(.8f*ring+.9f*in+s);}
HD float tileGain(const Params&P,float gx,float gy){float u=fmodf(gx-64.f,2048.f),v=fmodf(gy-64.f,2048.f);float e=fminf(fminf(u-196.f,1868.f-u),fminf(v-132.f,1852.f-v));float w=P.tileEdge;if(P.tileR>0){float x=gx-P.cx,y=gy-P.cy;w*=expf(-(x*x+y*y)/(P.tileR*P.tileR));}return mixf(w,P.tileIn,smooth(0.f,40.f,e));}
// Close to the lens a hot block is cooling lava: dark plates drift over a brighter network of cracks. The pattern rides along with its block.
HD float lava(const Params&P,f3 c,float&vein){
  float a=fbm(c*1.9f+F3(0,0,P.crT*.10f),3),b=fbm(c*1.9f+F3(5.2f,1.3f,-P.crT*.08f),3);f3 q=c*2.3f+F3(a,b,a-b)*2.1f;float r=fbm(q,4)*1.067f;
  vein=smooth(.90f,.995f,1-fabsf(2*r-1));return smooth(.28f,.60f,fbm(q*1.6f+F3(3,8,1),3)*1.14f);}
HD float footprint(const Params&P,f3 p){return len(p-P.co)*2*tanf(P.fov*.5f*PI_/180)/P.H;}
HD Surf shade(const Params&P,const Hit&h,f3 p,float T,bool fine){
  Surf s;s.p=p;s.f0=.04f;const Grid&g=P.g;int x=h.x,y=h.y,z=h.z,zmax=(int)ceilf(T)-1,zmin=(int)fmaxf(0.f,floorf(T-P.depth));
  f3 q=toG(P,p,T);float u=q.x-x,v=q.y-y,w=q.z-z;int gz=h.axis==2?h.sgn:0;
  s.ng=F3(h.axis==0?h.sgn:0,h.axis==1?h.sgn:0,h.axis==2?-h.sgn:0);
  // rounded edges: lean the normal over the edge wherever the neighbour across it is missing
  const float r=.12f;f3 lean=F3(0);int ax=h.axis==0?h.sgn:0,ay=h.axis==1?h.sgn:0;
  if(h.axis!=0){float e=fminf(u,1-u);int s1=u<.5f?-1:1;if(e<r&&!occ(g,x+s1,y,z)&&!occ(g,x+s1,y+ay,z+gz))lean.x+=s1*(1-e/r);}
  if(h.axis!=1){float e=fminf(v,1-v);int s1=v<.5f?-1:1;if(e<r&&!occ(g,x,y+s1,z)&&!occ(g,x+ax,y+s1,z+gz))lean.y+=s1*(1-e/r);}
  if(h.axis!=2){float rz=r/P.hs,e=fminf(w,1-w);int s1=w<.5f?-1:1,z1=z+s1;if(e<rz&&!(z1<=zmax&&z1>=zmin&&occ(g,x,y,z1))&&!(z1<=zmax&&z1>=zmin&&occ(g,x+ax,y+ay,z1)))lean.z-=s1*(1-e/rz);}
  s.n=norm(s.ng+lean*.8f);
  float foot=(P.crust>0||P.stoneTex>0)?footprint(P,p):1.f;f3 rc=F3(q.x,q.y,q.z*P.hs);float chip=1;
  if(fine&&P.stoneTex>0&&foot<.30f){float f=P.stoneTex*(1-smooth(.06f,.30f,foot)),a=fbm(rc*3.1f,3),e=.06f;chip=mixf(1.f,.58f+.80f*a+.18f*vnoise(rc*17.f),f);
    f3 gr=F3(fbm((rc+F3(e,0,0))*3.1f,3)-a,fbm((rc+F3(0,e,0))*3.1f,3)-a,-(fbm((rc+F3(0,0,e))*3.1f,3)-a))/e;s.n=norm(s.n-(gr-s.ng*dot(gr,s.ng))*(.22f*f));}
  int up=runLen(g,x,y,z,1,20,zmin,zmax),dn=runLen(g,x,y,z,-1,20,zmin,zmax);float last=smooth(4.f,18.f,(float)(up+dn));
  float cell=hashf(hash3(x,y,z>>3)),cz=hashf(hash3(z,x>>2,y>>2)),n1=fbm(F3(x*.045f,y*.045f,z*.03f),3);
  f3 stone=mix3(P.stone,P.stone2,smooth(.32f,.62f,n1))*((.90f+.14f*cell+.05f*cz)*chip);
  float g1=P.gold*(1-last);
  s.metal=g1;s.alb=mix3(stone,P.metalC*(.88f+.16f*cell),g1);s.rough=clampf(mixf(P.stoneRough,P.metalRough,g1)+.10f*(cell-.5f),.05f,1.f);
  s.emit=F3(0);if(P.hotPow>0){float heat=heatAt(P,g,x,y,z,T-z-w,zmin);if(heat>0){float he=heat,gn=1;if(P.crust>0&&foot<.22f){float f=P.crust*(1-smooth(.05f,.22f,foot)),vn;f3 of=F3(hashf(hash3(x,y,z)),hashf(hash3(y,z,x+7)),hashf(hash3(z,x,y+13)))*23.f;float pl=lava(P,rc+of,vn);he=heat*(1-f*(.12f+.46f*pl)*(1-vn))*(1+f*.12f*vn);gn=1+CRG*f;}
    s.emit=emitOf(P,he,x,y,z)*gn;if(P.edge>0){float e=1;if(h.axis!=0)e=fminf(e,fminf(u,1-u));if(h.axis!=1)e=fminf(e,fminf(v,1-v));s.emit*=mixf(1.f,smooth(0.f,.16f,e),P.edge);}float k=smooth(.03f,.5f,heat);s.alb=mix3(s.alb,F3(.04f,.03f,.03f),k);s.metal*=1-k;
    if(P.digA>0&&z==zmax){int c=around(g,x,y,z);bool dies=c<2||c>3;if(dies)s.emit=mix3(s.emit,F3(s.emit.x*.16f,s.emit.y*.03f,s.emit.z*.01f),P.digDie);else s.emit*=1+.35f*P.digLive;if(h.axis==2){float A=digFade(P,p.x+1,p.y+1),cv=glyph(P.digits,c,u,1-v),rim=smooth(.50f,1.f,fmaxf(fabsf(u-.5f),fabsf(v-.5f))*2);s.emit=mix3(s.emit*(1-mixf(.93f,.62f,rim)*A),emitOf(P,fminf(1.05f,heat*1.04f),x,y,z)*(3.6f*(dies?1-P.digDie:1.f)),cv*A);if(dies)s.emit+=F3(1.f,.10f,.025f)*(2.2f*cv*A*P.digDie);}}}
    if(P.tileIn>0)s.emit*=tileGain(P,p.x+P.cx,p.y+P.cy);
    if(P.boxA>0&&h.axis==2&&z==zmax)s.emit+=F3(.80f,.90f,1.f)*(3.4f*boxGlow(P,p.x+P.cx,p.y+P.cy));}
  return s;}
HD Surf shadeFloor(const Params&P,f3 p,float dist,float T){
  Surf s;s.p=p;s.ng=s.n=F3(0,0,1);s.emit=F3(0);s.f0=.05f;s.metal=0;s.alb=P.floorAlb;
  float a=fbm(F3(p.x*.035f,p.y*.035f,1.7f),4),b=fbm(F3(p.x*.7f,p.y*.7f,5.1f),3);s.rough=clampf(P.floorRough*(.35f+1.25f*a+.35f*b),.015f,1.f);s.alb=s.alb*(.7f+.6f*b);
  if(P.floorLine>0){float gx=fabsf(p.x-floorf(p.x+.5f)),gy=fabsf(p.y-floorf(p.y+.5f)),w=fmaxf(.022f,dist*.0006f),e=fminf(gx,gy);float k=(1-smooth(w*.5f,w,e))*fminf(1.f,.022f/w)*P.floorLine;s.alb=mix3(s.alb,F3(.16f,.17f,.19f),k);s.rough=mixf(s.rough,.55f,k);if(maxc(P.lineCol)>0){float r=sqrtf(p.x*p.x+p.y*p.y);s.emit=P.lineCol*(k*(P.lineR>0?expf(-(r*r)/(P.lineR*P.lineR)):1.f));}}
  if(P.boxA>0&&dist<200)s.emit+=F3(.75f,.88f,1.f)*(.8f*boxGlow(P,p.x+P.cx,p.y+P.cy));
  if(P.digA>0&&dist<200){float gx=p.x+P.cx,gy=p.y+P.cy;int x=(int)floorf(gx),y=(int)floorf(gy),z=(int)ceilf(T)-1;float u=gx-x,v=gy-y;if(!occ(P.g,x,y,z)){int c=around(P.g,x,y,z);if(c>0){float A=digFade(P,p.x+1,p.y+1),cv=glyph(P.digits,c,u,1-v);bool b=c==3;s.emit+=P.digCol*(cv*A*(b?1.f+2.2f*P.digBorn:1.f-.75f*sat(fmaxf(P.digBorn,fmaxf(P.digLive,P.digDie)))));if(b&&P.digBorn>0){float e=fminf(fminf(u,1-u),fminf(v,1-v)),vn,pl=lava(P,F3(gx,gy,.3f)+F3(7,3,0),vn),hh=fminf(1.05f,.27f+.23f*P.digBorn);s.emit=mix3(s.emit,emitOf(P,hh*(1-(.10f+.42f*pl)*(1-vn)),x,y,1)*(.55f+.75f*P.digBorn),(1-.97f*cv*A)*sat(P.digBorn)*smooth(.025f,.075f,e))+F3(1.f,.93f,.80f)*(2.6f*cv*A*sat(P.digBorn));}}}}
  return s;}
HD float G1(float c,float a2){return 2*c/(c+sqrtf(a2+(1-a2)*c*c));}
HD f3 fres(f3 f0,float c){float k=1-sat(c),k2=k*k;return f0+(F3(1)-f0)*(k2*k2*k);}
HD float specProb(const Surf&s,float nv){f3 f0=mix3(F3(s.f0),s.alb,s.metal);float pf=maxc(fres(f0,nv)),pd=maxc(s.alb)*(1-s.metal);return pd<=1e-4f?1.f:clampf(pf/(pf+pd),.12f,.92f);}
HD f3 evalBrdf(const Surf&s,f3 v,f3 l,float&pdf){   // includes the cosine
  pdf=0;float nl=dot(s.n,l),nv=fmaxf(dot(s.n,v),1e-3f);if(nl<=0||dot(s.ng,l)<=0)return F3(0);f3 h=norm(v+l);float nh=fmaxf(dot(s.n,h),0.f),vh=fmaxf(dot(v,h),0.f),a=fmaxf(s.rough*s.rough,2e-3f),a2=a*a,dd=nh*nh*(a2-1)+1,D=a2/(PI_*dd*dd);
  f3 F=fres(mix3(F3(s.f0),s.alb,s.metal),vh);float gv=G1(nv,a2);f3 spec=F*(D*G1(nl,a2)*gv/(4*nl*nv));float ps=specProb(s,nv);pdf=ps*D*gv/(4*nv)+(1-ps)*nl/PI_;
  return (s.alb*((1-s.metal)/PI_)*(F3(1)-F)+spec)*nl;}
HD f3 vndf(f3 v,float a,Rng&R){float u1=rnd(R),u2=rnd(R);f3 vh=norm(F3(a*v.x,a*v.y,v.z));float phi=2*PI_*u1,z=(1-u2)*(1+vh.z)-vh.z,sn=sqrtf(sat(1-z*z));f3 h=F3(sn*cosf(phi),sn*sinf(phi),z)+vh;return norm(F3(a*h.x,a*h.y,fmaxf(1e-6f,h.z)));}
HD bool sampleBrdf(const Surf&s0,f3 v,Rng&R,f3&l,f3&wt,float&pdf){
  Surf s=s0;if(dot(s.n,v)<=1e-3f)s.n=s.ng;f3 n=s.n,t,b;basis(n,t,b);f3 lv=F3(dot(v,t),dot(v,b),fmaxf(dot(v,n),1e-3f));float ps=specProb(s,lv.z);
  if(rnd(R)<ps){float a=fmaxf(s.rough*s.rough,2e-3f);f3 h=vndf(lv,a,R),ll=reflect3(-lv,h);if(ll.z<=0)return false;l=norm(t*ll.x+b*ll.y+n*ll.z);}
  else{float r1=2*PI_*rnd(R),r2=rnd(R),r=sqrtf(r2);l=norm(t*(r*cosf(r1))+b*(r*sinf(r1))+n*sqrtf(1-r2));}
  f3 f=evalBrdf(s,v,l,pdf);if(pdf<=1e-9f)return false;wt=f/pdf;return true;}
// Fog: a constant part, plus a layer that lies on the board and thins with height, broken up by drifting noise. Delta tracking.
HD float fogDens(const Params&P,f3 p){float h=P.fogC;if(P.fogD>0){float e=P.fogD*expf(-fmaxf(p.z,0.f)/P.fogH);if(P.fogN>0)e*=mixf(1.f,sat(tex3(P.noise,(p+P.fogOff)*P.fogS)*2.2f-.55f)*1.6f,P.fogN);h+=e;}return h;}
HD float fogMaxAlong(const Params&P,f3 o,f3 d,float t0,float t1){float z=fmaxf(0.f,fminf(o.z+d.z*t0,o.z+d.z*t1));return P.fogC+P.fogD*(P.fogN>0?mixf(1.f,1.6f,P.fogN):1.f)*expf(-z/P.fogH);}
HD float fogSample(const Params&P,f3 o,f3 d,float tmax,Rng&R){   // distance to the next scattering, or 1e30
  float t=0;tmax=fminf(tmax,9000.f);for(int i=0;i<256&&t<tmax;i++){float seg=fminf(tmax,t+fmaxf(40.f,P.fogH*.7f)),m=fogMaxAlong(P,o,d,t,seg);if(m<1e-9f){t=seg;continue;}float s=t-logf(1-rnd(R)*.9999999f)/m;if(s>=seg){t=seg;continue;}t=s;if(rnd(R)*m<fogDens(P,o+d*t))return t;}return 1e30f;}
HD float fogTrans(const Params&P,f3 o,f3 d,float t){   // smooth estimate is enough for shadows: the mean density, in closed form
  float a=P.fogC*fminf(t,9000.f);if(P.fogD>0){float e=P.fogD*(P.fogN>0?mixf(1.f,.62f,P.fogN):1.f)*expf(-fmaxf(o.z,0.f)/P.fogH),k=d.z/P.fogH;a+=fabsf(k*t)<1e-3f?e*t:e*(1-expf(-clampf(k*t,-50.f,50.f)))/k;}return expf(-a);}
HD float hg(float g,float c){float k=1+g*g-2*g*c;return (1-g*g)/(4*PI_*k*sqrtf(k));}
HD f3 hgSample(float g,f3 d,Rng&R){float u=rnd(R),c;if(fabsf(g)<1e-3f)c=1-2*u;else{float q=(1-g*g)/(1-g+2*g*u);c=(1+g*g-q*q)/(2*g);}float s=sqrtf(sat(1-c*c)),p=2*PI_*rnd(R);f3 t,b;basis(d,t,b);return norm(t*(s*cosf(p))+b*(s*sinf(p))+d*c);}
struct Pix{f3 c,alb,nor;float depth;};
HD f3 auxG(const Params&P,f3 w){f3 q=w-P.auxO;return F3(dot(q,P.auxU),dot(q,P.auxV),dot(q,P.auxN))/P.auxS;}
HD int sceneHit(const Params&P,f3 o,f3 d,float tmin,float T,Hit&h,float&t){   // 0 sky, 1 cell, 2 floor, 3 numeral
  t=1e30f;int kind=0;if(P.floorOn>0&&d.z<0){float tf=-o.z/d.z;if(tf>tmin){t=tf;kind=2;}}
  if(trace(P.g,toG(P,o,T),dirG(P,d),tmin,t,T-P.depth,T,h)){t=h.t;kind=1;}
  if(P.hasAux){Hit a;f3 dg=F3(dot(d,P.auxU),dot(d,P.auxV),dot(d,P.auxN))/P.auxS;if(trace(P.aux,auxG(P,o),dg,tmin,t,P.auxZ0,fminf(P.auxZ1,(float)P.aux.nz),a)){t=a.t;h=a;kind=3;}}
  return kind;}
HD bool blocked(const Params&P,f3 o,f3 l,float tmax,float T){Hit h;return trace(P.g,toG(P,o,T),dirG(P,l),0,tmax,T-P.depth,T,h);}
HD float cellH(const Params&P,int z,float T){return P.hs*clampf(T-z,0.f,1.f);}
// Choose a glowing cell in proportion to its power, then a point on its skin.
HD bool sampleLight(const Params&P,f3 p,float T,Rng&R,f3&l,float&dist,f3&Le,float&pdf){
  if(P.nLights<=0)return false;float u=rnd(R)*P.wTotal;int a=0,b=P.nLights-1;while(a<b){int m=(a+b)>>1;if(P.lights[m].cdf<=u)a=m+1;else b=m;}
  const Light&L=P.lights[a];float ps=(L.cdf-(a?P.lights[a-1].cdf:0.f))/P.wTotal,h=cellH(P,L.z,T);if(h<=0)return false;float A=2+4*h,v=rnd(R)*A,q=rnd(R),r=rnd(R);f3 c=F3(0),n;
  if(v<1){c=F3(q,r,1);n=F3(0,0,1);}else if(v<2){c=F3(q,r,0);n=F3(0,0,-1);}else{int k=(int)((v-2)/h);if(k>3)k=3;c.z=r;if(k==0){c.x=0;c.y=q;n=F3(-1,0,0);}else if(k==1){c.x=1;c.y=q;n=F3(1,0,0);}else if(k==2){c.x=q;c.y=0;n=F3(0,-1,0);}else{c.x=q;c.y=1;n=F3(0,1,0);}}
  float top=(T-L.z)*P.hs;f3 w=F3(L.x+c.x-P.cx,L.y+c.y-P.cy,top-h+c.z*h);f3 e=w-p;float d2=dot(e,e);dist=sqrtf(d2);l=e/dist;float cs=-dot(l,n);if(cs<=1e-4f)return false;
  int zmin=(int)fmaxf(0.f,floorf(T-P.depth));float heat=heatAt(P,P.g,L.x,L.y,L.z,w.z/P.hs,zmin);if(heat<=0)return false;Le=emitOf(P,heat,L.x,L.y,L.z);pdf=ps/A*d2/cs;return true;}
HD float litDeep(const Params&P){return P.frA>0?fmaxf(P.litK,(P.frZ+2.2f*P.frU)/P.hs):P.litK;}   // how many turns back a square can still give light
HD float lightWeight(const Params&P,int x,int y,int z,float T){if(P.litR>0){float ax=x+.5f-P.cx-P.co.x,ay=y+.5f-P.cy-P.co.y;if(ax*ax+ay*ay>P.litR*P.litR)return 0;}int zmin=(int)fmaxf(0.f,floorf(T-P.depth));float h=cellH(P,z,T);if(h<=0)return 0;float heat=heatAt(P,P.g,x,y,z,fmaxf(0.f,T-z-.5f),zmin);if(heat<.05f)return 0;return lum(blackbody(heat*1.15f))*(2+4*h);}
HD float lightPdf(const Params&P,const Hit&h,float T,float dist,f3 d,f3 ng){if(P.nLights<=0||T-h.z>litDeep(P))return 0;float w=lightWeight(P,h.x,h.y,h.z,T);if(w<=0)return 0;return w/P.wTotal/(2+4*cellH(P,h.z,T))*dist*dist/fmaxf(1e-4f,-dot(d,ng));}
#define SGW 384
#define SGH 640
#define SGN 16
HD float glyph10(const float*d,int n,float u,float v){u=u*SGW-.5f;v=v*SGH-.5f;int x=(int)floorf(u),y=(int)floorf(v);float fx=u-x,fy=v-y;auto g=[&](int i,int j){return (i<0||j<0||i>=SGW||j>=SGH)?0.f:d[(n*SGH+j)*SGW+i];};return mixf(mixf(g(x,y),g(x+1,y),fx),mixf(g(x,y+1),g(x+1,y+1),fx),fy);}
// numerals are cast from the same fire as the squares: white hot at the foot, dull red at the head, with a crust on them
HD f3 fireInk(const Params&P,float x,float y,float seed,float k){
  float vn,pl=lava(P,F3(x*2.6f+seed*3.7f,seed,y*2.6f),vn),h=k*mixf(1.10f,.60f,sat(y))*(1-P.crust*(.10f+.34f*pl)*(1-vn));return blackbody(h*1.15f)*(1+.5f*P.crust);}
HD f3 countGlow(const Params&P,f3 o,f3 d,float t,float sh){
  f3 n=cross(P.cnU,P.cnV),c=P.cnO+P.dcnO*sh;float dn=dot(d,n);if(fabsf(dn)<1e-6f)return F3(0);float s=dot(c-o,n)/dn;if(s<=1e-3f||s>=t)return F3(0);f3 w=o+d*s-c;float x=dot(w,P.cnU)/P.cnH,y=dot(w,P.cnV)/P.cnH;if(y<0||y>=1||x>.1f||x<-P.cnW)return F3(0);
  const f3*q=&P.cs0;float e=0;for(int i=0;i<P.cnN;i++){float u=(x-q[i].y)/(.6f*q[i].z),v=(y-P.cnB*(1-q[i].z))/q[i].z;if(u<0||u>=1||v<0||v>=1)continue;e=fmaxf(e,glyph10(P.signs,(int)q[i].x,u,1-v));}
  return e>0?mix3(fireInk(P,x,(y-P.cnB)/.86f,5,P.cnK),P.signCold*(.34f+.16f*fbm(F3(x*3.1f,2,y*3.1f),3)),P.cnC)*(e*P.cnA):F3(0);}
// fire that passes behind the counter is held back, like a sign on smoked glass, so the count can always be read
HD float countShade(const Params&P,f3 o,f3 d,float t,float sh){
  f3 n=cross(P.cnU,P.cnV),c=P.cnO+P.dcnO*sh;float dn=dot(d,n);if(fabsf(dn)<1e-6f)return 1;float s=dot(c-o,n)/dn;if(s<=1e-3f||s>=t)return 1;f3 w=o+d*s-c;float x=dot(w,P.cnU)/P.cnH,y=dot(w,P.cnV)/P.cnH;
  float dx=fmaxf(fmaxf(-P.cnW-x,x),0.f),dy=fmaxf(fmaxf(-y,y-.86f),0.f);return 1-P.cnS*(1-smooth(.02f,.62f,sqrtf(dx*dx+dy*dy)));}
// numbers that ride along with a stream of ships: slot n sits at signX + signV*(T - signP*n)
HD f3 signGlow(const Params&P,f3 o,f3 d,float t,float T){
  f3 L=F3(0);float zh=P.signH;                       // every numeral stands upright and faces the camera
  float zlo=fminf(o.z,o.z+d.z*fminf(t,1e5f)),zhi=fmaxf(o.z,o.z+d.z*fminf(t,1e5f));if(zlo>P.signZ+zh||zhi<P.signZ)return L;
  for(int n=(int)fmaxf(2.f,P.signLo);n<=(int)P.signHi;n++){if(P.signP*n>T)break;bool pr=true;for(int i=2;i*i<=n;i++)if(n%i==0){pr=false;break;}float br=pr?P.signOn:P.signGhost;if(br<=0)continue;if(P.sgA>0&&fabsf(P.sgN-n)<.5f)br*=1+P.sgA;
    float cx=P.signX+P.signV*(T-P.signP*n)+P.signOff,cy=P.signY,nx=P.co.x-cx,ny=P.co.y-cy,l=sqrtf(nx*nx+ny*ny);if(l<1e-3f)continue;nx/=l;ny/=l;float dn=d.x*nx+d.y*ny;if(fabsf(dn)<1e-6f)continue;
    float s=((cx-o.x)*nx+(cy-o.y)*ny)/dn;if(s<=1e-3f||s>=t)continue;float v=(o.z+d.z*s-P.signZ)/zh;if(v<0||v>=1)continue;float q=((o.x+d.x*s-cx)*-ny+(o.y+d.y*s-cy)*nx)/zh;
    int nd=n>99?3:n>9?2:1;float x=q/.6f+nd*.5f;int k=(int)floorf(x);if(k<0||k>=nd)continue;int dv=n;for(int i=0;i<nd-1-k;i++)dv/=10;
    float near_=smooth(P.signNear*.5f,P.signNear,l);float e=br*near_*glyph10(P.signs,dv%10,x-k,1-v);if(e>0)L+=pr?fireInk(P,q,(v-.07f)/.86f,(float)n,1.f)*e:P.signCold*e;}
  return L;}
HD f3 sparks(const Params&P,f3 o,f3 d,float tmax,float sh){
  f3 L=F3(0);float px=2*tanf(P.fov*.5f*PI_/180)/P.H*.75f;for(int i=0;i<P.nEmb;i++){const Ember&e=P.embL[i];f3 v=e.p+e.v*sh-o;float t=dot(v,d);if(t<=0||t>=tmax)continue;float d2=dot(v,v)-t*t,r=fmaxf(e.r,t*px);if(d2>r*r*2.2f)continue;L+=e.c*(expf(-1.6f*d2/(r*r))*(e.r*e.r)/(r*r));}return L;}
// Where the sparks are at a given second: each one is born on the hot squares, climbs, wanders and burns out.
inline int makeSparks(const Params&P,Ember*out,int cap){
  int n=std::min(cap,(int)P.emb);auto at=[&](int i,float tm,float&a,uint32_t&g){float life=2.8f+4.2f*hashf(hash3(i,3,991)),q=tm/life+hashf(hash3(i,4,991));int k=(int)floorf(q);a=q-k;g=hash3(i,k,55);auto H=[&](int j){return hashf(hash3((int)(g&0xffffff),j,7));};
      float r0=P.embR*sqrtf(H(1)),th=2*PI_*H(2),up=P.embH*(.35f+.65f*H(3))*a*(1.3f-.3f*a),w=P.embR*.45f*a;return F3(r0*cosf(th)+w*sinf(2*PI_*(a*(.7f+H(4))+H(5)))+w*.35f*sinf(2*PI_*(a*3.1f+H(6))),r0*sinf(th)+w*cosf(2*PI_*(a*(.6f+H(7))+H(8)))+w*.35f*sinf(2*PI_*(a*2.7f+H(9))),P.embZ+up);};
  for(int i=0;i<n;i++){float a,b;uint32_t g,g2;f3 p=at(i,P.crT,a,g),q=at(i,P.crT+.01f,b,g2);Ember&e=out[i];e.p=p;e.v=g==g2?(q-p)*(P.crD/.01f):F3(0);float u=hashf(hash3((int)(g&0xffffff),21,7));e.r=P.embS*(.45f+1.1f*u*u);float ht=powf(1-a,1.1f)*smooth(0.f,.05f,a)*(.8f+.2f*sinf(P.crT*(9+14*u)+40*u));e.c=blackbody(1.25f*ht+.12f)*(P.embI*smooth(0.f,.12f,1-a)*smooth(0.f,.04f,a));}
  return n;}
HD Pix path(const Params&P,int px,int py,int si){
  Rng R=seedRng(px+py*8192,si,P.frame*7919+13);Pix out;out.c=F3(0);out.alb=F3(0);out.nor=F3(0);out.depth=1e6f;
  float sh=rnd(R)-.5f,a0=2*PI_*rnd(R),r0=.5f*sqrtf(-logf(1-rnd(R)*.985f));float jx=.5f+r0*cosf(a0),jy=.5f+r0*sinf(a0),cth=tanf(P.fov*.5f*PI_/180);
  float sx=(px+jx-P.W*.5f)/(P.H*.5f)*cth,sy=(P.H*.5f-py-jy)/(P.H*.5f)*cth+P.shift;f3 cf=norm(P.cf+P.dcf*sh),cr=norm(cross(cf,P.cu+P.dcu*sh)),cu=cross(cr,cf);f3 o=P.co+P.dco*sh,d=cf+cr*sx+cu*sy;float T=P.T+P.dT*sh;
  if(P.aper>0){f3 fp=o+d*P.focus;float a=2*PI_*rnd(R),r=P.aper*sqrtf(rnd(R));o=o+cr*(r*cosf(a))+cu*(r*sinf(a));d=fp-o;}d=norm(d);
  f3 thr=F3(1),L=F3(0);float tmin=P.clip,pdfB=-1;bool fog=P.fogC>0||P.fogD>0,sun=maxc(P.sunCol)>0,aux0=false;float sg=0;
  for(int b=0;b<P.maxB;b++){
    Hit h;float t;int kind=sceneHit(P,o,d,tmin,T,h,t);float tf=fog?fogSample(P,o,d,t,R):1e30f;tmin=0;
    if(P.signOn>0){f3 e=signGlow(P,o,d,fminf(t,tf),T);if(maxc(e)>0){L+=thr*e;if(b==0)sg=1;}}
    if(P.cnA>0){f3 e=countGlow(P,o,d,fminf(t,tf),sh);if(maxc(e)>0){L+=thr*e;if(b==0)sg=1;}}
    if(tf<t){f3 p=o+d*tf;thr*=P.fogAlb;
      if(sun){f3 a,bb;basis(P.sunDir,a,bb);float an=2*PI_*rnd(R),rr=P.sunR*sqrtf(rnd(R));f3 l=norm(P.sunDir+a*(rr*cosf(an))+bb*(rr*sinf(an)));if((P.floorOn<=0||l.z>0)&&!blocked(P,p,l,1e30f,T))L+=thr*P.sunCol*(hg(P.fogG,dot(d,l))*fogTrans(P,p,l,1e5f));}
      {f3 l,Le;float ds,pdf;if(sampleLight(P,p,T,R,l,ds,Le,pdf)&&!blocked(P,p,l,ds*(1-1e-3f)-1e-3f,T)){float ph=hg(P.fogG,dot(d,l));f3 e=thr*Le*(ph*fogTrans(P,p,l,ds)/pdf*(pdf/(pdf+ph)));float m=maxc(e);if(m>6)e*=6/m;L+=e;}}
      if(b==0){out.depth=tf;out.alb=F3(1);}
      f3 nd=hgSample(P.fogG,d,R);pdfB=hg(P.fogG,dot(d,nd));d=nd;o=p;if(b>2){float q=fminf(.95f,maxc(thr));if(rnd(R)>q)break;thr*=1/q;}continue;}
    if(b==0&&P.nEmb>0){f3 e=sparks(P,o,d,fminf(t,tf),sh);if(maxc(e)>0){L+=e;sg=1;}}
    if(!kind){f3 s=skyCol(P,d,b==0);if(b==0)out.alb=F3(sat(s.x),sat(s.y),sat(s.z));L+=thr*s;break;}
    f3 p=o+d*t;Surf s;
    if(kind==1)s=shade(P,h,p,T,b==0);else if(kind==2)s=shadeFloor(P,p,t,T);
    else{s.p=p;f3 n=(h.axis==0?P.auxU:h.axis==1?P.auxV:P.auxN)*(float)h.sgn;s.ng=s.n=n;s.alb=F3(.02f);s.rough=.4f;s.metal=0;s.f0=.04f;s.emit=P.auxCol;aux0=true;}
    if(b==0){out.alb=s.alb;out.nor=s.n;out.depth=t;float m=maxc(s.emit);if(m>0)out.alb=mix3(out.alb,s.emit/fmaxf(1.f,m),fminf(1.f,m));}
    if(maxc(s.emit)>0){float w=1;if(pdfB>0&&kind==1){float pl=lightPdf(P,h,T,t,d,s.ng);w=pdfB/(pdfB+pl);}if(P.cnS>0&&kind==1&&b<2)w*=countShade(P,o,d,t,sh);f3 e=thr*s.emit*w;if(b){float m=maxc(e);if(m>10.f)e*=10.f/m;}L+=e;}
    f3 v=-d,eo=p+s.ng*2e-3f;
    if(sun){f3 a,bb;basis(P.sunDir,a,bb);float an=2*PI_*rnd(R),rr=P.sunR*sqrtf(rnd(R)),pd;f3 l=norm(P.sunDir+a*(rr*cosf(an))+bb*(rr*sinf(an)));if(dot(l,s.ng)>0&&(P.floorOn<=0||l.z>0)){f3 br=evalBrdf(s,v,l,pd);if(maxc(br)>0&&!blocked(P,eo,l,1e30f,T)){f3 e=thr*br*P.sunCol*(fog?fogTrans(P,eo,l,1e5f):1.f);float m=maxc(e),cap=b?6.f:60.f;if(m>cap)e*=cap/m;L+=e;}}}
    {f3 l,Le;float ds,pdf;if(sampleLight(P,eo,T,R,l,ds,Le,pdf)){float pd;if(P.cnS>0&&b==0)Le*=countShade(P,eo,l,ds,sh);f3 br=evalBrdf(s,v,l,pd);if(maxc(br)>0&&!blocked(P,eo,l,ds*(1-1e-3f)-1e-3f,T)){f3 e=thr*br*Le*((fog?fogTrans(P,eo,l,ds):1.f)/(pdf+pd));float m=maxc(e),cap=b?6.f:60.f;if(m>cap)e*=cap/m;L+=e;}}}
    f3 l,w;float pd;if(!sampleBrdf(s,v,R,l,w,pd))break;thr*=w;pdfB=pd;d=l;o=eo;
    if(b>1){float q=fminf(.95f,maxc(thr));if(rnd(R)>q)break;thr*=1/q;}}
  if(!(L.x>=0&&L.y>=0&&L.z>=0&&L.x<1e6f&&L.y<1e6f&&L.z<1e6f))L=F3(0);
  (void)aux0;if(sg>0)out.alb=F3(1);out.c=L;return out;}
