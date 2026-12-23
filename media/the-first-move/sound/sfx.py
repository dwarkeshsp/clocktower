# the sounds of the board: every tick, whoosh and rumble is placed by the film's own clocks and camera path
import os,sys,math,json,re,numpy as np
sys.path[:0]=['/work/score','/work/film'];os.chdir('/work/film')
from eng import *
import film as f
LEN=176+f.INS;L=int(LEN*SR);OFF=0;BUS={};R=np.random.default_rng(5);T=json.load(open('/work/score/ticks.json'));g=f.g_;Q=f.BEAT/5
load('timp','timpR','gong','bd','cym','cb','cbS','vcT','tuba','blow','orgLP')
db=lambda x:10**(x/20)
def put(bus,t,x,d=0,pan=0,fi=.002,fo=.03):
    t+=OFF   # after the primes everything plays one bar later than its own clock says
    if bus not in BUS:BUS[bus]=np.zeros((L,2),np.float32)
    x=x.astype(np.float32).copy();x=np.stack([x,x],1) if x.ndim==1 else x;a,b=int(fi*SR),int(fo*SR)
    if a:x[:a]*=np.linspace(0,1,a,dtype=np.float32)[:,None]
    if b:x[-b:]*=np.linspace(1,0,b,dtype=np.float32)[:,None]
    s=int(t*SR);x=x[max(0,-s):];s=max(0,s);x=x[:L-s];BUS[bus][s:s+len(x)]+=x*db(d)*np.array([min(1,1-pan),min(1,1+pan)],np.float32)
def sp(x,r): return interp(x,r,int(len(x)/r)-4)
def fl(x,lo=None,hi=None,o=2):
    if lo:x=sosfilt(butter(o,lo,'high',fs=SR,output='sos'),x,axis=0)
    if hi:x=sosfilt(butter(o,hi,'low',fs=SR,output='sos'),x,axis=0)
    return x
def env(x,p,lin=False): t=np.arange(len(x))/SR;e=np.interp(t,[q[0] for q in p],[q[1] for q in p]);return x*(e if lin else db(e))[:,None]
def norm(x,rms=.1): return x/(np.sqrt((x**2).mean())+1e-9)*rms
def pk(x,p=.5): return x/(np.abs(x).max()+1e-9)*p
C_={}
def fx(n):
    if n not in C_:C_[n]=rd(f'/work/fx/{n}.mp3')
    return C_[n]
def onset(x,th=.25): p=np.abs(x).max(1);return int(np.nonzero(p>p.max()*th)[0][0])
def hit(n,name): b=BK[n];return raw(n,b['nm'].index(name))
def noise(d,color=1.): 
    n=int(d*SR);F=np.fft.rfft(R.standard_normal((n,2)),axis=0);k=np.arange(len(F))+1.;return norm(np.fft.irfft(F*(k**(-color/2))[:,None],n,axis=0),.1)
def loop(x,d,xf=1.2):
    n=int(d*SR);w=int(xf*SR);o=x.copy();u=np.sqrt(np.linspace(0,1,w))[:,None]
    while len(o)<n:o=np.concatenate([o[:-w],o[-w:]*u[::-1]+x[:w]*u,x[w:]])
    return o[:n]
# ------------------------------------------------ stone tick: struck marble, morphing into a pure pitched pulse as the ticks speed up
tk=fx('tock_0');o=onset(tk);tk=tk[max(0,o-60):o+int(.16*SR)];ck=fx('clack_1');o=onset(ck);ck=ck[max(0,o-200):o+int(.35*SR)]
def modal(fs,dec,n): t=np.arange(n)/SR;return sum(a*np.sin(2*np.pi*q*t)*np.exp(-t/dec*k) for q,a,k in fs)
stone=pk(fl(sp(tk,.62),60),.5);n=int(.034*SR);pulse=modal([(110,.5,1),(220,.8,1),(440,1,1.2),(660,.6,1.6),(880,.7,2.2),(1320,.5,3),(2200,.35,5),(3520,.22,8)],.0065,n);pulse=pk(np.stack([pulse,pulse],1),.5)
Ep=float((pulse[:,0]**2).sum())/SR
pop=[]   # how many squares changed on each turn, from a fresh simulation: busier turns strike harder
N=700;G=np.zeros((N,N),np.uint8);c=N//2
for x,y in((513,512),(514,512),(512,513),(513,513),(513,514)):G[y-513+c,x-513+c]=1
for k in range(1300):
    s=sum(np.roll(np.roll(G,i,0),j,1) for i in(-1,0,1) for j in(-1,0,1) if i or j);H=((s==3)|((G==1)&(s==2))).astype(np.uint8);pop.append(int((H!=G).sum()));G=H
