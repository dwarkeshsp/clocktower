# The whole film as one timeline. film.py OUT W H FPS SPP [shot ...]  -> OUT/<shot>.txt plus OUT/plan.json
import sys,json,os
from rig import *
# ---------------------------------------------------------------- narration cues (film seconds)
START=3.625   # the clock reads this when the film opens; what comes before is only the still pre-roll that the ending dissolves into
VO=dict(p1a=113.4,p1b=118.9,p1c=122.0,p1d=124.62,p1e=127.45,g01a=4.525,g01b=4.045,g01c=4.015,g02a=13.955,g02b=12.985,g02c=12.705,g02d=12.505,g02e=11.615,g03=34.6,g04=55.2,g05=67.9,g06a=91.4,g06b=97.6,g06c=102.9,g07a=113.4,g07b=118.9,g08a=127.6,g08b=133.3,g08c=137.6,g09=145.2,g10a=158.3,g10b=160.9)
BEAT=.725;g_=lambda k:107+BEAT*k   # every cut after the first minute lands on this grid; the score is written on it too
INS=5*BEAT   # one bar added to the primes; the last two shots keep their own clock and simply play this much later
for k_ in('g08a','g08b','g08c','g09','g10a','g10b'):VO[k_]+=INS
BURST=g_(-32);B0_=g_(-54);PRE=2.2;END_GAIN=2.6;SETTLE=g_(-63);FLIP=g_(61);DONE=g_(69);END=g_(82);FIN=END+INS
# ---------------------------------------------------------------- looks
macro=dict(maxB=8,hs=.5,floorOn=1,floorRough=.16,floorLine=1,floorAlb=[.012,.013,.015],sunDir=sun(150,35),sunCol=[c*.10 for c in(.5,.7,1.)],sunR=.03,skyGlow=.1,skyTop=[.002,.004,.010],skyMid=[.005,.009,.020],skyHor=[.010,.014,.026],stars=0,fogC=0,fogD=.008,fogH=3.5,fogG=.4,fogN=.6,fogS=.35,hotPow=.85,hotLen=3.2,actLen=8,actMix=0,litK=8,expo=1.35,grain=.014,vig=.7,bloom=.10,tm=1,edge=.75,power=1.,sat=1.05,clip=0,aper=0,focus=10,depth=1e6,sunDisc=0,
  cnA=0,cnS=0,frA=0,digA=0,digLive=0,digBorn=0,digDie=0,digR=0,boxA=0,xW=0,xT=1,signOn=0,fogAlb=[.95,.95,.95],crust=.7,stoneTex=1,emb=0,embI=1,embR=1,embH=4,embS=.02,embZ=.4,signCold=[.30,.42,.66])
