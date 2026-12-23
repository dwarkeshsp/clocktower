// Usage: film scene.txt frames.txt out.(png|mkv) [first last step]
// scene.txt builds universes and plays them out on the GPU; frames.txt is one block of settings per frame, each inheriting the last.
#include <cuda_runtime.h>
#include <OpenImageDenoise/oidn.h>
#include <map>
#include <chrono>
#include <sstream>
#include <fstream>
#include <cstring>
#include "pt.h"
#include "life.cuh"
static double now(){return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();}

// ---- rendering kernels
__global__ void kTrace(Params P,int s0,int s1,f3*acc,f3*alb,f3*nor,float*dep){
  int x=blockIdx.x*blockDim.x+threadIdx.x,y=blockIdx.y*blockDim.y+threadIdx.y;if(x>=P.W||y>=P.H)return;f3 c=F3(0),a=F3(0),n=F3(0);float z=0;
  for(int s=s0;s<s1;s++){Pix q=path(P,x,y,s);c+=q.c;a+=q.alb;n+=q.nor;z+=fminf(q.depth,1e5f);}size_t i=(size_t)y*P.W+x;acc[i]+=c;alb[i]+=a;nor[i]+=n;dep[i]+=z;}
__global__ void kScale(f3*a,f3*b,f3*c,size_t n,float k){size_t i=(size_t)blockIdx.x*blockDim.x+threadIdx.x;if(i<n){a[i]*=k;b[i]*=k;c[i]*=k;}}
__global__ void kLights(Params P,int zb,int zlo,int zhi,float T,Light*out,unsigned*cnt,unsigned cap){   // list the glowing cells of the last few turns
  int bx=blockIdx.x*blockDim.x+threadIdx.x,by=blockIdx.y*blockDim.y+threadIdx.y;const Grid&g=P.g;if(bx>=g.bx||by>=g.by)return;u64 q=g.m0[((size_t)((zb*4&g.zm)>>2)*g.by+by)*g.bx+bx];
  while(q){int k=__ffsll(q)-1;q&=q-1;int x=bx*4+(k&3),y=by*4+((k>>2)&3),z=zb*4+(k>>4);if(z<zlo||z>zhi)continue;float w=lightWeight(P,x,y,z,T);if(w<=0)continue;unsigned i=atomicAdd(cnt,1u);if(i<cap){out[i].x=x;out[i].y=y;out[i].z=z;out[i].cdf=w;}}}
__global__ void kDown(const f3*a,int w,int h,f3*b,int W,int H){int x=blockIdx.x*blockDim.x+threadIdx.x,y=blockIdx.y*blockDim.y+threadIdx.y;if(x>=W||y>=H)return;f3 c=F3(0);const float k[4]={1/8.f,3/8.f,3/8.f,1/8.f};for(int j=0;j<4;j++)for(int i=0;i<4;i++){int X=x*2-1+i,Y=y*2-1+j;X=X<0?0:(X>=w?w-1:X);Y=Y<0?0:(Y>=h?h-1:Y);c+=a[(size_t)Y*w+X]*(k[i]*k[j]);}b[(size_t)y*W+x]=c;}
HD f3 bil(const f3*a,int w,int h,float x,float y){x-=.5f;y-=.5f;int X=(int)floorf(x),Y=(int)floorf(y);float fx=x-X,fy=y-Y;auto g=[&](int i,int j){i=i<0?0:(i>=w?w-1:i);j=j<0?0:(j>=h?h-1:j);return a[(size_t)j*w+i];};return mix3(mix3(g(X,Y),g(X+1,Y),fx),mix3(g(X,Y+1),g(X+1,Y+1),fx),fy);}
__global__ void kUpAdd(const f3*lo,int w,int h,f3*hi,int W,int H,float k){int x=blockIdx.x*blockDim.x+threadIdx.x,y=blockIdx.y*blockDim.y+threadIdx.y;if(x>=W||y>=H)return;float u=(x+.5f)*w/W,v=(y+.5f)*h/H;f3 c=F3(0);for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++)c+=bil(lo,w,h,u+i,v+j)*((i?1.f:2.f)*(j?1.f:2.f)/16.f);f3&q=hi[(size_t)y*W+x];q=q+c*k;}
HD f3 agx(f3 c,float sat_,float power,f3 slope){
  f3 v=F3(.842479062253094f*c.x+.0784335999999992f*c.y+.0792237451477643f*c.z,.0423282422610123f*c.x+.878468636469772f*c.y+.0791661274605434f*c.z,.0423756549057051f*c.x+.0784336f*c.y+.879142973793104f*c.z);
  auto f=[](float x){x=clampf(log2f(fmaxf(x,1e-10f)),-12.47393f,4.026069f);x=(x+12.47393f)/16.5f;float x2=x*x,x4=x2*x2;return 15.5f*x4*x2-40.14f*x4*x+31.96f*x4-6.868f*x2*x+.4298f*x2+.1191f*x-.00232f;};
  v=F3(f(v.x),f(v.y),f(v.z));v=F3(powf(sat(v.x*slope.x),power),powf(sat(v.y*slope.y),power),powf(sat(v.z*slope.z),power));float l=lum(v);v=F3(l)+(v-F3(l))*sat_;
  f3 r=F3(1.19687900512017f*v.x-.0980208811401368f*v.y-.0990297440797205f*v.z,-.0528968517574562f*v.x+1.15190312990417f*v.y-.0989611768448433f*v.z,-.0529716355144438f*v.x-.0980434501171241f*v.y+1.15107367264116f*v.z);return F3(sat(r.x),sat(r.y),sat(r.z));}