print('changes per turn',pop[:12],'at 1103',pop[1100:1106])
tt=list(T['ticks']);rr=list(T['rate']);a=1104
while True:   # after it settles the clock runs down: only the blinkers are still ticking
    lo,hi=tt[-1],tt[-1]+1.
    if f.grow.smooth(67.8)<a:break
    for _ in range(40):
        m=(lo+hi)/2
        if f.grow.smooth(m)<a:lo=m
        else:hi=m
    tt.append(hi);rr.append(f.grow.r(hi));a+=1
for i,(t,r) in enumerate(zip(tt,rr)):
    n=i+4;w=(pop[min(n,1299)]/60.)**.35;pan=.35*math.sin(n*1.7)*(1 if r<20 else 20/r)
    if t<f.SETTLE:
        k=min(1,max(0,(math.log(r)-math.log(5))/(math.log(40)-math.log(5))))
        if k<1:put('tick',t,sp(stone,1+.04*math.sin(n*2.4)),-13-7*min(1,r/18)+20*math.log10(max(1e-3,math.cos(k*math.pi/2)))+2*w,pan)
        if k>0:
            lev=np.interp(t,[46,50,53,57,60.6,f.SETTLE],[-31,-25,-21,-17.5,-15,-13]);A=db(lev)/math.sqrt(r*Ep);put('tick',t,pulse,20*math.log10(A*math.sin(k*math.pi/2)*min(1.3,max(.75,w))),pan,0,.004)
    else: put('tick',t,sp(stone[:int(.05*SR)],1.9+.12*(n%2)),-31-.9*(t-f.SETTLE)*1.2,.5*(1 if n%2 else -1),.001,.02)
# ------------------------------------------------ taps, flat turns, the rewind
def ignite(t,d,pan=0,dur=.9,up=.10):   # a square catches fire: soft intake, low bloom, a few sparks
    n=int(dur*SR);q=np.arange(n)/SR;e=np.clip(q/up,0,1)**1.5*np.exp(-np.clip(q-up,0,9)/.20);x=noise(dur,.9);x=fl(x,90,700)*e[:,None]*1.6+fl(x,1400,6500)*(e**1.6)[:,None]*.35;x+=(np.sin(2*np.pi*np.cumsum(58+34*np.exp(-q/.09))/SR)*np.exp(-q/.22)*np.clip(q/.012,0,1)*.16)[:,None];put('tick',t-up,x,d,pan)
def douse(t,d,pan=0):   # and goes out: a hiss that closes
    n=int(1.7*SR);q=np.arange(n)/SR;x=noise(1.7,.3);y=np.zeros_like(x)
    for lo,hi,tc in((300,1100,.55),(1100,3000,.32),(3000,9000,.16)):y+=fl(x,lo,hi)*np.exp(-q/tc)[:,None]
    put('tick',t,y*np.clip(q/.02,0,1)[:,None],d,pan);c=fx('ice_2');put('tick',t+.1,env(c[:int(2.2*SR)],[(0,0),(2.2,-40)]),d-6,pan)