night={**macro,'maxB':7,'floorRough':.2,'floorLine':0,'floorAlb':[.012,.013,.016],'sunDir':sun(168,30),'sunCol':[c*1.7 for c in(.50,.68,1.)],'sunR':.016,'skyTop':[.003,.007,.022],'skyMid':[.008,.017,.044],'skyHor':[.026,.042,.082],'skyGlow':.14,'stars':.5,'fogC':.00001,'fogD':.0008,'fogH':30,'fogG':.45,'fogN':.85,'fogS':.02,'hotPow':7,'hotLen':38,'actLen':7,'actMix':.9,'litK':48,'expo':1.55,'vig':.5,'edge':.5}
dawn={**macro,'maxB':6,'floorRough':.5,'floorLine':0,'floorAlb':[.05,.05,.055],'sunDir':sun(62,7),'sunCol':[c*15 for c in(1.,.60,.33)],'sunR':.0075,'sunDisc':14,'skyTop':[.08,.16,.40],'skyMid':[.30,.35,.55],'skyHor':[1.02,.64,.48],'skyGlow':.45,'fogC':.00003,'fogD':.0036,'fogH':56,'fogG':.72,'fogN':.9,'fogS':.012,'hotPow':5,'hotLen':26,'actLen':7,'actMix':.8,'litK':0,'expo':.62,'vig':.5,'bloom':.08,'grain':.012,'power':1.02,'sat':1.1}
under={**night,'floorOn':0,'fogD':0,'fogC':.00002,'hotLen':8,'hotPow':1.9,'actMix':.4,'actLen':7,'litK':24,'sunCol':[c*1.6 for c in(.5,.66,1.)],'sunDir':sun(38,40),'skyTop':[.0025,.005,.016],'skyMid':[.004,.008,.022],'skyHor':[.008,.012,.028],'expo':1.35,'edge':.7,'stars':0}
meta=dict(macro);meta.update(maxB=5,hs=.5,depth=58,floorRough=.25,floorLine=0,floorAlb=[.010,.011,.013],sunDir=sun(150,28),sunCol=[c*.22 for c in(.45,.66,1.)],sunR=.01,skyTop=[.002,.004,.010],skyMid=[.006,.012,.028],skyHor=[.012,.020,.040],skyGlow=.1,stars=.5,fogC=0,fogD=.0016,fogH=26,fogG=.5,fogN=.6,fogS=.05,hotPow=7,hotLen=16,actLen=5,actMix=1,litK=12,expo=1.5,vig=.5,power=1.05,sat=1.12,edge=.6)
# ---------------------------------------------------------------- A: five squares to a cathedral, one unbroken move
# the turn rate climbs until ticks become a tone: it holds at 110 turns a second (the note A) and dies away at turn 1103
def _g(r): return Clock([(43.0,1.3),(47,min(8,r*.3)),(51.0,r),(53.6,109),(54.6,110),(56,110),(57.4,110),(58.6,109.5),(59.5,98),(SETTLE,24),(68,7)],3,t1=70)
_lo,_hi=8.,100.
for _ in range(50):
    _r=(_lo+_hi)/2;grow=_g(_r)
    if grow.smooth(SETTLE)>1103:_hi=_r
    else:_lo=_r
FLAT=[31.1,31.825,32.55,33.275];TAPS=[10.075+.19*i for i in range(5)]   # four flat turns; five taps on the first move
def turnA(t):   # -> T, xT, xW, depth
    flat=FLAT
    if t<34.9:
        n=1;w=0
        for a in flat:
            if t>=a+.2:n+=1
            elif t>a:w=ss(a,a+.2,t)
        return n,n+1,w,1
    if t<35.6: q=5-4*ss(34.95,35.5,t);n=math.floor(q);return (n,n+1,q-n,1) if q>1 else (1,2,0,1)
    if t<43: return 1+sss(37.2,38.3,t)+sss(41.5,42.3,t),1,0,1e6
    return grow(t),1,0,1e6
