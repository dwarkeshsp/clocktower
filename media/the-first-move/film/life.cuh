// The game itself on the GPU: 64 cells per word, plus the stacker that files every generation into the space-time bricks.
#pragma once
#include <cuda_runtime.h>
#include "grid.h"
#include "rle.h"
#define CK(x) do{cudaError_t e_=(x);if(e_!=cudaSuccess){fprintf(stderr,"CUDA %s:%d %s\n",__FILE__,__LINE__,cudaGetErrorString(e_));exit(1);}}while(0)
typedef uint64_t u64;
template<class T>T*dalloc(size_t n){T*p;CK(cudaMalloc(&p,n*sizeof(T)));return p;}
template<class T>T*dzero(size_t n){T*p=dalloc<T>(n);CK(cudaMemset(p,0,n*sizeof(T)));return p;}
// ---- the game, 64 cells per word; torus=0 means everything beyond the edge is dead
__global__ void kStep(const u64*a,u64*b,int ww,int h,int torus){
  int i=blockIdx.x*blockDim.x+threadIdx.x,y=blockIdx.y*blockDim.y+threadIdx.y;if(i>=ww||y>=h)return;
  auto R=[&](int yy,int ii)->u64{if(torus){yy=(yy+h)%h;ii=(ii+ww)%ww;}else if(yy<0||yy>=h||ii<0||ii>=ww)return 0;return a[(size_t)yy*ww+ii];};
  u64 u=R(y-1,i),m=R(y,i),d=R(y+1,i);
  #define L_(w,yy) ((w<<1)|(R(yy,i-1)>>63))
  #define R_(w,yy) ((w>>1)|(R(yy,i+1)<<63))
  u64 ul=L_(u,y-1),ur=R_(u,y-1),ml=L_(m,y),mr=R_(m,y),dl=L_(d,y+1),dr=R_(d,y+1);
  u64 s0=ul^u^ur,c0=(ul&u)|(ur&(ul^u)),s1=ml^mr,c1=ml&mr,s2=dl^d^dr,c2=(dl&d)|(dr&(dl^d));
  u64 t0=s0^s1^s2,k0=(s0&s1)|(s2&(s0^s1)),x=c0^c1^c2,y2=(c0&c1)|(c2&(c0^c1)),t1=x^k0,k1=x&k0;
  b[(size_t)y*ww+i]=~(y2|k1)&t1&(t0|m);}
__global__ void kInsert(const u64*a,int ww,Grid g,u64*m0,int z){   // write generation z (already wrapped) into the bricks
  int bx=blockIdx.x*blockDim.x+threadIdx.x,by=blockIdx.y*blockDim.y+threadIdx.y;if(bx>=g.bx||by>=g.by)return;u64 v=0;for(int k=0;k<4;k++)v|=((a[(size_t)(by*4+k)*ww+(bx>>4)]>>((bx&15)*4))&15)<<(k*4);
  u64&q=m0[((size_t)(z>>2)*g.by+by)*g.bx+bx];int s=(z&3)*16;q=s?(q|(v<<s)):v;}
__global__ void kUp(const u64*lo,int lx,int ly,u64*hi,int hx,int hy,int zl){   // rebuild one sub-layer of the level above
  int x=blockIdx.x*blockDim.x+threadIdx.x,y=blockIdx.y*blockDim.y+threadIdx.y;if(x>=hx||y>=hy)return;u64 v=0;for(int j=0;j<4;j++)for(int i=0;i<4;i++)if(lo[((size_t)zl*ly+(y*4+j))*lx+(x*4+i)])v|=1ull<<(i+j*4);
  u64&q=hi[((size_t)(zl>>2)*hy+y)*hx+x];int s=(zl&3)*16;q=(q&~(0xffffull<<s))|(v<<s);}