for i,t in enumerate(f.TAPS):put('tick',t,sp(stone,1.25),-20,(-.3,-.1,.1,.2,.3)[i]);ignite(t,-15,(-.3,-.1,.1,.2,.3)[i])
for i,t in enumerate(T['scan']):put('tick',t,sp(stone,1.9 if i in(1,2,3) else 2.6),-21 if i in(1,2,3) else -27,(-.3,-.1,.1,.2,.15,0,-.2,-.3)[i])   # eight looks
ignite(f.LIVES,-9,0,1.4,.25);ignite(f.BORN-1.5,-12,-.25,1.2,.5);ignite(f.BORN,0,-.25,1.4,.12);put('hit',f.BORN,sp(hit('bd','bdrum_mp_1.wav'),.7)[:int(1.2*SR)],-12);douse(f.DIES-.9,-5,.1)
Z_=f.START;put('fire',Z_+.8,env(loop(fl(fx('embers_0'),220,9000),41.6),[(0,-60),(2.5,-7),(5.5,2),(9,1),(12,-3),(26.6,-3),(34.6,-1),(37.6,0),(41.6,-60)]),0);put('fire',Z_+2.2,env(loop(sp(fl(fx('embers_0'),90,2600),.55),9),[(0,-60),(3.2,-1),(6.4,-2),(9,-60)]),2);put('fire',42.,env(loop(sp(fl(fx('embers_0'),160,7000),.8),20),[(0,-60),(3,0),(12,-2),(19,-10),(20,-60)]),2)
for i,t in enumerate(f.FLAT):put('tick',t+.02,stone,-3,0);put('stone',t+.02,sp(ck,.8),-9,0);ignite(t+.1,-7,.2*(-1)**i,.9,.08);put('hit',t+.03,sp(hit('bd','bdrum_mp_1.wav'),.8)[:int(1.2*SR)],-9)
rt=[34.95+.55*s for s in(.326,.5,.674,1.)]
for t in rt:x=sp(stone,1.2)[::-1];put('tick',t-len(x)/SR,x,-10,0,.02,.002)
x=fx('suck_1');e=np.abs(x).max(1);c=np.convolve(e,np.ones(480)/480,'same');b=len(c)-np.nonzero(c[::-1]>c.max()*.3)[0][0];x=x[:b];put('air',35.5-len(x)/SR,x,-14,0,.05,.004)
# ------------------------------------------------ a whole turn of the board lifts: rock on rock
def grind(t0,t1,d,vel,sc=1.):
    n=t1-t0;m=int(n*SR);s=np.linspace(0,1,m);v=np.array([vel(q) for q in s[::480]]);v=np.interp(s,s[::480],v/v.max())
    nz=noise(n,1.);st=np.zeros(m);tq=0.
    while tq<n-.06:   # stick and slip
        i=int(tq*SR);r=6+46*v[min(m-1,i)]*sc;q=int(R.uniform(.004,.02)*SR);st[i:i+q]+=(np.exp(-np.arange(q)/(q/4))*R.uniform(.3,1.))[:max(0,m-i)];tq+=R.exponential(1/r)
    st=np.convolve(st,np.hanning(180)/60,'same');y=fl(nz,140,900)*st[:,None]*2.2+fl(nz,30,95)*2.6+fl(nz,900,4200)*(st**2)[:,None]*.9
    g2=sp(fx('grind_2'),.72);g2=g2[int(.6*SR):][:m] if len(g2)>m+int(.6*SR) else loop(g2,n);rl=sp(hit('timpR','Timpani1_Roll_v5_rr1_Sum.wav'),.5);rl=rl[int(1.5*SR):int(1.5*SR)+m];z=np.zeros((m,2))
    for u,a in((y,.9),(norm(g2,.1),.8),(norm(rl,.1),.7)):z[:len(u)]+=u[:m]*a
    put('stone',t0,z*(v[:,None]**.8),d,0,.03,.03)
bellv=lambda q:30*q*q*(1-q)**2*2+.02
grind(37.15,38.32,9,bellv);grind(41.45,42.32,10,bellv)
def thud(t,d,r=1.):
    x=fx('grindend_0');o=onset(x,.4);put('hit',t-o/SR/r*1.,sp(x,r),d-3,0,.002,.2);x=hit('bd','bdrum_fff_1.wav');o=onset(x,.4);put('hit',t-o/SR/(.7*r),sp(x,.7*r)[:int(4*SR)],d,0,0,.5)
thud(38.28,2);thud(42.28,3)
def drop(t,d,a=64,b=29,dec=.55):   # the weight behind a landing
    q=np.arange(int(1.6*SR))/SR;put('hit',t,np.sin(2*np.pi*np.cumsum(b+(a-b)*np.exp(-q/.09))/SR)*np.exp(-q/dec*1.6)*.7,d,0,.002,.3)