SCAN,SCD=VO['g02a']+1.25,.235;LIVES=VO['g02b']+6.83;BORN=VO['g02c']+10.35;DIES=VO['g02d']+14.62   # eight looks, then the three words that matter
hsA=Spl([(0,.5),(45,.5),(54,.36),(70,.36)])
azA=Spl([(START,-90),(5.2,-90),(10.2,-118),(12.8,-115),(15.3,-101),(19.8,-78),(23.3,-107),(26.9,-92),(30.6,-70),(34,-62),(38,-64),(43,-60),(48,-52),(52,-40),(56,-22),(61.1,2),(68,20)],v1=2)
elA=Spl([(START,90),(5.0,90),(10.2,13),(12.8,15),(15.2,50),(17.4,50),(20.0,37),(23.3,37),(26.9,47),(30.6,39),(33.6,34),(37,20),(41,13),(43,11),(48,3),(52,-8),(68,-8)])
zcA=ESpl([(43,2.6),(45,3),(48,4.6),(52,8),(56,12),(61.1,17),(68,22)])
dA=ESpl([(START,17.4),(5.0,17.2),(10.2,5.3),(12.8,5.5),(15.2,8.2),(17.4,7.9),(20.0,6.0),(23.3,4.9),(26.9,5.0),(30.6,8.7),(33.6,8.8),(37,6.3),(41,6.0),(43,7.0),(45,8.7),(46.5,13.4),(48,26),(50,54),(52,101),(56,285),(61.1,492),(64.5,476),(68,430)],v1=-.03)
tgA=Spl([(START,[0,0,.35]),(5.0,[0,0,.35]),(10.2,[0,-.15,.45]),(12.8,[0,-.15,.45]),(15.2,[-.66,-.70,.12]),(17.4,[-.56,-.64,.15]),(20.0,[.2,-.35,.35]),(23.3,[-.72,-.78,.2]),(26.9,[-.05,0,.4]),(30.6,[0,-.1,.35]),(38,[0,-.12,.35])])
fA=Spl([(START,30),(11,34),(34,34),(43,44),(52,54),(68,54)])
def A(t):
    T,xT,xW,dep=turnA(t);hs=hsA(t);H=hs*(grow.smooth(t) if t>43 else 1+ss(37,38.3,t)+ss(41.5,42.3,t))
    L=blend(macro,night,ss(44,53,t));tx,ty,tz=tgA(t);tz=mix(tz,.47*H,ss(38,48,t))
    d=dA(t);k={**L,'T':T,'xT':xT,'xW':xW,'depth':dep,'hs':hs,'cx':513.5,'cy':513.5,**orbit([tx,ty,tz],azA(t),mix(elA(t),math.degrees(math.asin(clamp((zcA(t)-tz)/d,-.9,.9))),ss(44.5,50,t)),d),'fov':fA(t),'focus':d-mix(mix(.85,.22,ss(16,46,elA(t))),.4,ss(34,43,t)),'aper':mix(.10,.085,ss(30,36,t))*ss(5.5,10,t)*(1-ss(45,49,t))}
    k['crust']=mix(.8,.35,ss(46,54,t))
    if t<35.7:k['dT_']=0   # here one board fades into the next; nothing is lifted, so there is no lift to blur
    gR=ESpl([(43,1.7),(48,6),(52,18),(56,40),(61,48)])(t);k.update(emb=round(mix(60,240,ss(43,53,t))),embI=mix(1.5,5.,ss(44,50,t))*ss(START+1.2,START+5,t)*(1-ss(SETTLE-.3,SETTLE+3,t)),embR=gR,embH=ESpl([(43,4.2),(48,16),(52,46),(56,110),(61,150)])(t),embS=ESpl([(43,.018),(48,.075),(52,.20),(56,.46),(61,.62)])(t),embZ=mix(.3,.6,ss(37,40,t)))
    for i,a in enumerate(TAPS): k[f'pu{i}']=3.2*math.exp(-(t-a)/.32)*ss(a-.02,a+.03,t) if a-.02<t<a+3 else 0
    # the rules, lit up on the board
    ga,gb,gc,gd,ge=(VO['g02'+q] for q in 'abcde');F0_=FLAT[0];keep=1-ss(F0_+.02,F0_+.10,t);pl=lambda a,h=.5:math.exp(-(t-a)/h)*ss(a-.05,a+.06,t) if t>a-.05 else 0
    on=ss(ga+3.0,ga+3.4,t)*(1-ss(ge+17.3,ge+18.6,t));k.update(digA=max(on,.001*keep if t>ga else 0),digR=mix(.9,7.5,ss(ga+3.0,ga+5.2,t)))   # the count is taken once, then every square has one
    k.update(digLive=(.5*ss(gb+5.3,gb+5.8,t)+2.2*pl(LIVES,.6))*(1-ss(gc+7.6,gc+8.4,t)),digBorn=(ss(gc+8.4,gc+9.1,t)+1.6*pl(BORN,.6))*keep,digDie=ss(gd+12.3,DIES-.3,t)*keep)   # what is about to happen stays lit until the turn is played
    k.update(boxX=512.5,boxY=512.5,boxN=(t-SCAN)/SCD,boxA=ss(ga+.5,ga+1.,t)*(1-ss(ga+3.7,ga+4.4,t)))
    # the fire dies when it settles
    k['sunDir']=sun(mix(168,193,ss(47,66,t)),mix(26,13.5,ss(49,64,t)));k['sunDisc']=mix(0,5,ss(50,54,t))
    s=ss(SETTLE-.1,SETTLE+2.2,t);k['actMix']=mix(k['actMix'],1,s);k['hotPow']*=mix(1,.55,s)
    k.update(count(t,k));return 'R',k
# the turn count stands on the floor beside the tower, cast from the same fire; it keeps its size as the camera draws back, goes cold when the game settles, and fades before the frame's edge can cut it
GL=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'glyphs.json')));GI={c:i for i,c in enumerate('0123456789,turns')};CN0,CN1=30.2,B0_
def number(t):
    if t<34.9:return sum(t>=a+.10 for a in FLAT)   # the five squares are turn 0: nothing has been played yet
    if t<35.6:return max(0,math.floor(turnA(t)[0])-1)
    return min(1103,math.floor(turnA(t)[0]-1+.12)) if t<SETTLE else 1103
