// Find many good symmetric seeds: keep those that stay inside a plot and are big. Prints: seed n sym odd p life ext pop died
#include "rle.h"
#include "vec.h"
#include <cstring>
#include <thread>
#include <atomic>
#include <mutex>
typedef uint64_t u64;
struct R{float score;int life,ext,pop,died;uint32_t sd;int n,sym,odd;float p;};
int main(int c,char**v){int N=atoi(v[1]);std::atomic<int> id(0);std::mutex mu;vector<R> out;vector<std::thread> T;const int W=6,H=384,o=192;
 for(int t=0;t<120;t++)T.emplace_back([&]{vector<u64> a(W*(H+2)),b(W*(H+2));for(;;){int k=id++;if(k>=N)break;int n=3+hash2(k,1)%10,sym=(hash2(k,2)%3)?8:4,odd=hash2(k,3)&1;float p=.2f+.4f*hashf(hash2(k,4));std::fill(a.begin(),a.end(),0);std::fill(b.begin(),b.end(),0);
   {Rng g=seedRng(k,n,sym*2+odd);auto put=[&](int x,int y){a[(y+1)*W+(x>>6)]|=1ull<<(x&63);};for(int y=0;y<n;y++)for(int x=(sym==8?y:0);x<n;x++)if(rnd(g)<p)for(int sx=0;sx<2;sx++)for(int sy=0;sy<2;sy++){int X=sx?-x-(odd?0:1):x,Y=sy?-y-(odd?0:1):y;put(o+X,o+Y);if(sym==8)put(o+Y,o+X);}}
   u64 seen[16]={0};int life=0,ext=0,died=0;double mass=0;int ns=0;
   for(int g=1;g<=1500;g++){for(int y=0;y<H;y++){const u64*u=&a[y*W],*m=u+W,*d=m+W;u64*q=&b[(y+1)*W];for(int i=0;i<W;i++){
       #define L_(r) ((r[i]<<1)|(i?r[i-1]>>63:0))
       #define R_(r) ((r[i]>>1)|(i<W-1?r[i+1]<<63:0))
       u64 ul=L_(u),ur=R_(u),ml=L_(m),mr=R_(m),dl=L_(d),dr=R_(d),s0=ul^u[i]^ur,c0=(ul&u[i])|(ur&(ul^u[i])),s1=ml^mr,c1=ml&mr,s2=dl^d[i]^dr,c2=(dl&d[i])|(dr&(dl^d[i])),t0=s0^s1^s2,k0=(s0&s1)|(s2&(s0^s1)),x=c0^c1^c2,y2=(c0&c1)|(c2&(c0^c1)),t1=x^k0,k1=x&k0;q[i]=~(y2|k1)&t1&(t0|m[i]);}}
     a.swap(b);if(g%6==0){int pop=0,e=0;u64 h=1469598103934665603ull;for(int y=o-110;y<o+110;y++){const u64*q=&a[(y+1)*W];u64 z=0;for(int i=1;i<W-1;i++){z|=q[i];pop+=__builtin_popcountll(q[i]);h=(h^q[i])*1099511628211ull+y;}if(z)e=std::max(e,abs(y-o));}if(!pop){died=1;life=g;break;}mass+=pop;ext=std::max(ext,e);bool rep=false;for(u64 s:seen)if(s==h)rep=true;if(rep){life=g;break;}seen[ns++&15]=h;}life=g;}
   R r={(float)(mass),life,ext,(int)(mass/(life/6+1)),died,(uint32_t)k,n,sym,odd,p};if(life>120&&mass/(life/6+1)>90){std::lock_guard<std::mutex> l(mu);out.push_back(r);}}});
 for(auto&t:T)t.join();std::sort(out.begin(),out.end(),[](const R&a,const R&b){return a.score>b.score;});for(auto&r:out)printf("%u %d %d %d %.6f %d %d %d %d\n",r.sd,r.n,r.sym,r.odd,r.p,r.life,r.ext,r.pop,r.died);}