HD f3 aces(f3 c,float sat_,float power,f3 slope){
  f3 v=F3(.59719f*c.x+.35458f*c.y+.04823f*c.z,.07600f*c.x+.90834f*c.y+.01566f*c.z,.02840f*c.x+.13383f*c.y+.83777f*c.z);auto f=[](float x){return (x*(x+.0245786f)-.000090537f)/(x*(.983729f*x+.4329510f)+.238081f);};v=F3(f(v.x),f(v.y),f(v.z));
  f3 r=F3(1.60475f*v.x-.53108f*v.y-.07367f*v.z,-.10208f*v.x+1.10813f*v.y-.00605f*v.z,-.00327f*v.x-.07276f*v.y+1.07602f*v.z);auto g=[](float x){x=sat(x);return x<=.0031308f?12.92f*x:1.055f*powf(x,1/2.4f)-.055f;};r=F3(g(r.x*slope.x),g(r.y*slope.y),g(r.z*slope.z));r=F3(powf(r.x,power),powf(r.y,power),powf(r.z,power));float l=lum(r);r=F3(l)+(r-F3(l))*sat_;return F3(sat(r.x),sat(r.y),sat(r.z));}
__global__ void kGrade(Params P,const f3*img,const f3*bl,float blNorm,unsigned short*out){int x=blockIdx.x*blockDim.x+threadIdx.x,y=blockIdx.y*blockDim.y+threadIdx.y;if(x>=P.W||y>=P.H)return;size_t i=(size_t)y*P.W+x;f3 c=mix3(img[i],bl[i]*blNorm,P.bloom);
  float u=(x+.5f-P.W*.5f)/(P.H*.5f),v=(y+.5f-P.H*.5f)/(P.H*.5f);c*=P.expo*mixf(1.f,1.f/powf(1.f+.16f*(u*u+v*v),2.f),P.vig);
  if(P.tm>50){float q=.6f*lum(c)+.4f*fmaxf(c.x,fmaxf(c.y,c.z)),e=sat(log2f(fmaxf(q,1e-6f)*4)/8);for(int k=0;k<3;k++)out[i*3+k]=(unsigned short)(65535*e+.5f);return;}   // GAIN=1: how bright it really was, 1/4 to 64 on a log scale, for the HDR version
  c=P.tm<=0?agx(c,P.sat,P.power,P.slope):P.tm>=1?aces(c,P.sat,P.power,P.slope):mix3(agx(c,P.sat,P.power,P.slope),aces(c,P.sat,P.power,P.slope),P.tm);
  if(P.grain>0){float sc=P.H/1080.f;int gx=(int)(x/sc),gy=(int)(y/sc);Rng R=seedRng(gx+gy*8192,P.frame,77);float a=rnd(R)+rnd(R)+rnd(R)-1.5f,l=lum(c);c+=F3(a+(rnd(R)-.5f)*.25f,a+(rnd(R)-.5f)*.25f,a+(rnd(R)-.5f)*.25f)*(P.grain*(.35f+1.1f*sqrtf(sat(l))*(1-.55f*l)));}
  out[i*3]=(unsigned short)(65535*sat(c.x)+.5f);out[i*3+1]=(unsigned short)(65535*sat(c.y)+.5f);out[i*3+2]=(unsigned short)(65535*sat(c.z)+.5f);}