def count(t,k):
    if not CN0<t<CN1:return dict(cnA=0,cnS=0)
    n=number(t);o,f=k['co'],k['cf'];h=math.hypot(o[0],o[1]);D=mix(mix(.86,.80,ss(43,48,t)),.65,ss(53.5,57,t))*h;r=unit(cross(f,[0,0,1]));u=cross(r,f);e=unit([f[0],f[1],0]);tn=math.tan(math.radians(k['fov']/2));z=D*(e[0]*f[0]+e[1]*f[1])-o[2]*f[2];X=.90*tn*16/9*z   # its last letter keeps to the right edge of the frame
    P=[o[0]+e[0]*D+r[0]*X,o[1]+e[1]*D+r[1]*X,0];H=mix(.115,.104,ss(45,51,t))*2*tn*z
    s=.40;x=0;q=[];adv=GL['adv'];cw=max(adv[c][0] for c in '0123456789')
    put=lambda c,w,sc:q.append([GI[c],x+(w*sc-.6*sc)/2,sc])   # each glyph sits in the middle of its cell
    for c in reversed('turn' if n==1 else 'turns'):w=adv[c][0];x-=w*s;put(c,w,s)
    x-=.10
    for c in reversed(f'{n:,}'):w=adv[c][0] if c==',' else cw;x-=w;put(c,w,1.)
    fl=math.exp(-(t-SETTLE)/.7)*ss(SETTLE-.03,SETTLE+.03,t) if t>SETTLE-.03 else 0
    d=dict(cnO=P,cnU=r,cnV=u,cnH=H,cnW=-x+.1,cnB=GL['base'],cnN=len(q),cnS=.975*ss(50.6,51.6,t)*(1-ss(60.5,62,t)),cnA=1.5*ss(CN0,CN0+.7,t)*(1+1.4*fl)*(1-ss(CN1-2.42,CN1-1.35,t)),cnC=ss(SETTLE+.6,SETTLE+4.2,t),cnK=mix(1.,.62,ss(SETTLE+.4,SETTLE+4.2,t))*mix(.55,1,ss(CN0,CN0+1.2,t)))
    for i in range(10):d[f'cs{i}']=q[i] if i<len(q) else [0,9,1]
    return d
# ---------------------------------------------------------------- B: symmetry seen from under the board
B0,B1=g_(-54),g_(-46)
rose=Clock([(B0,26),(B1,58)],8,t1=B1+1)
def B(t):
    u=(t-B0)/(B1-B0);z=-mix(12,47,ss(-.25,1.1,u));a=math.radians(mix(-14,20,u));return 'H',{**under,'T':rose(t),'cx':384.5,'cy':384.5,'co':[.013,.011,z],'cf':[.0004,.0003,1],'cu':[math.sin(a),math.cos(a),0],'fov':66,'hotPow':.36,'crust':.6}
# ---------------------------------------------------------------- C: up the shaft, out through the first move, over the city
C0,C1,C2=B1,g_(-39),107.0;TC=Spl([(C0,1080),(C2,1200)],v0=5,v1=4)
inside={**dawn,'expo':1.9,'skyGlow':1.1,'fogD':.0010,'fogH':300,'hotPow':3,'hotLen':20,'litK':20,'maxB':9,'actMix':1,'sunDir':sun(62,30),'sunCol':[c*9 for c in(1.,.74,.50)]}
def zA(t): q=t-C0;return 3+1.556*q*q+.247*q**3
# the fire climbs the shaft after us: at the edge of the frame on the way up, close below when we look back, and it sinks once we are out
zcam=lambda t:zA(t) if t<C1 else zC(t)
LAG=Spl([(C0,4),(C1-.6,5),(C1,3),(C1+.9,-9),(C1+1.9,-24),(C1+2.9,-42),(C1+3.9,-62),(C1+4.5,-80),(BURST,-150),(BURST+.8,-190)])
def chimney(t):
    q=ss(C1,C1+4.4,t);d=t>=C1;w=ss(C1,C1+2.9,t);z=zcam(t)
    return dict(hotLen=20,actLen=7,litK=20,frA=(mix(.5,.62,ss(C1+1.2,C1+3,t)) if d else .62)*(1-ss(BURST+.3,BURST+2.6,t)),frZ=zcam(min(t,BURST+.2))+LAG(t),frU=mix(10,20,q),frD=mix(45,145,ss(C1+.4,C1+3.6,t)) if d else 90,frR=40,frN=mix(10,30,q),
        emb=240 if t<BURST else 0,embI=6*(1-ss(BURST-.8,BURST-.3,t)),embR=mix(5,9,w),embH=mix(60,110,w),embS=mix(.035,.09,w),embZ=z-mix(64,130,w) if d else z+2.5)