drop(38.28,-1);drop(42.28,0)
for t0_,t1_,d_ in((37.1,38.3,-3),(41.4,42.3,-2)):x=norm(fl(noise(t1_-t0_,1.),45,420),.1);put('air',t0_,env(x,[(0,-40),((t1_-t0_)*.55,-3),((t1_-t0_)*.9,0),(t1_-t0_,-30)]),d_,0,.05,.02)   # and the air it moves
# ------------------------------------------------ the hit at turn 1103, then embers and night wind
def giant(t,d,sub=(62,27,1.6)):
    x=fx('impact_1');o=onset(x,.4);put('hit',t-o/SR/.8,sp(x,.8),d-2,0,0,.5);x=hit('gong','gong_hit_fff.wav');o=onset(x,.3);put('hit',t-o/SR/.45,sp(x,.45)[:int(9*SR)],d-9,0,0,1.5)
    q=np.arange(int(3.2*SR))/SR;ph=2*np.pi*np.cumsum(sub[1]+(sub[0]-sub[1])*np.exp(-q/.16))/SR;put('hit',t,np.sin(ph)*np.exp(-q/sub[2]*1.6)*.7,d-3,0,.002,.4)
giant(f.SETTLE,0)
put('bed',61.6,env(loop(fl(fx('embers_0'),150),13),[(0,-60),(1.5,-20),(8,-22),(13,-60)]),-3);put('air',60.2,env(loop(fl(fx('wind_1'),90),14),[(0,-60),(2.5,-20),(6.5,-20),(9,-34),(14,-60)]),0)
# ------------------------------------------------ the shaft: draught, then the pillars go by faster and faster until it bursts
put('air',f.C0-.5,env(loop(fl(fx('shaft_1'),60),7),[(0,-60),(1.,-15),(5,-13),(7,-60)]),0)
t0,t1=f.C1,f.BURST-.2;m=int((t1-t0)*SR);ts=t0+np.arange(0,m,240)/SR;z_=np.array([f.zC(t) for t in ts]);v=np.gradient(z_,ts);z_=np.interp(np.arange(m)/240,np.arange(len(ts)),z_);v=np.interp(np.arange(m)/240,np.arange(len(ts)),v);u=np.clip(np.log(v/v[0])/np.log(v[-1]/v[0]),0,1)
nz=noise((t1-t0)+.01,.8)[:m];out=np.zeros((m,2))
for lo,hi,c0 in((60,220,0.),(220,700,.25),(700,2200,.5),(2200,8000,.72)):out+=fl(nz,lo,hi)*(np.clip((u-c0)*2.2,0,1)[:,None]*1.0+.05)
flut=.35+.65*(.5+.5*np.cos(2*np.pi*z_/14.))**2;put('air',t0,out*(flut*(.12+u**1.6*1.5))[:,None],3,0,.05,.006)
x=fx('rush_0');e=np.convolve(np.abs(x).max(1),np.ones(2400)/2400,'same');b=len(e)-np.nonzero(e[::-1]>e.max()*.45)[0][0];x=x[:b];put('air',t1-len(x)/SR,env(x,[(0,-14),(len(x)/SR*.6,-8),(len(x)/SR,0)]),-2,0,.2,.006)
# the fire that climbs after us: a furnace, loudest when we turn and look down into it, then outrun
def furnace(d):
    m=int(d*SR);q=np.arange(m)/SR
    def flap(r,lo): k=int(d*r)+3;return np.interp(q*r,np.arange(k),lo+(1-lo)*R.beta(1.6,1.6,k))   # flames beat unevenly
    lo=fl(noise(d,1.2)[:m],38,190)*flap(7,.35)[:,None];hi=fl(noise(d,1.)[:m],190,900)*(flap(11,.15)*flap(3,.5))[:,None]*1.5+fl(noise(d,.7)[:m],900,5200)*(flap(17,.02)**1.6*flap(3,.4))[:,None]*1.1;k=.1/np.sqrt(((lo+hi)**2).mean());return lo*k,hi*k
def crackle(d,r):   # sparks: short dry snaps, thrown about the room
    m=int(d*SR);y=np.zeros((m,2));t=0.
    while t<d-.05:
        n=int(R.uniform(.002,.011)*SR);i=int(t*SR);p=R.uniform(-.8,.8);g_=10**(R.uniform(-26,0)/20);y[i:i+n]+=(R.standard_normal(n)*np.exp(-np.arange(n)/(n/5.)))[:,None]*g_*np.array([min(1,1-p),min(1,1+p)]);t+=R.exponential(1/r)
    return fl(y,900,9500)*.45
