// Small vector math shared by the CPU and CUDA builds.
#pragma once
#include <cstdint>
#include <cmath>
#ifdef __CUDACC__
#define HD __host__ __device__ inline
#else
#define HD inline
#endif
struct f3{float x,y,z;};
HD f3 F3(float x,float y,float z){f3 r;r.x=x;r.y=y;r.z=z;return r;}
HD f3 F3(float a){return F3(a,a,a);}
HD f3 operator+(f3 a,f3 b){return F3(a.x+b.x,a.y+b.y,a.z+b.z);}
HD f3 operator-(f3 a,f3 b){return F3(a.x-b.x,a.y-b.y,a.z-b.z);}
HD f3 operator-(f3 a){return F3(-a.x,-a.y,-a.z);}
HD f3 operator*(f3 a,f3 b){return F3(a.x*b.x,a.y*b.y,a.z*b.z);}
HD f3 operator*(f3 a,float s){return F3(a.x*s,a.y*s,a.z*s);}
HD f3 operator*(float s,f3 a){return a*s;}
HD f3 operator/(f3 a,float s){return a*(1.f/s);}
HD f3& operator+=(f3&a,f3 b){a=a+b;return a;}
HD f3& operator*=(f3&a,f3 b){a=a*b;return a;}
HD f3& operator*=(f3&a,float b){a=a*b;return a;}
HD float dot(f3 a,f3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
HD f3 cross(f3 a,f3 b){return F3(a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x);}
HD float len(f3 a){return sqrtf(dot(a,a));}
HD f3 norm(f3 a){return a*(1.f/sqrtf(dot(a,a)));}
HD float clampf(float x,float a,float b){return x<a?a:(x>b?b:x);}
HD float sat(float x){return clampf(x,0.f,1.f);}
HD float mixf(float a,float b,float k){return a+(b-a)*k;}
HD f3 mix3(f3 a,f3 b,float k){return a+(b-a)*k;}
HD float smooth(float a,float b,float x){x=sat((x-a)/(b-a));return x*x*(3.f-2.f*x);}
HD float maxc(f3 a){return fmaxf(a.x,fmaxf(a.y,a.z));}
HD float lum(f3 a){return .2126f*a.x+.7152f*a.y+.0722f*a.z;}
HD f3 reflect3(f3 d,f3 n){return d-n*(2.f*dot(d,n));}
HD void basis(f3 n,f3&t,f3&b){float s=n.z>=0?1.f:-1.f,a=-1.f/(s+n.z),c=n.x*n.y*a;t=F3(1.f+s*n.x*n.x*a,s*c,-s*n.x);b=F3(c,s+n.y*n.y*a,-n.y);}
// hashing and random numbers
HD uint32_t hash1(uint32_t x){x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;x^=x>>16;return x;}
HD uint32_t hash2(uint32_t a,uint32_t b){return hash1(a^(hash1(b)+0x9e3779b9u+(a<<6)+(a>>2)));}
HD uint32_t hash3(int a,int b,int c){return hash2(hash2((uint32_t)a,(uint32_t)b),(uint32_t)c);}
struct Rng{uint64_t s,i;};
HD Rng seedRng(uint32_t a,uint32_t b,uint32_t c){Rng r;r.s=((uint64_t)hash2(a,b)<<32)|hash2(b,c);r.i=((uint64_t)hash2(c,a)<<1)|1;r.s=r.s*6364136223846793005ull+r.i;return r;}
HD uint32_t next32(Rng&r){uint64_t o=r.s;r.s=o*6364136223846793005ull+r.i;uint32_t x=(uint32_t)(((o>>18)^o)>>27),k=(uint32_t)(o>>59);return (x>>k)|(x<<((-(int)k)&31));}
HD float rnd(Rng&r){return (next32(r)>>8)*(1.f/16777216.f);}
HD float hashf(uint32_t h){return (h>>8)*(1.f/16777216.f);}