def Ca(t):
    u=(t-C0)/(C1-C0);a=math.radians(mix(16,-6,u));return 'C',{**inside,'T':TC(t),'cx':4096.5,'cy':4096.5,'co':[.01,.01,zA(t)],'cf':[.0005,.0003,1],'cu':[math.sin(a),math.cos(a),0],'fov':84,'clip':.3,'expo':mix(1.15,1.6,ss(0,.8,u)),'litR':150,**chimney(t)}
v0=1.556*2*(C1-C0)+3*.247*(C1-C0)**2;_lo,_hi=.05,1.5
for _ in range(60):
    kk=(_lo+_hi)/2;_z=zA(C1)+v0*(math.exp(kk*(BURST-C1))-1)/kk
    if _z>TC(BURST)*.5: _hi=kk
    else: _lo=kk
def zC(t):
    if t<BURST:return zA(C1)+v0*(math.exp(kk*(t-C1))-1)/kk
    v=v0*math.exp(kk*(BURST-C1));q=t-BURST;s=13;A=(v-s)*.12;return zC(BURST-1e-9)+A*(1-math.exp(-q/.12))+s*q+(369-A-4.7*s)*sss(1.0,4.7,q)   # out into the light, hang over the first move for two beats, then away
xy=Spl([(BURST+.6,[0,0]),(88,[70,170]),(90,[225,470]),(92,[410,800]),(94,[590,1070]),(96,[785,1355]),(98,[985,1655]),(100,[1195,1940]),(102,[1425,2180]),(104,[1665,2375]),(107,[1960,2570])],v1=[92,55])
zz=Spl([(88.5,zC(88.5)),(90.5,735),(92.5,560),(94.5,405),(97,300),(99.5,262),(102,300),(104.5,345),(107,372)],v0=8,v1=4)
tgC=Spl([(88,[620,1080,250]),(91,[760,1350,250]),(94,[1080,1650,330]),(97.2,[1300,1720,455]),(99.2,[1390,1900,440]),(101.5,[2350,2950,300]),(104,[2640,3040,290]),(107,[2680,3070,290])])
hd=62.
def Cb(t):
    p=xy(t);z=mix(zC(t),zz(t),ss(87.6,89.6,t));o=[p[0]+.01,p[1]+.01,z];q=ss(BURST+.5,89.3,t);h=[math.cos(math.radians(hd)),math.sin(math.radians(hd)),0]
    f2=look(o,tgC(t));pi0=-90;e2=math.degrees(math.asin(f2[2]));a2=math.atan2(f2[1],f2[0]);e=math.radians(mix(pi0,e2,q));a=mix(math.radians(hd),a2,q)
    f=[math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)];u=[-math.sin(e)*math.cos(a),-math.sin(e)*math.sin(a),math.cos(e)]
    L=blend({**inside,'actLen':7},dawn,ss(BURST-.35,BURST+1.4,t));L['expo']=mix(mix(1.4,1.6,ss(C1+.8,C1+2.6,t)),.62,ss(BURST-.25,BURST+1.7,t))
    c=chimney(t);L.update({q:v for q,v in c.items() if q[:2]=='fr' or q[:3]=='emb'})
    return 'C',{**L,'T':TC(t),'cx':4096.5,'cy':4096.5,'co':o,'cf':f,'cu':u,'fov':mix(84,64,ss(BURST,90,t)),'clip':.3 if t<BURST else 0,'litR':150 if t<BURST-.4 else 0}