d=f.BURST-f.C0+.6;c1=f.C1-f.C0+.5;lo,hi=furnace(d)   # the deep part carries the cut; the bright part steps back while the voice says what the floor is
put('roar',f.C0-.5,env(lo,[(0,-60),(.6,-19),(1.4,-12),(c1-.5,-7.5),(c1-.03,-6.5),(c1+.05,0),(c1+.9,-.5),(c1+2.,-5),(c1+3.4,-12),(c1+4.6,-23),(d,-60)]),0,0,.05,.05)
put('roar',f.C0-.5,env(hi+crackle(d,34)*.8,[(0,-60),(.6,-22),(1.4,-15),(c1-.5,-11),(c1-.03,-10),(c1+.03,-5),(c1+.2,-15),(c1+2.45,-15),(c1+2.75,-9),(c1+3.4,-14),(c1+4.6,-24),(d,-60)]),0,0,.05,.05)
whump=norm(fl(noise(1.6,1.6),28,240),.1)*np.exp(-np.arange(int(1.6*SR))/SR/.34)[:,None];put('roar',f.C1-.012,whump,7,0,.008,.05)
giant(f.BURST,3,(70,26,2.2));x=fx('burst_2');o=onset(x,.4);put('hit',f.BURST-o/SR,x,0,0,0,.6)
# ------------------------------------------------ over the city: wind follows the speed, towers swing past where they really stand
P=[(int(l.split()[2])-4096,int(l.split()[3])-4096) for l in open('city2.txt') if l.startswith('seed')];ts=np.arange(f.BURST+1.,f.C2,.05);pos=np.array([list(f.Cb(t)[1]['co'])+list(f.Cb(t)[1]['cf']) for t in ts]);sv=np.linalg.norm(np.gradient(pos[:,:3],ts,axis=0),axis=1)
w=loop(fl(fx('wind_1'),70),f.C2-f.BURST+1.5);e=np.interp(np.arange(len(w))/SR+f.BURST,ts,sv)/180.;put('air',f.BURST,w*(np.clip(e,.15,1.6)[:,None]**1.2),-7,0,.05,1.2)
n_=0
for q in P:
    d=np.hypot(pos[:,0]-q[0],pos[:,1]-q[1]);i=int(d.argmin())
    if d[i]<300 and 3<i<len(ts)-3 and ts[i]>86.5:
        side=pos[i,3]*(q[1]-pos[i,1])-pos[i,4]*(q[0]-pos[i,0]);pan=-.75*np.sign(side);k=fx(('pass_2','pass2_2','pass_0')[n_%3]);r=(.62,.8,.55)[n_%3];x=sp(k,r);c=np.convolve(np.abs(x).max(1),np.ones(4800)/4800,'same').argmax()/SR;put('air',ts[i]-c,x,-4-9*(d[i]-110)/190,pan,.1,.2);n_+=1
print('towers passed',n_)
# ------------------------------------------------ hard cuts: a breath pulled backwards into each blow
for k in range(4):
    t=g(2*k);x=sp(fx('pass_2'),.9)[::-1];x=x[-int(.42*SR):] if False else x;c=np.convolve(np.abs(x).max(1),np.ones(2400)/2400,'same').argmax();x=x[max(0,c-int(.5*SR)):c+200];put('air',t-len(x)/SR,x,-11,0,.2,.006);thud(t,-7,1.05)
thud(g(8),-7);thud(g(16),-10)
# the gun: one glider every half beat, a small dry valve
for k in range(16):
    t=g(8)+k*f.BEAT/2;put('mach',t,sp(ck,1.7)[:int(.12*SR)],-22,-.5);x=noise(.16,.6);put('mach',t,fl(x,900,5200)*np.exp(-np.arange(len(x))/SR/.035)[:,None],-19,-.5)
for n,t in f.BELL:x=sp(fx('pass_0'),1.1);c=np.convolve(np.abs(x).max(1),np.ones(2400)/2400,'same').argmax()/SR;put('air',t+.12-c,x,-19,-.4,.1,.2)
# ------------------------------------------------ the Turing machine: iron and stone on the beat
OFF=f.INS
for b in range(8):
    for q,(r,d) in enumerate(((.42,-6),(1.1,-19),(.8,-14),(1.1,-19),(.66,-12))):put('mach',g(28+b)+q*Q,sp(ck,r),d-6,(0,.3,-.35,.3,-.2)[q])
