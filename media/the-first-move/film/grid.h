// One bit per cell of space-time. Two coarser levels say "is anything in here at all", so rays can leap over nothing.
// z is the generation number; it may be a ring (zm = size-1), so a long game only ever needs its recent past in memory.
#pragma once
#include "vec.h"
struct Grid{int nx,ny,nz,bx,by,cx,cy,dx,dy,zm;const uint64_t*m0,*m1,*m2;};
struct Hit{float t;int x,y,z,axis,sgn;};
HD int bit3(int x,int y,int z){return (x&3)|((y&3)<<2)|((z&3)<<4);}
HD bool occ(const Grid&g,int x,int y,int z){
  if((unsigned)x>=(unsigned)g.nx||(unsigned)y>=(unsigned)g.ny||z<0)return false;z&=g.zm;if(z>=g.nz)return false;
  return (g.m0[((size_t)(z>>2)*g.by+(y>>2))*g.bx+(x>>2)]>>bit3(x,y,z))&1;}
// Finds the first live cell with zb <= z < zt along o+t*d (grid space). zt = "now" is a continuous clip plane.
HD bool trace(const Grid&g,f3 o,f3 d,float tmin,float tmax,float zb,float zt,Hit&h,int maxIter=3000){
  const float big=1e30f,tiny=1e-9f;if(zb<0)zb=0;if(zt<=zb)return false;
  bool sx=fabsf(d.x)>tiny,sy=fabsf(d.y)>tiny,sz=fabsf(d.z)>tiny;
  float ix_=sx?1.f/d.x:big,iy_=sy?1.f/d.y:big,iz_=sz?1.f/d.z:big;
  if(!sx&&(o.x<0||o.x>=g.nx))return false;if(!sy&&(o.y<0||o.y>=g.ny))return false;if(!sz&&(o.z<zb||o.z>=zt))return false;
  float t0x=sx?((d.x>0?0.f:(float)g.nx)-o.x)*ix_:-big,t1x=sx?((d.x>0?(float)g.nx:0.f)-o.x)*ix_:big;
  float t0y=sy?((d.y>0?0.f:(float)g.ny)-o.y)*iy_:-big,t1y=sy?((d.y>0?(float)g.ny:0.f)-o.y)*iy_:big;
  float t0z=sz?((d.z>0?zb:zt)-o.z)*iz_:-big,t1z=sz?((d.z>0?zt:zb)-o.z)*iz_:big;
  float t=tmin;int axis=-1;if(t0x>t){t=t0x;axis=0;}if(t0y>t){t=t0y;axis=1;}if(t0z>t){t=t0z;axis=2;}
  float te=fminf(tmax,fminf(t1x,fminf(t1y,t1z)));if(t>=te)return false;
  int zmax=(int)ceilf(zt)-1,zmin=(int)floorf(zb);f3 p=o+d*t;
  int ix=(int)floorf(p.x),iy=(int)floorf(p.y),iz=(int)floorf(p.z);
  ix=ix<0?0:(ix>=g.nx?g.nx-1:ix);iy=iy<0?0:(iy>=g.ny?g.ny-1:iy);iz=iz<zmin?zmin:(iz>zmax?zmax:iz);
  if(axis==0)ix=d.x>0?0:g.nx-1;else if(axis==1)iy=d.y>0?0:g.ny-1;else if(axis==2)iz=d.z>0?zmin:zmax;
  for(int it=0;it<maxIter;it++){
    int zi=iz&g.zm,size;uint64_t M=g.m2[((size_t)(zi>>6)*g.dy+(iy>>6))*g.dx+(ix>>6)];
    if(!M)size=64;
    else if(!((M>>bit3(ix>>4,iy>>4,zi>>4))&1))size=16;
    else{M=g.m1[((size_t)(zi>>4)*g.cy+(iy>>4))*g.cx+(ix>>4)];
      if(!((M>>bit3(ix>>2,iy>>2,zi>>2))&1))size=4;
      else{M=g.m0[((size_t)(zi>>2)*g.by+(iy>>2))*g.bx+(ix>>2)];
        if((M>>bit3(ix,iy,zi))&1){if(axis>=0){h.t=t;h.x=ix;h.y=iy;h.z=iz;h.axis=axis;h.sgn=(axis==0?d.x:axis==1?d.y:d.z)>0?-1:1;return true;}/* began inside: walk out */}
        size=1;}}
    int mx=ix&~(size-1),my=iy&~(size-1),mz=iz&~(size-1);
    float tx=sx?((float)(d.x>0?mx+size:mx)-o.x)*ix_:big,ty=sy?((float)(d.y>0?my+size:my)-o.y)*iy_:big,tz=sz?((float)(d.z>0?mz+size:mz)-o.z)*iz_:big;
    if(tx<=ty&&tx<=tz){t=tx;axis=0;}else if(ty<=tz){t=ty;axis=1;}else{t=tz;axis=2;}
    if(t>=te)return false;
    p=o+d*t;
    if(axis==0){ix=d.x>0?mx+size:mx-1;if((unsigned)ix>=(unsigned)g.nx)return false;}else{int q=(int)floorf(p.x);ix=q<mx?mx:(q>mx+size-1?mx+size-1:q);if(ix>=g.nx)ix=g.nx-1;}
    if(axis==1){iy=d.y>0?my+size:my-1;if((unsigned)iy>=(unsigned)g.ny)return false;}else{int q=(int)floorf(p.y);iy=q<my?my:(q>my+size-1?my+size-1:q);if(iy>=g.ny)iy=g.ny-1;}
    if(axis==2){iz=d.z>0?mz+size:mz-1;if(iz<zmin||iz>zmax)return false;}else{int q=(int)floorf(p.z);iz=q<mz?mz:(q>mz+size-1?mz+size-1:q);iz=iz<zmin?zmin:(iz>zmax?zmax:iz);}
  }
  return false;}