# ---------------------------------------------------------------- D: other first moves, one per beat
D0=107.0;DL=1.45
def mont(i,az0,az1,el,dist,tz,fov,T0,rate,L,tx=0,ty=0):
    def f(t):
        q=t-(D0+i*DL);d=dist*(1-.035*q);return f'm{i}',{**L,'T':T0+rate*q,'cx':MON[i][3],'cy':MON[i][3],**orbit([tx,ty,tz],az0+(az1-az0)*q/DL,el,d),'fov':fov,'focus':d}
    return f
P='../pat/Life/'
MON=[(P+'Miscellaneous/Cambrian-Explosion.rle',900,0),(P+'Rakes/basic-rakes.rle',800,0),(P+'Breeders/p90-rake-factory.rle',1000,0),(P+'Breeders/switch-engine-breeder.rle',1500,0)]
import re
sc=[]
for i,(f,T,_) in enumerate(MON):
    t=open(f).read();m=re.search(r'x\s*=\s*(\d+)\s*,\s*y\s*=\s*(\d+)',t);w,h=int(m[1]),int(m[2]);N=(max(w,h)+T+200+63)//64*64;MON[i]=(f,T,max(w,h),N/2);sc+=[f'board b{i} {N} {N}',f'rle b{i} {f} {(N-w)//2} {(N-h)//2} 0',f'uni m{i} b{i} {T}']
dusk={**dawn,'sunDir':sun(-150,9),'sunCol':[c*9 for c in(1.,.42,.22)],'skyTop':[.05,.05,.20],'skyMid':[.22,.14,.34],'skyHor':[.85,.30,.32],'fogD':.0016,'fogH':60,'expo':.85,'hotPow':6}
blue={**night,'sunCol':[c*5 for c in(.45,.66,1.)],'sunDir':sun(150,32),'skyTop':[.02,.06,.16],'skyMid':[.05,.12,.26],'skyHor':[.14,.24,.38],'skyGlow':.3,'expo':1.2,'stars':.3,'fogD':.0012,'litK':0}
noon={**dawn,'sunDir':sun(-40,42),'sunCol':[c*11 for c in(1.,.90,.78)],'skyTop':[.10,.24,.62],'skyMid':[.34,.48,.82],'skyHor':[.80,.86,.95],'fogD':.0008,'expo':.62}
DS=[mont(0,125,116,-6,525,140,48,330,30,dusk),mont(1,-122,-108,-9,330,118,58,560,34,blue),mont(2,-52,-66,-14,520,205,60,760,34,dawn),mont(3,-118,-104,-13,430,190,64,1000,40,dusk,60,0)]
# ---------------------------------------------------------------- E: a gun
E0=D0+4*DL;E1=g_(16)
gunL={**night,'sunCol':[c*2.2 for c in(.42,.62,1.)],'sunDir':sun(70,22),'hotPow':6,'hotLen':30,'actMix':.6}
GPH=-10
def E(t):
    q=(t-E0)/(E1-E0);T=GPH+640+60/BEAT*(t-E0);return 'G',{**gunL,'T':T,'cx':518,'cy':505,**orbit([mix(40,75,q),mix(40,75,q),mix(30,46,q)],mix(-52,-30,ss(-.1,1.1,q)),mix(-3,-9,q),mix(120,215,ss(-.2,1,q))),'fov':56}
# ---------------------------------------------------------------- F: the primes
F0,F1=E1,g_(28)+INS;CXV,CYV=2800,2491.5
def bell(t):
    for n,a in reversed(BELL):
        if t>a-.02: return {'sgN':n,'sgA':1.6*math.exp(-max(0,t-a)/.45)*ss(a-.02,a+.03,t)}
    return {'sgN':0,'sgA':0}
