// hdr W H w h FRAMES BRIGHTNESS > out : give the finished picture back the brightness that normal video cannot carry.
// FRAMES is the graded film, W by H (raw yuv420p10le, BT.709). BRIGHTNESS is the same film rendered small with GAIN=1: how bright each spot really was,
// w by h, on a log scale. Everything up to paper white (203 nits) stays as graded; hotter things are lifted, to about 1,000 nits,
// fire more than pale haze, so a misty sunrise stays soft.
// Fine detail in the lift comes from the big picture itself, so edges stay as sharp as they are. Output: raw yuv420p10le, BT.2020, PQ.
// gcc -O3 -march=native -ffast-math -fopenmp -o hdr hdr.c -lm
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
typedef unsigned short u16;
#define NL 4096
static float LIN[NL+2],QE[NL+2],GC[NL+2],GP[NL+2],PQ[NL+2];                  // sRGB decode; luminance -> brightness it usually came from; brightness -> lift, for fire and for pale haze; 4th root of light -> PQ
static float lerp1(const float*t,float x){x=x<0?0:x>1?1:x;x*=NL;int i=(int)x;return t[i]+(t[i+1]-t[i])*(x-i);}
static float ss(float a,float b,float x){x=(x-a)/(b-a);x=x<0?0:x>1?1:x;return x*x*(3-2*x);}
static float curve(float q){float g=.44f*.45f*logf(1+expf((q+.55f)/.45f));return g/powf(1+powf(g/2.3f,6),1/6.f);}   // stops of lift for a brightness of q stops: none up to about -1, then .44 a stop, never more than 2.3
int main(int c,char**v){
  if(c<7)return 1;
  int W=atoi(v[1]),H=atoi(v[2]),w=atoi(v[3]),h=atoi(v[4]);FILE*a=fopen(v[5],"rb"),*b=fopen(v[6],"rb");if(!a||!b)return 2;
  static const float yp[]={0,.08f,.22f,.29f,.36f,.43f,.50f,.60f,.70f,.80f,.88f,.92f,1.01f},qp[]={-2,-2,-1.25f,-.75f,-.25f,.25f,.75f,1.25f,1.75f,2.25f,2.75f,3.f,3.f};
  for(int i=0;i<=NL+1;i++){float x=(float)i/NL;LIN[i]=x<=.04045f?x/12.92f:powf((x+.055f)/1.055f,2.4f);int k=0;while(x>yp[k+1]&&k<11)k++;QE[i]=qp[k]+(qp[k+1]-qp[k])*(x-yp[k])/(yp[k+1]-yp[k]);if(QE[i]>3)QE[i]=3;
    GC[i]=curve(x*8-2);GP[i]=GC[i]*(.45f+.55f*ss(1,3.2f,x*8-2));double L=pow(x,4)*1200/10000,m=pow(L,.1593017578125);PQ[i]=pow((.8359375+18.8515625*m)/(1+18.6875*m),78.84375);}
  size_t N=(size_t)W*H,C=N/4,n=(size_t)w*h;u16*A=malloc(N*3),*B=malloc(n*3),*O=malloc(N*3);float*L=malloc(N*4),*E=malloc(N*4),*D=malloc(n*4),*cb=malloc(N*4),*cr=malloc(N*4),*R=malloc(N*12);int S=W/w;double top=0,avgtop=0;long f=0;
  while(fread(A,2,N*3/2,a)==N*3/2){
    if(fread(B,2,n*3/2,b)!=n*3/2){fprintf(stderr,"the brightness ends at frame %ld\n",f);return 3;}
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H;y++){const u16*U=A+N,*V=U+C;int cw=W/2,ch=H/2;float yc=y*.5f-.25f;int j=(int)floorf(yc);float fy=yc-j;int j0=j<0?0:j,j1=j+1>=ch?ch-1:j+1;
      for(int x=0;x<W;x++){int i0=x>>1,i1=(x&1)&&i0+1<cw?i0+1:i0;float u=((U[j0*cw+i0]+U[j0*cw+i1])*(1-fy)+(U[j1*cw+i0]+U[j1*cw+i1])*fy)*.5f-512,z=((V[j0*cw+i0]+V[j0*cw+i1])*(1-fy)+(V[j1*cw+i0]+V[j1*cw+i1])*fy)*.5f-512,Y=(A[(size_t)y*W+x]-64)/876.f;u/=896;z/=896;
        size_t i=(size_t)y*W+x;float r=lerp1(LIN,Y+1.5748f*z),g=lerp1(LIN,Y-.187324f*u-.468124f*z),q=lerp1(LIN,Y+1.8556f*u);R[i*3]=r;R[i*3+1]=g;R[i*3+2]=q;L[i]=lerp1(QE,.2126f*r+.7152f*g+.0722f*q);E[i]=exp2f(L[i]);}}
    #pragma omp parallel for schedule(static)
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){float s=0;for(int j=0;j<S;j++)for(int i=0;i<S;i++)s+=E[(size_t)(y*S+j)*W+x*S+i];size_t i=(size_t)y*w+x;D[i]=(B[i]-64)/876.f*8-2-log2f(s/(S*S));}   // small picture: how far the usual guess is from the truth
    double sum=0,mx=0;
    #pragma omp parallel for schedule(static) reduction(+:sum) reduction(max:mx)
    for(int y=0;y<H;y++){float v0=(y+.5f)/S-.5f;int j=(int)floorf(v0);float fy=v0-j;int j0=j<0?0:j,j1=j+1>=h?h-1:j+1;
      for(int x=0;x<W;x++){float u=(x+.5f)/S-.5f;int i=(int)floorf(u);float fx=u-i;int i0=i<0?0:i,i1=i+1>=w?w-1:i+1;size_t k=(size_t)y*W+x;float*p=R+k*3,m=fmaxf(p[0],fmaxf(p[1],p[2])),fire=ss(.5f,.85f,1-fminf(p[0],fminf(p[1],p[2]))/fmaxf(m,1e-4f));
        float d=(D[j0*w+i0]*(1-fx)+D[j0*w+i1]*fx)*(1-fy)+(D[j1*w+i0]*(1-fx)+D[j1*w+i1]*fx)*fy,q=(L[k]+d+2)/8,g=203*exp2f((lerp1(GP,q)*(1-fire)+lerp1(GC,q)*fire)*ss(.05f,.30f,m)),r0=p[0]*g,g0=p[1]*g,b0=p[2]*g;
        float r=.6274039f*r0+.3292830f*g0+.0433131f*b0,G=.0690973f*r0+.9195404f*g0+.0113623f*b0,bb=.0163914f*r0+.0880133f*g0+.8955953f*b0;float t=fmaxf(r,fmaxf(G,bb));sum+=t;if(t>mx)mx=t;
        r=lerp1(PQ,sqrtf(sqrtf(r/1200)));G=lerp1(PQ,sqrtf(sqrtf(G/1200)));bb=lerp1(PQ,sqrtf(sqrtf(bb/1200)));float Y=.2627f*r+.6780f*G+.0593f*bb;O[k]=(u16)(64.5f+876*Y);cb[k]=(bb-Y)/1.8814f;cr[k]=(r-Y)/1.4746f;}}
    #pragma omp parallel for schedule(static)
    for(int y=0;y<H/2;y++)for(int x=0;x<W/2;x++){float s=0,t=0;for(int j=0;j<2;j++){size_t k=(size_t)(2*y+j)*W+2*x,l=x?k-1:k;s+=cb[l]+2*cb[k]+cb[k+1];t+=cr[l]+2*cr[k]+cr[k+1];}O[N+(size_t)y*(W/2)+x]=(u16)(512.5f+896*s/8);O[N+C+(size_t)y*(W/2)+x]=(u16)(512.5f+896*t/8);}
    fwrite(O,2,N*3/2,stdout);f++;if(mx>top)top=mx;if(sum/N>avgtop)avgtop=sum/N;}
  fprintf(stderr,"%ld frames, brightest spot %.0f nits, brightest frame %.0f nits on average\n",f,top,avgtop);return 0;}
