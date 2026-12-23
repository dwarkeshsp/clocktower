// step a bitmap w x h (w multiple of 64) n generations, dead border
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint64_t u;
void evolve(u*a,int ww,int h,int n){u*A=calloc((size_t)(ww+2)*(h+2),8),*B=calloc((size_t)(ww+2)*(h+2),8);int W=ww+2;for(int y=0;y<h;y++)memcpy(A+(y+1)*W+1,a+(size_t)y*ww,ww*8);
 while(n--){
  #pragma omp parallel for schedule(static)
  for(int y=1;y<=h;y++){const u*p=A+(y-1)*W,*m=A+y*W,*d=A+(y+1)*W;u*q=B+y*W;for(int i=1;i<=ww;i++){
   #define L(r) ((r[i]<<1)|(r[i-1]>>63))
   #define R(r) ((r[i]>>1)|(r[i+1]<<63))
   u ul=L(p),ur=R(p),ml=L(m),mr=R(m),dl=L(d),dr=R(d),s0=ul^p[i]^ur,c0=(ul&p[i])|(ur&(ul^p[i])),s1=ml^mr,c1=ml&mr,s2=dl^d[i]^dr,c2=(dl&d[i])|(dr&(dl^d[i])),t0=s0^s1^s2,k0=(s0&s1)|(s2&(s0^s1)),x=c0^c1^c2,y2=(c0&c1)|(c2&(c0^c1)),t1=x^k0,k1=x&k0;q[i]=~(y2|k1)&t1&(t0|m[i]);}}
  u*t=A;A=B;B=t;}
 for(int y=0;y<h;y++)memcpy(a+(size_t)y*ww,A+(y+1)*W+1,ww*8);free(A);free(B);}