int main(int c,char**v){
  if(c<4)return 1;double t0=now();int fA=c>4?atoi(v[4]):0,fB=c>5?atoi(v[5]):1<<30,fS=c>6?atoi(v[6]):1;
  std::map<string,Board> B;std::map<string,Uni> U;string line;
  {std::ifstream f(v[1]);while(std::getline(f,line)){std::istringstream s(line);string op,n;if(!(s>>op)||op[0]=='#')continue;s>>n;
    if(op=="board"){int W,H;s>>W>>H;B[n]=Board(W,H);}
    else if(op=="cell"){int x,y;while(s>>x>>y)B[n].set(x,y);}
    else if(op=="seed"){int x,y,k,sym,odd;uint32_t sd;float p;s>>x>>y>>sd>>k>>sym>>odd>>p;for(auto&q:seedCells(sd,k,sym,odd,p))B[n].set(x+q.first,y+q.second);}
    else if(op=="rle"){string path;int x,y,o=0;s>>path>>x>>y>>o;Cells C=parseRLE(slurp(path));for(auto&q:C.c){int X=q.first,Y=q.second;orient(X,Y,C.w,C.h,o);B[n].set(x+X,y+Y);}fprintf(stderr,"rle %s %dx%d %zu cells\n",path.c_str(),C.w,C.h,C.c.size());}
    else if(op=="pts"){string path;int x,y;s>>path>>x>>y;string d=slurp(path);const int*q=(const int*)d.data();for(size_t i=0;i+1<d.size()/4;i+=2)B[n].set(x+q[i],y+q[i+1]);}
    else if(op=="meta"){string pa,pb;int mx,my,x0,y0;s>>pa>>pb>>mx>>my>>x0>>y0;vector<char> on(mx*my);int a,b;while(s>>a>>b)on[b*mx+a]=1;string A=slurp(pa),C=slurp(pb);for(int j=0;j<my;j++)for(int i=0;i<mx;i++){const string&d=on[j*mx+i]?C:A;const int*q=(const int*)d.data();for(size_t k=0;k+1<d.size()/4;k+=2)B[n].set(x0+2048*i+q[k],y0+2048*j+q[k+1]);}}
    else if(op=="bits"){string path;int x,y,w,h;s>>path>>x>>y>>w>>h;string d=slurp(path);for(int j=0;j<h;j++)for(int i=0;i<w;i++)if(((unsigned char)d[(size_t)j*(w/8)+i/8]>>(i&7))&1)B[n].set(x+i,y+j);}
    else if(op=="uni"){string b;int nz,tor=0;long skip=0,run=-1;s>>b>>nz>>run>>skip>>tor;Board&q=B[b];Uni&u=U[n];u.init(q.w,q.h,nz,tor);CK(cudaMemcpy(u.a,q.q.data(),q.q.size()*8,cudaMemcpyHostToDevice));double t=now();if(skip)u.skip(skip);u.upto(run<0?nz-1:run);fprintf(stderr,"universe %s %dx%d, %ld turns, %.0f MB, alive now %llu, %.2fs\n",n.c_str(),u.w,u.h,u.gen,u.bytes/1e6,u.pop(),now()-t);}
    else if(op=="plate"){int nx,ny,nz,x0,x1;string path;s>>nx>>ny>>nz>>x0>>x1>>path;string d=slurp(path);Uni&u=U[n];u.w=(nx+63)/64*64;u.h=(ny+63)/64*64;u.nz=(nz+63)/64*64;int X=u.w,Y=u.h,Z=u.nz;vector<u64> a((size_t)(X/4)*(Y/4)*(Z/4)),b((size_t)(X/16)*(Y/16)*(Z/16)),e((size_t)(X/64)*(Y/64)*(Z/64));
        for(int z=0;z<nz;z++)for(int y=0;y<ny;y++)if(d[(size_t)z*ny+y])for(int x=x0;x<x1;x++){a[((size_t)(z>>2)*(Y/4)+(y>>2))*(X/4)+(x>>2)]|=1ull<<bit3(x,y,z);b[((size_t)(z>>4)*(Y/16)+(y>>4))*(X/16)+(x>>4)]|=1ull<<bit3(x>>2,y>>2,z>>2);e[((size_t)(z>>6)*(Y/64)+(y>>6))*(X/64)+(x>>6)]|=1ull<<bit3(x>>4,y>>4,z>>4);}
        auto up=[](vector<u64>&v){u64*p=dalloc<u64>(v.size());CK(cudaMemcpy(p,v.data(),v.size()*8,cudaMemcpyHostToDevice));return p;};u.m0=up(a);u.m1=up(b);u.m2=up(e);u.g={X,Y,Z,X/4,Y/4,X/16,Y/16,X/64,Y/64,0x7fffffff,u.m0,u.m1,u.m2};}
    else fprintf(stderr,"? %s\n",op.c_str());}}
  // noise for the mist
  float*noise;{const int N=128;vector<float> t((size_t)N*N*N);Rng R=seedRng(4,5,6);vector<float> tmp;for(int o=0;o<4;o++){int M=8<<o;vector<float> g((size_t)M*M*M);for(auto&q:g)q=rnd(R);float a=powf(.55f,o);
      for(int z=0;z<N;z++)for(int y=0;y<N;y++)for(int x=0;x<N;x++){float s=(float)M/N;float X=x*s,Y=y*s,Z=z*s;int ix=X,iy=Y,iz=Z;float fx=X-ix,fy=Y-iy,fz=Z-iz;fx=fx*fx*(3-2*fx);fy=fy*fy*(3-2*fy);fz=fz*fz*(3-2*fz);float r=0;for(int k=0;k<8;k++)r+=((k&1)?fx:1-fx)*((k&2)?fy:1-fy)*((k&4)?fz:1-fz)*g[(size_t)(((iz+(k>>2))%M)*M+((iy+((k>>1)&1))%M))*M+((ix+(k&1))%M)];t[((size_t)z*N+y)*N+x]+=a*r/2.0f;}}
    noise=dalloc<float>(t.size());CK(cudaMemcpy(noise,t.data(),t.size()*4,cudaMemcpyHostToDevice));}
  Params P;memset(&P,0,sizeof P);P.W=1280;P.H=720;P.spp=64;P.maxB=6;P.cf=F3(0,1,0);P.cu=F3(0,0,1);P.fov=40;P.hs=.5f;P.depth=1e9f;P.auxS=1;P.fogAlb=F3(.95f);P.fogH=60;P.fogS=.01f;P.floorAlb=F3(.02f);P.floorRough=.2f;P.hotLen=12;P.actLen=5;P.litK=8;P.stone=F3(.78f,.74f,.68f);P.stone2=F3(.62f,.57f,.52f);P.metalC=F3(1.f,.71f,.32f);P.gold=0;P.stoneRough=.55f;P.metalRough=.28f;P.hotTint=F3(1);P.expo=1;P.sat=1.15f;P.power=1.15f;P.slope=F3(1);P.bloom=.06f;P.noise=noise;P.sunDir=F3(0,0,1);P.fogG=.6f;P.auxU=F3(1,0,0);P.auxV=F3(0,0,1);P.auxN=F3(0,-1,0);P.sunR=.005f;P.digCol=F3(.55f,.62f,.75f);P.auxZ1=1e9f;P.signCold=F3(.30f,.42f,.66f);P.embI=1;P.embR=1;P.embH=4;P.embS=.02f;const int ECAP=1024;Ember*eDev=dalloc<Ember>(ECAP);vector<Ember> eHost(ECAP);
  {string d=slurp("digits.f32");if(d.size()==DIG*DIG*9*4){float*q=dalloc<float>(DIG*DIG*9);CK(cudaMemcpy(q,d.data(),d.size(),cudaMemcpyHostToDevice));P.digits=q;}else fprintf(stderr,"no digits.f32\n");}
  {string d=slurp("signs.f32");if(d.size()==SGW*SGH*SGN*4){float*q=dalloc<float>(SGW*SGH*SGN);CK(cudaMemcpy(q,d.data(),d.size(),cudaMemcpyHostToDevice));P.signs=q;}else fprintf(stderr,"no signs.f32\n");P.signHi=60;P.signNear=1;P.signCol=F3(1.f,.55f,.2f);}
  std::map<string,std::pair<int,void*>> K;
  #define I_(n) K[#n]={0,&P.n};
  #define F_(n) K[#n]={1,&P.n};
  #define V_(n) K[#n]={3,&P.n};
  I_(W)I_(H)I_(spp)I_(frame)I_(maxB)V_(co)V_(cf)V_(cu)V_(dco)V_(dcf)V_(dcu)F_(fov)F_(aper)F_(focus)F_(shift)F_(clip)V_(auxO)V_(auxU)V_(auxV)V_(auxN)F_(auxS)V_(auxCol)F_(cx)F_(cy)F_(hs)F_(T)F_(dT)F_(depth)V_(sunDir)V_(sunCol)F_(sunR)F_(skyGlow)F_(stars)V_(skyTop)V_(skyMid)V_(skyHor)F_(fogC)F_(fogD)F_(fogH)F_(fogG)F_(fogN)F_(fogS)V_(fogAlb)V_(fogOff)F_(floorOn)F_(floorRough)F_(floorLine)V_(floorAlb)F_(hotPow)F_(hotLen)F_(actLen)F_(actMix)F_(litK)V_(stone)V_(stone2)V_(metalC)F_(gold)F_(stoneRough)F_(metalRough)V_(hotTint)F_(hueMix)F_(expo)F_(bloom)F_(grain)F_(vig)F_(sat)F_(power)F_(tm)F_(edge)F_(sunDisc)F_(xT)F_(xW)F_(digA)F_(digLive)F_(digBorn)F_(digDie)V_(digCol)V_(lineCol)F_(lineR)F_(auxZ0)F_(auxZ1)F_(litR)F_(pu0)F_(pu1)F_(pu2)F_(pu3)F_(pu4)F_(sgN)F_(sgA)F_(tileIn)F_(tileEdge)F_(tileR)F_(digR)F_(boxX)F_(boxY)F_(boxA)F_(boxN)V_(cnO)V_(dcnO)V_(cnU)V_(cnV)V_(cs0)V_(cs1)V_(cs2)V_(cs3)V_(cs4)V_(cs5)V_(cs6)V_(cs7)V_(cs8)V_(cs9)F_(cnH)F_(cnW)F_(cnA)F_(cnK)F_(cnB)F_(cnC)F_(cnS)F_(frA)F_(frZ)F_(frU)F_(frD)F_(frR)F_(frN)I_(cnN)F_(signNear)F_(signOn)F_(signGhost)F_(signX)F_(signV)F_(signP)F_(signY)F_(signZ)F_(signH)F_(signUp)F_(signDir)F_(signOff)F_(signLo)F_(signHi)V_(signCol)V_(slope)V_(signCold)F_(crust)F_(crT)F_(crD)F_(stoneTex)F_(emb)F_(embR)F_(embH)F_(embS)F_(embZ)F_(embI)
  std::ifstream f(v[2]);string out=v[3];bool still=out.size()>4&&out.substr(out.size()-4)==".png";FILE*pipe=0;int W=0,H=0;size_t N=0;f3*acc=0,*alb=0,*nor=0,*den=0;float*dep=0;unsigned short*o16=0;vector<unsigned short> host;vector<f3*> pyr;vector<std::pair<int,int>> ps;const unsigned CAP=2000000;Light*lt=dalloc<Light>(CAP);unsigned*cnt=dzero<unsigned>(1);vector<Light> hl(CAP);
  OIDNDevice dev=oidnNewDevice(OIDN_DEVICE_TYPE_CUDA);oidnCommitDevice(dev);OIDNFilter flt=0;const char*em;if(oidnGetDeviceError(dev,&em)!=OIDN_ERROR_NONE){fprintf(stderr,"oidn: %s\n",em);return 1;}
  string uni,auxn;int fi=-1,done=0;double tR=now();fprintf(stderr,"setup %.1fs\n",tR-t0);bool any=false;
  auto render=[&](){
    fi++;if(fi<fA||fi>fB||(fi-fA)%fS)return;if(!U.count(uni)){fprintf(stderr,"no universe '%s'\n",uni.c_str());exit(1);}
    if(P.W!=W||P.H!=H){W=P.W;H=P.H;N=(size_t)W*H;acc=dalloc<f3>(N);alb=dalloc<f3>(N);nor=dalloc<f3>(N);den=dalloc<f3>(N);dep=dalloc<float>(N);o16=dalloc<unsigned short>(N*3);host.resize(N*3);pyr.clear();ps.clear();int w=W,h=H;pyr.push_back(dalloc<f3>(N));ps.push_back({w,h});for(int k=0;k<9&&w>4&&h>4;k++){w=(w+1)/2;h=(h+1)/2;pyr.push_back(dalloc<f3>((size_t)w*h));ps.push_back({w,h});}
      flt=oidnNewFilter(dev,"RT");oidnSetSharedFilterImage(flt,"color",acc,OIDN_FORMAT_FLOAT3,W,H,0,0,0);oidnSetSharedFilterImage(flt,"albedo",alb,OIDN_FORMAT_FLOAT3,W,H,0,0,0);oidnSetSharedFilterImage(flt,"normal",nor,OIDN_FORMAT_FLOAT3,W,H,0,0,0);oidnSetSharedFilterImage(flt,"output",den,OIDN_FORMAT_FLOAT3,W,H,0,0,0);oidnSetFilterBool(flt,"hdr",true);oidnCommitFilter(flt);
      if(!still){char cmd[600];const char*enc=getenv("ENC");snprintf(cmd,sizeof cmd,"ffmpeg -v error -y -f rawvideo -pix_fmt rgb48le -s %dx%d -r %s -i - %s '%s'",W,H,getenv("FPS")?getenv("FPS"):"24",enc?enc:"-c:v libx264 -preset veryfast -crf 14 -pix_fmt yuv420p",out.c_str());pipe=popen(cmd,"w");}}
    double t1=now();Uni&u=U[uni];double Tabs=P.T;long need=(long)ceil(Tabs+fabs(P.dT)*.5+1);if(need>u.gen&&u.g.zm!=0x7fffffff&&getenv("LIVE"))u.upto(need);
    P.g=u.g;P.hasAux=auxn.size()&&U.count(auxn);if(P.hasAux)P.aux=U[auxn].g;P.nLights=0;P.lights=lt;P.nEmb=0;P.embL=eDev;if(P.emb>=1){P.nEmb=makeSparks(P,eHost.data(),ECAP);CK(cudaMemcpy(eDev,eHost.data(),P.nEmb*sizeof(Ember),cudaMemcpyHostToDevice));}
    CK(cudaMemset(acc,0,N*12));CK(cudaMemset(alb,0,N*12));CK(cudaMemset(nor,0,N*12));CK(cudaMemset(dep,0,N*4));dim3 gr((W+7)/8,(H+7)/8),bl(8,8);
    auto pass=[&](float T,int s0,int s1){if(s1<=s0)return;Params Q=P;Q.T=T;Q.nLights=0;
      if(P.hotPow>0&&P.litK>0){unsigned z0=0;CK(cudaMemcpy(cnt,&z0,4,cudaMemcpyHostToDevice));int zhi=(int)ceilf(T)-1,zlo=std::max(0,(int)ceilf(T-litDeep(P)));for(int zb=zlo>>2;zb<=zhi>>2;zb++)kLights<<<dim3((P.g.bx+15)/16,(P.g.by+15)/16),dim3(16,16)>>>(Q,zb,zlo,zhi,T,lt,cnt,CAP);unsigned n;CK(cudaMemcpy(&n,cnt,4,cudaMemcpyDeviceToHost));
        if(n&&n<=CAP){CK(cudaMemcpy(hl.data(),lt,n*sizeof(Light),cudaMemcpyDeviceToHost));double s=0;for(unsigned i=0;i<n;i++){s+=hl[i].cdf;hl[i].cdf=(float)s;}CK(cudaMemcpy(lt,hl.data(),n*sizeof(Light),cudaMemcpyHostToDevice));Q.nLights=n;Q.wTotal=(float)s;}P.nLights=n;}
      for(int s=s0;s<s1;s+=16){kTrace<<<gr,bl>>>(Q,s,std::min(s1,s+16),acc,alb,nor,dep);}CK(cudaDeviceSynchronize());};
    int sp=P.xW>0?(int)(P.spp*(1-P.xW)+.5f):P.spp;pass(P.T,0,sp);pass(P.xT,sp,P.spp);
    CK(cudaDeviceSynchronize());double t2=now();
    kScale<<<(unsigned)((N+255)/256),256>>>(acc,alb,nor,N,1.f/P.spp);CK(cudaDeviceSynchronize());if(getenv("NODENOISE"))CK(cudaMemcpy(den,acc,N*12,cudaMemcpyDeviceToDevice));else{oidnExecuteFilter(flt);if(oidnGetDeviceError(dev,&em)!=OIDN_ERROR_NONE)fprintf(stderr,"oidn: %s\n",em);}
    CK(cudaMemcpy(pyr[0],den,N*12,cudaMemcpyDeviceToDevice));auto G=[&](int k){return dim3((ps[k].first+15)/16,(ps[k].second+15)/16);};dim3 b16(16,16);int nl=(int)pyr.size();for(int k=1;k<nl;k++)kDown<<<G(k),b16>>>(pyr[k-1],ps[k-1].first,ps[k-1].second,pyr[k],ps[k].first,ps[k].second);float norm=1;for(int k=nl-1;k>0;k--){float w=.82f;kUpAdd<<<G(k-1),b16>>>(pyr[k],ps[k].first,ps[k].second,pyr[k-1],ps[k-1].first,ps[k-1].second,w);norm=1+norm*w;}
    static const bool gain=getenv("GAIN");Params GP=P;if(gain)GP.tm=99;kGrade<<<G(0),b16>>>(GP,den,pyr[0],1.f/norm,o16);CK(cudaMemcpy(host.data(),o16,N*6,cudaMemcpyDeviceToHost));double t3=now();
    if(still){char cmd[700];string o=out;size_t q=o.find('%');if(q!=string::npos){char b[600];snprintf(b,sizeof b,out.c_str(),fi);o=b;}snprintf(cmd,sizeof cmd,"ffmpeg -v error -y -f rawvideo -pix_fmt rgb48le -s %dx%d -i - -frames:v 1 -pix_fmt rgb24 '%s'",W,H,o.c_str());FILE*p=popen(cmd,"w");fwrite(host.data(),1,N*6,p);pclose(p);}else fwrite(host.data(),1,N*6,pipe);
    done++;if(getenv("VERBOSE")||done<=2||done%48==0)fprintf(stderr,"frame %d T %.2f lights %d trace %.2fs post %.2fs | %.1f s/frame avg\n",fi,P.T,P.nLights,t2-t1,t3-t2,(now()-tR)/done);};
  while(std::getline(f,line)){std::istringstream s(line);string k;if(!(s>>k)||k[0]=='#')continue;if(k=="frame"){if(any)render();any=true;int n=-1;if(s>>n)P.frame=n;else P.frame++;continue;}if(k=="use"){s>>uni;continue;}if(k=="aux"){auxn="";s>>auxn;continue;}
    auto it=K.find(k);if(it==K.end()){fprintf(stderr,"unknown setting %s\n",k.c_str());return 1;}if(it->second.first==0)s>>*(int*)it->second.second;else for(int i=0;i<it->second.first;i++)s>>((float*)it->second.second)[i];if(!s){fprintf(stderr,"bad value: %s\n",line.c_str());return 1;}}
  if(any)render();if(pipe)pclose(pipe);fprintf(stderr,"%d frames in %.1fs\n",done,now()-tR);return 0;}