P2=g_(17)   # the camera passes one slot every half beat, so the primes ring in their own rhythm
def nF(q): return 1.4+(q+F0-P2)/(BEAT/2)
BELL=[]   # (prime, when the camera draws level with it): the numeral flashes and a bell rings
for pr_ in (2,3,5,7,11,13,17,19,23,29,31): BELL.append((pr_,P2+(pr_-2)*BEAT/2))
def F(t):
    q=t-F0;T=2300+56*q;X=lambda n:2568-CXV+.5*(T-60*n);n=nF(q);u=q/(F1-F0)
    o=[X(n)+mix(58,150,ss(.1,1,u)),mix(118,176,ss(0,1,u)),mix(17,64,ss(0,1,u))];tg=[X(n)-mix(24,17,ss(0,.5,u)),0,mix(13,2,u)]
    return 'V',{**night,'floorRough':.13,'floorLine':1,'floorAlb':[.010,.012,.016],'sunCol':[c*.5 for c in(.42,.62,1.)],'fogD':.0010,'fogH':50,'hotPow':6,'hotLen':40,'actLen':5,'actMix':0,'litK':24,'expo':1.45,'T':T,'cx':CXV,'cy':CYV,**aim(o,tg),'fov':50,
      'signOn':1.5*ss(.5,1.3,q),'signGhost':.55*ss(.9,1.8,q),'signX':2568-CXV,'signV':.5,'signP':60,'signY':-7,'signZ':2.2,'signH':15,'signOff':10,'signCol':[1.,.66,.33],'signNear':30,'signHi':47,**bell(t)}
# ---------------------------------------------------------------- T: a Turing machine
G0,G1=g_(28),g_(36)
def TM(t):
    q=(t-G0)/(G1-G0);return 'TM',{**blue,'T':470+30*(t-G0),'cx':TMC,'cy':TMC,**orbit([0,0,mix(150,60,q)],mix(-128,-104,q),mix(17,31,ss(-.2,1.1,q)),mix(1180,1500,q)),'fov':40,'hotPow':9,'litK':0}
t_=open(P+'Signal-Circuitry/Turing-Machine-3-state.rle').read();m_=re.search(r'x\s*=\s*(\d+)\s*,\s*y\s*=\s*(\d+)',t_);w_,h_=int(m_[1]),int(m_[2]);TN=(max(w_,h_)+400+63)//64*64;TMC=TN/2
# ---------------------------------------------------------------- M: squares made of machines made of squares, and out to the first frame
CMX,CMY=19520,13376;M0=G1;MW,MH=39040,26752
def tile(i,j,x,y): return [64+2048*i+x-CMX,64+2048*j+y-CMY]
SKIP=38000   # turns fast-forwarded before the shot; the flip runs from turn 40,250 to 43,000
def _mk(a,b): return Clock([(M0,46/BEAT),(140.5,46/BEAT),(145.5,a*.45),(150.4,a),(152.4,b*.8),(154.6,b),(156.2,b*.5),(157.8,60),(END,24)],100,t1=END+1)
_a,_b=220,900
for _ in range(80):
    c=_mk(_a,_b);p1=c.smooth(FLIP);p2=c.smooth(DONE);_a=clamp(_a*(2250-100)/(p1-100),30,1500);_b=clamp(_b*(5000-2250)/(p2-p1),100,5000)
mclock=_mk(_a,_b)
T0_=lambda x,y,i=9,j=6:tile(i,j,x,y)
hM=ESpl([(M0,36),(136,42),(139,82),(142,300),(145,1150),(148,4300),(151,13500),(154,28500),(156.8,34900),(END-1.5,35640),(END,35640)])
xM=Spl([(M0,T0_(322,468)),(136,T0_(420,340)),(139,T0_(610,130)),(142,T0_(850,-180)),(145,T0_(1024,-560)),(148,T0_(1024,-1900)),(151,T0_(1024,-3900)),(154,T0_(1024,-2200)),(156.8,T0_(1024,1024)),(END,T0_(1024,1024))],v0=[24,-32])
pM=Spl([(M0,-15),(136,-19),(139,-31),(142,-43),(145,-48),(148,-53),(151,-63),(154,-79),(156.8,-90),(END,-90)])
aM=Spl([(M0,-50),(136,-46),(139,-28),(142,14),(145,60),(148,85),(151,90),(154,90),(END,90)])
fM=Spl([(M0,58),(142,54),(150,42),(156.8,30),(END,30)])
pwM=Spl([(1.38,math.log(6)),(2.5,math.log(7)),(3.2,math.log(12)),(3.8,math.log(24)),(4.2,math.log(30)),(4.55,math.log(22))])
def M(t):
    h=hM(t);p=xM(t);e,a=math.radians(pM(t)),math.radians(aM(t));f=[math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)];u=[-math.sin(e)*math.cos(a),-math.sin(e)*math.sin(a),math.cos(e)]
    lh=math.log10(h);L=dict(meta);L['hotPow']=math.exp(pwM(lh));L['fogD']=.0016*(1-ss(1.8,2.8,lh));L['stars']=0;L['litR']=420 if h<260 else 1
    far=ss(3.5,4.45,lh);L['tileIn']=mix(1,3.0,far) if far>0 else 0;L['tileEdge']=mix(1,.16,far)*mix(1,.12,ss(157.4,161.4,t));L['tileR']=math.exp(mix(math.log(60000),math.log(6500),ss(157.4,161.4,t)));r=ss(154.6,158.6,t);L['hotPow']*=mix(1,END_GAIN,r)
    L['hueMix']=r;L['hotTint']=[1.394,.579,.0507]
    return 'M',{**L,'T':mclock(t),'cx':CMX,'cy':CMY,'co':[p[0],p[1],h],'cf':f,'cu':u,'fov':fM(t)}