ge=loop(sp(fx('gears_0'),.30),g(36)-g(28)+1);put('mach',g(28)-.1,env(norm(ge,.08),[(0,-30),(.6,-4),(5.4,-4),(6.6,-40)]),-9,0,.1,.3)
# ------------------------------------------------ street level: the hum of a city of machines, one volley of ships per beat; altitude takes it away
n=int((150-g(35))*SR);q=np.arange(n)/SR;t=q+g(35);hum=np.zeros((n,2))
for h,a in((55,1.),(110,.8),(165,.35),(220,.4),(330,.22),(440,.16),(660,.09)):
    for c in(0,1):hum[:,c]+=a*np.sin(2*np.pi*(h*(1+.0016*(c-.5)))*q+R.uniform(0,6))*(1+.3*np.sin(2*np.pi*q*(.31+.13*h/110)+c))
be=((t-g(36))/f.BEAT)%1;thr=.55+.45*np.exp(-be*3.2);h_=np.array([f.hM(max(f.M0,min(f.END,x))) for x in t[::4800]]);alt=np.interp(np.arange(n)/4800,np.arange(len(h_)),np.log10(h_/36.))
hum*=(thr*db(-6-15*alt)*np.clip((t-g(35.4))/.6,0,1))[:,None];put('mach',g(35),hum*.07,2,0,.01,.5)
sw=loop(fl(fx('swarm_1'),500),n/SR)[:n]*(db(-3-11*alt)*(.5+.5*np.exp(-be*4.5))*np.clip((t-g(35.4))/.5,0,1))[:,None];put('mach',g(35),sw,-6,0,.01,.5)
for b in range(int((143-f.M0)/f.BEAT)):
    t_=f.M0+b*f.BEAT;i=int((t_-g(35))*SR);put('mach',t_,sp(ck,.55),-17-14*alt[min(i,n-1)],0)
w=loop(fl(fx('wind_1'),60),f.DONE-139+2);e=np.interp(np.arange(len(w))/SR,[0,4,9,12,17,20],[-40,-22,-14,-12,-16,-40]);put('air',139,w*db(e)[:,None],0,0,.5,1)
# the ground falls away: a swell below the narrator's voice, and one blow as the great squares come into view
x=norm(fl(noise(f.DONE-142.,1.1),30,190),.1);put('bed',142.,env(x,[(0,-60),(3.2,-14),(8.5,-3),(9.2,-5),(13.5,1),(f.DONE-142.,3)]),0,0,.5,.01);giant(g(60),-1,(60,25,2.4))
# ------------------------------------------------ squares the size of cities turn over
n=f.DONE-f.FLIP;grind(f.FLIP-.6,f.DONE,5,lambda q:.15+1.1*q**1.2,1.4)
ge=loop(sp(fx('gears_0'),.17),n+1);put('stone',f.FLIP-.5,env(norm(ge,.09),[(0,-40),(1,-8),(n+.45,0)]),-3,0,.3,.01);x=sp(fx('turn_0'),.85);e=np.convolve(np.abs(x).max(1),np.ones(2400)/2400,'same').argmax()/SR;put('stone',f.DONE-e,x,-2,0,.5,.3)
giant(f.DONE,5,(66,24,2.6));thud(f.DONE,0,.6)
# ------------------------------------------------ the end is the beginning: air in the pipes, embers
put('bed',156.8,env(loop(fl(fx('embers_0'),150),16),[(0,-60),(2.5,-19),(16,-19)]),-3)
bl=loop(norm(fl(raw('blow',0),40,5000),.05),LEN-.1,2.);OFF=0;put('bed',0,bl,-28)
# ------------------------------------------------ into the same church as the music
ir=cathedral();SEND=dict(tick=-13,stone=-9,air=-13,hit=-9,bed=-30,mach=-11,fire=-22,roar=-15);TRIM=dict(tick=-3,stone=-8,air=3,hit=-12,bed=3,mach=3,fire=19,roar=7.5);M=np.zeros((L,2),np.float32)
for n,x in BUS.items():
    y=(x+reverb(x,ir)*db(SEND[n]))*db(TRIM[n]);M+=y;tt_,l=lufs(y);print(f'{n:6s} peak {np.abs(y).max():.2f} max short-term {l.max():.1f}')
wav('/work/score/sfx.wav',M);tt_,l=lufs(M);print('every 4 s',[(round(a),round(b)) for a,b in zip(tt_[::8],l[::8])])