__global__ void kPop(const u64*a,size_t n,unsigned long long*out){size_t i=(size_t)blockIdx.x*blockDim.x+threadIdx.x;unsigned long long c=0;for(;i<n;i+=(size_t)gridDim.x*blockDim.x)c+=__popcll(a[i]);if(c)atomicAdd(out,c);}
struct Uni{int w,h,ww,nz,torus;u64*a,*b,*m0,*m1,*m2;Grid g;long gen,base;   // gen: generations played so far. Layer k holds the board after k turns.
  size_t bytes;
  void init(int W,int H,int NZ,int tor){w=(W+63)/64*64;h=(H+63)/64*64;nz=(NZ+63)/64*64;ww=w/64;torus=tor;size_t n0=(size_t)(w/4)*(h/4)*(nz/4),n1=(size_t)(w/16)*(h/16)*(nz/16),n2=(size_t)(w/64)*(h/64)*(nz/64);a=dzero<u64>((size_t)ww*h);b=dzero<u64>((size_t)ww*h);m0=dzero<u64>(n0);m1=dzero<u64>(n1);m2=dzero<u64>(n2);bytes=(n0+n1+n2)*8;gen=0;base=0;
    bool p2=(nz&(nz-1))==0;g={w,h,nz,w/4,h/4,w/16,h/16,w/64,h/64,p2?nz-1:0x7fffffff,m0,m1,m2};}
  void insert(){int z=(int)(gen&(long)g.zm);if(z>=nz)return;auto gr=[](int x,int y){return dim3((x+15)/16,(y+15)/16);};dim3 bl(16,16);kInsert<<<gr(g.bx,g.by),bl>>>(a,ww,g,m0,z);kUp<<<gr(g.cx,g.cy),bl>>>(m0,g.bx,g.by,m1,g.cx,g.cy,z>>2);kUp<<<gr(g.dx,g.dy),bl>>>(m1,g.cx,g.cy,m2,g.dx,g.dy,z>>4);}
  void step(){kStep<<<dim3((ww+15)/16,(h+15)/16),dim3(16,16)>>>(a,b,ww,h,torus);std::swap(a,b);gen++;}
  void skip(long n){for(long i=0;i<n;i++){step();if((i&1023)==1023)CK(cudaDeviceSynchronize());}CK(cudaDeviceSynchronize());gen=0;}   // play on without recording, then call this turn zero
  void upto(long G){if(gen==0&&!rec0){insert();rec0=true;}while(gen<G){step();insert();if((gen&255)==0)CK(cudaDeviceSynchronize());}CK(cudaDeviceSynchronize());}
  bool rec0=false;
  unsigned long long pop(){unsigned long long*c=dzero<unsigned long long>(1),r;kPop<<<4096,256>>>(a,(size_t)ww*h,c);CK(cudaMemcpy(&r,c,8,cudaMemcpyDeviceToHost));cudaFree(c);return r;}
};
struct Board{int w,h,ww;vector<u64>q;Board(int W=0,int H=0):w((W+63)/64*64),h((H+63)/64*64),ww(w/64),q((size_t)ww*h){}void set(int x,int y){if(x>=0&&y>=0&&x<w&&y<h)q[(size_t)y*ww+(x>>6)]|=1ull<<(x&63);}void flip(int x,int y){if(x>=0&&y>=0&&x<w&&y<h)q[(size_t)y*ww+(x>>6)]^=1ull<<(x&63);}};
static void orient(int&x,int&y,int w,int h,int o){if(o&4)std::swap(x,y),std::swap(w,h);if(o&1)x=w-1-x;if(o&2)y=h-1-y;}
static vector<std::pair<int,int>> seedCells(uint32_t sd,int n,int sym,int odd,float p){vector<std::pair<int,int>> r;Rng g=seedRng(sd,n,sym*2+odd);for(int y=0;y<n;y++)for(int x=(sym==8?y:0);x<n;x++)if(rnd(g)<p)for(int sx=0;sx<2;sx++)for(int sy=0;sy<2;sy++){int X=sx?-x-(odd?0:1):x,Y=sy?-y-(odd?0:1):y;r.push_back({X,Y});if(sym==8)r.push_back({Y,X});}return r;}