SHOTS={ # name: (start,end,scene,func)
 'A':(START-PRE,B0,'r.txt',A),'B':(B0,B1,'rose.txt',B),'Ca':(C0,C1,'city2.txt',Ca),'Cb':(C1,C2,'city2.txt',Cb),
 **{f'D{i}':(D0+i*DL,D0+(i+1)*DL,'mont.txt',DS[i]) for i in range(4)},'E':(E0,E1,'gun.txt',E),'F':(F0,F1,'v1.txt',F),'T':(G0+INS,G1+INS,'tm.txt',lambda t:TM(t-INS)),'M':(M0+INS,FIN,'m2.txt',lambda t:M(t-INS))}
SCN={'r.txt':['board R 1024 1024','cell R 513 512 514 512 512 513 513 513 513 514','uni R R 1408'],'rose.txt':['board H 768 768','seed H 384 384 357482 12 8 1 0.345463','uni H H 640'],'mont.txt':sc,
 'gun.txt':['board G 1088 1088','rle G gosper.rle 500 500 0','uni G G 1216'],'tm.txt':[f'board TB {TN} {TN}',f'rle TB {P}Signal-Circuitry/Turing-Machine-3-state.rle {(TN-w_)//2} {(TN-h_)//2} 0','uni TM TB 704'],
 'm2.txt':[f'board M {MW} {MH}','meta M off.pts on.pts 19 13 64 64 10 4 7 5 9 6 10 6 8 7',f'uni M M 64 63 {SKIP}']}
if __name__=='__main__':
    out,W,H,fps,spp=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),float(sys.argv[4]),int(sys.argv[5]);os.makedirs(out,exist_ok=True);want=sys.argv[6:] or list(SHOTS);plan={}
    for f,l in SCN.items(): open(f,'w').write('\n'.join(l)+'\n')
    if want[0][0]=='@':
        ts=[float(x) for x in want[0][1:].split(',')];sh={}
        for i,t in enumerate(ts):
            n=[n for n,(a,b,s,f) in SHOTS.items() if a<=t<b][0];sh.setdefault(n,[]).append((i,t))
        for n,L in sh.items():
            a,b,s,f=SHOTS[n];out_=[]
            for i,t in L: write('/tmp/_f.txt',lambda q,t=t:f(q+t),-.5/fps,1,fps,dict(W=W,H=H,spp=spp),first=i);out_.append(open('/tmp/_f.txt').read())
            open(f'{out}/{n}.txt','w').write(''.join(out_));plan[n]=dict(scene=s,frames=len(L),idx=[i for i,_ in L])
        json.dump(plan,open(f'{out}/plan.json','w'));print({n:p['idx'] for n,p in plan.items()});sys.exit()
    for n in want:
        a,b,s,f=SHOTS[n];n0,n1=(math.floor((x-START)*fps+.5) for x in(a,b));k=write(f'{out}/{n}.txt',f,START+n0/fps,n1-n0,fps,dict(W=W,H=H,spp=spp),first=n0);plan[n]=dict(start=a,end=b,scene=s,frames=k,first=n0)   # every shot sits on the film's own frame grid, so nothing drifts
    print('meta clock',round(_a),round(_b),'flip begins at',round(SKIP+mclock.smooth(FLIP)),'done',round(SKIP+mclock.smooth(DONE)),'end',round(SKIP+mclock.smooth(END)))
    json.dump(plan,open(f'{out}/plan.json','w'),indent=0);print({n:p['frames'] for n,p in plan.items()},sum(p['frames'] for p in plan.values()))
