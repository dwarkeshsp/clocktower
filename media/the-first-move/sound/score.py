# "Whose move": the score. One five-note figure for the five squares, A C E D B, runs through everything.
import sys,json,math,numpy as np
from eng import *
B=.725;Q=B/5;g=lambda k:107+B*k
M5=[69,72,76,74,71];T=json.load(open('/work/score/ticks.json'));EV=[]
OFF=0;INS=5*B   # the bar added to the primes: everything after it is written on the old clock and played this much later
def ev(n,t,m,d,db=0,bus='org',**k): EV.append(dict(n=n,t=t+OFF,m=m,d=d,db=db,bus=bus,**k))
REG={'flute':[('orgQ',0,0)],'flutes':[('orgQ',0,0),('orgQ',12,-7)],'soft':[('orgQ',0,0),('orgQ',12,-9),('orgL',0,-15)],'princ':[('orgL',0,0),('orgQ',0,-3),('orgQ',12,-6)],
 'full':[('orgL',0,0),('orgL',12,-5),('orgQ',0,-3),('orgL',-12,-8),('orgL',24,-13)],'tutti':[('orgL',0,0),('orgL',12,-3),('orgL',-12,-5),('orgL',24,-9),('orgL',19,-12),('orgQ',0,-2),('orgQ',12,-5)],
 'ped':[('orgLP',0,0),('orgQP',0,-5)],'pedS':[('orgQP',0,0)],'ped32':[('orgLP',0,0),('orgLP',-12,-3),('orgL',12,-10)]}
def org(t,ms,d,reg='princ',db=0,**k):
    for m in (ms if isinstance(ms,(list,tuple)) else [ms]):
        for n,s,a in REG[reg]:
            lo,hi={'orgL':(36,96),'orgQ':(36,96),'orgLP':(24,56),'orgQP':(36,66)}[n];q=m+s
            while q>hi+1:q-=12
            while q<lo-1 and n!='orgLP':q+=12
            ev(n,t,q,d,db+a,'org',**{'rel':.22,**k,'pan':.25*math.sin(q*2.1)})   # pipes stand left and right of each other
def pno(t,m,db=0,v=4,d=6.,**k): ev('pno',t,m,d,db,'pno',**{'v':v,'rel':1.5,'lp':3400 if v<=4 else 6500,**k})
def bell(t,m,db=0,d=5,**k): ev('glock',t,m,d,db,'bel',**k)
def harp(t,m,db=0,d=4,**k): ev('harp',t,m,d,db,'bel',**k)
def strg(t,ms,d,db=0,att=.6,rel=.8,v=1,**k):   # a string orchestra laid out by register
    for m in ms:
        n='cb' if m<43 else 'vc' if m<55 else 'vla' if m<65 else 'vln';ev(n,t,m,d,db,'str',att=att,rel=rel,v=v,**{**k,'pan':{'cb':.35,'vc':.25,'vla':.05,'vln':-.35}[n]})
def trem(t,ms,d,db=0,att=.8,rel=.5,v=1,**k):
    for m in ms: n='vcT' if m<55 else 'vlaT' if m<65 else 'vlnT';ev(n,t,m,d,db,'str',att=att,rel=rel,v=v,**k)
def spic(t,m,db=0,v=1,**k): n='cbS' if m<38 else 'vcS' if m<55 else 'vlaS' if m<62 else 'vlnS';ev(n,t,m,.5,db,'str',v=v,**k)
def brass(t,ms,d,db=0,v=2,att=.15,rel=.5,**k):
    for m in ms: n='tuba' if m<43 else 'tbn' if m<57 else 'hn' if m<70 else 'tpt';ev(n,t,m,d,db,'brs',v=v,att=att,rel=rel,**{**k,'pan':{'tuba':.3,'tbn':.2,'hn':-.2,'tpt':.1}[n]})
def one(n,t,name,db=0,rate=1.,d=20,bus='prc',**k):
    i=BK[n]['nm'].index(name);ev(n,t,60,d,db,bus,zi=i,rate=rate,one=1,**k)
def timp(t,m,db=0,v=3,**k): one('timp',t,'Timpani1_Hit_v3_rr1_Sum.wav' if v>=3 else 'Timpani1_Hit_v1_rr1_Sum.wav',db,2**((m-41.47)/12),nrm=1,**k)
def roll(t,m,d,db=0,sw=None): one('timpR',t,'Timpani1_Roll_v5_rr1_Sum.wav',db,2**((m-41.47)/12),d=d,sw=sw,nrm=1)
def boom(t,db=0,rate=1.): one('bd',t,'bdrum_fff_1.wav',db,rate,nrm=1);one('bd',t,'bdrum3_fff_1.wav',db-4,rate*.8,nrm=1)
def gong(t,db=0,name='gong_hit_ff.wav',rate=1.): one('gong',t,name,db,rate,nrm=1)
load('orgL','orgQ','orgLP','orgQP','vln','vla','vc','cb','vlnT','vlaT','vcT','vlnS','vlaS','vcS','cbS','hn','tbn','tuba','tpt','harp','glock','mar','pno','timp','timpR','gong','bd','cym')
# ---------------------------------------------------------------- I. five squares, a felt piano, a lot of air
Z=T['start'];VO=T['vo'];pno(Z+.30,69,-3);pno(Z+.30,45,-15);pno(Z+2.55,72,-6);pno(Z+4.86,76,-6)
for i,m in enumerate(M5):pno(T['taps'][i],m,-5+(-1.5 if i%2 else 0),d=4)
pno(Z+9.98,57,-6);pno(Z+9.98,33,-9,d=9)
strg(Z+8.4,[33,45],7.6,-21,att=3.2,rel=2.6)
for i,t in enumerate(T['scan']):   # eight neighbours: the three that are lit ring lower and rounder
    lit=i in(1,2,3);harp(t,[81,69,72,76,88,91,93,96][i],-10.5 if lit else -16,2.5)
    if lit:pno(t,[57,60,64][i-1],-9,d=3)
a=VO['g02a'];pno(a+3.15,52,-10);pno(a+3.15,57,-9)
q=T['lives']+.62
for m,d in((60,0),(64,.05),(69,.1)):pno(q+d,m,-7)                                         # it lives
strg(VO['g02b']+4.9,[45,52],5.6,-20,att=2.2,rel=2.2)
q=T['born']+.55;pno(q,76,-6);pno(q+.1,83,-9);bell(q+.05,88,-20)                          # it's born
strg(q-.3,[53,57],4.3,-21,att=1.6,rel=1.4)
q=T['dies']+.62;pno(q,46,-6,d=5);pno(q+.03,41,-8,d=5);pno(q+.06,53,-10,d=5)               # it dies
strg(q-.7,[34,41],3.6,-19,att=.8,rel=1.6)
for i,(t,m) in enumerate(zip([30.375]+T['flat'],M5)):                                     # five turns, five notes
    pno(t,m,-1.5,v=6,d=5);pno(t,m-12,-8,d=5);org(t,m-12,.5,'flute',-19,att=.03,rel=.5)
    if i==0:pno(t,33,-6,d=7)
    one('bd',t,'bdrum_p_1.wav',-15-(.0),1.25)
strg(30.4,[45],3.6,-20,att=1.,rel=.9)
for i,s_ in enumerate((.326,.5,.674,1.)):pno(34.95+.55*s_-.30,[71,74,76,69][i],-5,v=6,d=.30,rev=1,rel=.01,att=.05)      # and back to the start
# ---------------------------------------------------------------- II. lift every turn
pno(38.25,33,-3,v=6,d=8);pno(38.25,45,-6,d=8);pno(38.27,57,-9,d=8);pno(42.25,40,-3,v=6,d=8);pno(42.25,52,-6,d=8);pno(42.27,60,-9,d=8);pno(42.3,64,-10,d=8)
org(36.6,[45],9.,'pedS',-17,att=2.5,rel=2.);org(38.2,[33],11.2,'ped',-21,att=2.,rel=2.);org(42.2,[52,57],6.8,'flute',-22,att=2.,rel=1.5);strg(38.2,[33,45],10.8,-19,att=2.5,rel=1.5);strg(42.2,[52],6.8,-20,att=2.,rel=1.5)
# ---------------------------------------------------------------- III. ticks become an arpeggio, the arpeggio becomes a chord
tk=T['ticks']
for i,t in enumerate(tk):
    r=T['rate'][i]
    if r>42 or t>51:break
    m=M5[(i+2)%5]+(12 if (i//5)%4==3 else 0);a=-9-4*min(1,math.log(max(r,1.3)/1.3)/math.log(30))+min(3,max(0,t-47)*.8);org(t,m,max(.07,min(.42,.8/r)),'flutes',a,att=.012,rel=.10+min(.25,.3/r));
    if r<16:pno(t,m-(24 if i%5==0 else 12),-10-4*min(1,r/16),v=4,d=2.5)
    if r<30 and i%5==0:org(t,33 if (i//5)%2==0 else 40,min(1.5,4/r),'pedS',-14,att=.05,rel=.4)
c1=[57,60,64,71,74]                                                                         # the same five notes at once
org(46.6,c1,9.9,'flutes',-18,att=4.,rel=1.2,sw=[(0,0),(1,7)]);trem(48.0,[57,60,64,71,74],8.6,-20,att=3.5,sw=[(0,0),(1,9)]);org(g(-80),[33],5.8,'ped',-13,att=1.5,rel=.6,sw=[(0,0),(1,4)])
for k,p,ch in((-72,29,[53,57,60,64,69,72]),(-68,26,[50,57,60,65,69,76]),(-66,28,[52,56,59,64,68,74])):
    d=(4 if k==-72 else 2 if k==-68 else 3)*B;lift={-72:-9,-68:-6,-66:-4.}[k]
    org(g(k),ch,d,'princ' if k<-66 else 'full',lift,att=.25,rel=.35,sw=[(0,0),(1,2.5)]);org(g(k),p,d,'ped32',lift+3,att=.12,rel=.3);strg(g(k),[p+12,p+24]+ch[1:],d,lift-1,att=.5,rel=.5,v=3 if k>-72 else 1,sw=[(0,0),(1,3)])
    if k>-72:brass(g(k),[p+12,p+24,ch[1]],d,lift-3,v=2,att=.7,sw=[(0,-4),(1,3)])
roll(g(-66),40,3*B+.05,-9,[(0,-20),(1,2)])
z=g(-63)                                                                                     # turn 1103: it settles
org(z,[33,45,52,57,60,64,69,72,76],.42,'tutti',1,rel=.25);org(z,[33],.5,'ped32',5,rel=.3);brass(z,[33,45,52,57,64],.4,0,v=3,att=.01,rel=.35);strg(z,[33,45,57,64,69,76],.4,-1,att=.01,rel=.4,v=3);boom(z,3);gong(z,-9);timp(z,45,1)
# ---------------------------------------------------------------- IV. nobody designed this
strg(g(-61.3),[88],7.2,-24,att=2.4,rel=2.5);strg(g(-60),[81],6.4,-27,att=2.4,rel=2.5);pno(65.25,33,-7,d=9);pno(65.27,45,-11,d=9)
# ---------------------------------------------------------------- V. symmetry: the figure and its mirror image about D, then the whole thing backwards
b0=g(-54);mir=[2*74-m for m in M5];F_=[(i,m,w) for i,(m,w) in enumerate(zip(M5,mir))];seq=[]
for bt in range(8):
    for i in range(5):
        j=(bt*5+i) if bt<4 else (39-(bt*5+i));o=[0,0,12,12][j//5];seq.append((b0+bt*B+i*Q,M5[j%5]+o,mir[j%5]-o))
for i,(t,a,c) in enumerate(seq):
    f=-9+5*math.sin(math.pi*i/40);harp(t,a,f,3,pan=-.35);harp(t,c,f-1,3,pan=.35)
    if i>=5:bell(t,a+12,f-15,3,pan=-.4);bell(t,c+24,f-17,3,pan=.4)
    if i>=10:org(t,a,.11,'flute',f-10,rel=.12);org(t,c,.11,'flute',f-10,rel=.12)
strg(b0-.1,[43,50,57,62,69],8*B+.3,-15,att=1.8,rel=1.,sw=[(0,0),(.5,4),(1,0)]);org(b0,[38],8*B,'pedS',-15,att=1.4,rel=.8)
# ---------------------------------------------------------------- VI. look up; the floor is now
c0=g(-46);up=[57,60,64,62,59]
for bt in range(7):
    f=-8+bt*.8
    for i in range(5):
        m=up[i]+12*(bt//2)+(0 if bt<4 else 2 if i in(0,4) else 0);t=c0+bt*B+i*Q;harp(t,m,f,3,pan=.3*math.sin(i));org(t,m+12,.12,'flute',f-7,rel=.14)
        if bt>=3:bell(t,m+12,f-15,3)
org(c0,[41,48,57,60,64,67],4*B,'flutes',-14,att=.8,rel=.6);strg(c0,[41,48,57,60,64,67],4*B,-12,att=.9,rel=.7,sw=[(0,0),(1,3)]);org(c0,[29],4*B,'ped',-12,att=.5,rel=.5)
org(c0+4*B,[43,50,55,59,62,69],3*B,'soft',-11,att=.5,rel=.5);strg(c0+4*B,[43,50,59,62,69],3*B,-9,att=.7,rel=.5,sw=[(0,0),(1,3)]);org(c0+4*B,[31],3*B,'ped',-10,att=.4,rel=.4)
c1=g(-39);boom(c1,-2);gong(c1,-14,'gong_hit_mf.wav')
E7=[64,69,71,74,76];stop=g(-32)-.20                                                         # everything holds its breath before the burst
for bt in range(7):
    f=-9+bt*1.5
    for i in range(5):
        t=c1+bt*B+i*Q
        if t>stop-.05:break
        m=E7[i]-12+12*(bt//3)+(0 if bt<6 else 12);org(t,m,.11,'princ' if bt>1 else 'flutes',f-3,rel=.1);spic(t,m-12 if m>66 else m,f+1,v=2,pan=.3);spic(t,m,f,v=2,pan=-.3)
org(c1,[28],stop-c1,'ped32',-5,att=.03,rel=.12,sw=[(0,0),(1,5)]);org(c1,[52,57,59,64],stop-c1,'full',-14,att=1.,rel=.12,sw=[(0,-3),(1,9)]);trem(c1,[52,57,59,64,71,76],stop-c1,-15,att=1.,rel=.12,v=2,sw=[(0,-2),(1,10)]);brass(c1+2*B,[40,52,59,64],stop-c1-2*B,-14,v=2,att=1.,rel=.12,sw=[(0,-6),(1,8)]);roll(c1+3.4*B,40,stop-c1-3.4*B,-7,[(0,-22),(1,3)])
one('cym',stop-3.0,'susp_hit_softmall_roll4_fff_long.wav',-9,d=3.0,rel=.1,sw=[(0,-24),(.6,-9),(1,2)],nrm=1)
# ---------------------------------------------------------------- VII. the city: the same five notes, as wide as the sky
H=[(29,[41,48,53,57,60,65]),(24,[48,55,60,64,67]),(31,[43,50,55,59,62,67]),(33,[45,52,57,60,64,69]),(29,[41,48,53,57,60,65]),(28,[40,52,55,60,64,67]),(26,[38,50,57,62,65,69]),(28,[40,52,56,59,64,68])]
ME=[(0,69,2),(2,72,2),(4,76,4),(8,74,2),(10,71,2),(12,72,1),(13,71,1),(14,69,2),(16,69,1),(17,72,1),(18,77,2),(20,79,3),(23,76,1),(24,77,2),(26,76,1),(27,74,1),(28,76,3),(31,74,1)]
z=g(-32)
for i,(p,ch) in enumerate(H):
    t=z+i*4*B;d=4*B-.03;f=[0,-.5,-5,-5.5,-3.5,-1,-3,-4.5][i]
    org(t,ch,d,'tutti' if i in(0,1,4,5) else 'full',f-3,rel=.3);org(t,[p],d,'ped32',f+3,rel=.3);strg(t,[p+12]+ch[1:]+[ch[-1]+12],d+.1,f-2,att=.10,rel=.5,v=3);brass(t,[p+12]+ch[:3]+[ch[3]],d,f-4,v=3 if i in(0,1,5) else 2,att=.06,rel=.4)
    timp(t,p+(12 if p<33 else 0)+(0 if p!=24 else 0),f-1);boom(t,f+(3 if i==0 else -6),1.)
    for b in range(4):
        for q in range(5):
            m=(M5 if i!=7 else [71,74,76,80,74])[q]+12;tt=t+b*B+q*Q;org(tt,m,.10,'flutes',f-7,rel=.12);spic(tt,m-12,f-4,v=2,pan=-.35);harp(tt,m,f-9,1.5,pan=.35)
for b,m,d in ME:
    t=z+b*B;f=0 if b<8 else -4 if b<16 else -1.5 if b<18 else 1 if b<24 else -1.5;org(t,[m,m+12],d*B-.04,'princ',f-1,rel=.25);strg(t,[m,m+12],d*B+.05,f+3,att=.09,rel=.35,v=2);brass(t,[m-12],d*B,f+1,v=3,att=.05,rel=.35)
    if b in(4,18,20):ev('tpt',t,m,d*B,f-3,'brs',v=3,att=.06,rel=.4)
gong(z,-3,'gong_hit_fff.wav');one('cym',z,'susp_hit_softmall_ff.wav',-4,nrm=1);boom(z,4,.8);one('cym',z+20*B-2.6,'susp_hit_softmall_roll2_cresc.wav',-13,d=2.6,rel=.8,nrm=1)
# ---------------------------------------------------------------- VIII. machines: clockwork, one chord per first move
def clock(t0,beats,pat,bass,f=0,lay=3,acc=True):
    for b in range(beats):
        for q in range(5):
            t=t0+b*B+q*Q;m=pat[q];a=f+(1.5 if q==0 else 0)
            ev('mar',t,m-12,1.2,a-6,'bel',pan=.3);
            if lay>1:org(t,m,.075,'flutes',a-9,rel=.07)
            if lay>2:spic(t,m-24 if m-24>=36 else m-12,a-1,v=2,pan=-.3)
        if bass:org(t0+b*B,bass,.24,'ped',f-5,rel=.12);spic(t0+b*B,bass+12 if bass<28 else bass,f+2,v=3);one('bd',t0+b*B,'bdrum_mp_1.wav',f-9,1.1,nrm=1)
    if acc:boom(t0,f-3);timp(t0,(bass or 33)+(12 if (bass or 33)<36 else 0),f-3)
PA={'Am':[69,72,76,74,71],'F':[69,72,77,76,72],'C':[67,72,76,74,71],'G':[67,71,74,76,74],'Dm':[69,74,77,76,74],'E':[68,71,76,74,71],'Bb':[70,74,77,81,77]}
for i,(c,b) in enumerate((('Am',33),('F',29),('C',24),('G',31))):clock(g(2*i),2,PA[c],b,-1+i*.4)
for i,(c,b,s) in enumerate((('Am',33,[57,64,69]),('F',29,[57,60,65,72]),('Dm',26,[57,62,65,74]),('E',28,[56,59,64,76]))):
    clock(g(8+2*i),2,PA[c],b,-2,acc=i==0);strg(g(8+2*i),s,2*B,-10+i*1.2,att=.25,rel=.4,v=1)
# ---------------------------------------------------------------- IX. the primes ring where they fall
f0=g(16);boom(f0,-3);clock(f0,17,PA['Dm'],None,-9,2,False);org(f0,[26],8*B,'ped',-9,att=.1,rel=.5);org(g(24),[33],4*B,'ped',-9,att=.2,rel=.5);org(g(28),[31],5*B,'ped',-9,att=.2,rel=.5);strg(g(28),[43,50,57,62],5*B,-11,att=.8,rel=.5,sw=[(0,0),(1,3)]);strg(f0,[38,50,57,64],8*B,-15,att=1.,rel=1.,sw=[(0,0),(1,3)]);strg(g(24),[45,52,59,64],4*B,-12,att=.8,rel=.6)
for b in range(17):one('bd',f0+b*B,'bdrum_p_1.wav',-10,1.)
for i,(n,t) in enumerate(T['bells']):
    m=(M5+[x+12 for x in M5]+M5)[i]+12;bell(t,m if m<=108 else m-12,-3,7);bell(t,m-12,-9,7);harp(t,m-12,-2,5);pno(t,m-24,-4,v=9,d=5);org(t,m-12,.3,'flute',-14,rel=.5)
# ---------------------------------------------------------------- X. anything a computer can do
OFF=INS;t0=g(28);boom(t0,-1);gong(t0,-13,'gong_hit_mp.wav')
for k,p,ch,pt in((0,34,[46,53,58,62,65,69],'Bb'),(4,28,[40,52,56,59,62,64],'E')):
    org(t0+k*B,ch,4*B,'soft',-9,att=.4,rel=.5);org(t0+k*B,[p],4*B,'ped',-4,att=.1,rel=.4);brass(t0+k*B,[p+12 if p<34 else p,ch[1],ch[2],ch[4]],4*B,-10,v=1,att=.8,rel=.6,sw=[(0,-3),(.6,3),(1,0)]);strg(t0+k*B,ch,4*B,-9,att=.5,rel=.5,v=1);clock(t0+k*B,4,[m-12 for m in PA[pt]],p if p<34 else 34,-8,3,False)
# ---------------------------------------------------------------- XI. out of the machine: a scale that never stops rising
W=[(33,'Am',[57,60,64,69],4),(35,'G',[55,59,62,67],4),(36,'C',[55,60,64,67],4),(38,'Dm',[57,62,65,69],4),(40,'Am',[57,60,64,69],4),(41,'F',[57,60,65,69],4),(43,'G',[59,62,67,71],3),(44,'E',[59,64,68,74],3)]
t=g(36);k=0;SC=[0,2,3,5,7,8,10]
for i,(p,c,ch,n) in enumerate(W):
    f=-13+i*1.75;q=n*B;reg=['flutes','flutes','soft','soft','princ','princ','full','tutti'][i]
    org(t,ch,q,reg,f+1,att=.12,rel=.35,sw=[(0,0),(1,1.5)]);org(t,[p-12 if p>=36 else p],q,'ped' if i<5 else 'ped32',f+5,att=.05,rel=.3)
    if i>0:strg(t,[p,p+12]+ch+([ch[0]+12,ch[2]+12] if i>1 else []),q+.05,f+1-(7 if i==1 else 3 if i==2 else 0),att=.3,rel=.5,v=1 if i<5 else 3,sw=[(0,0),(1,2)])
    if i>4:brass(t,[p,p+12,ch[0],ch[1],ch[3]],q,f-3,v=2 if i<7 else 3,att=.25,rel=.4,sw=[(0,-2),(1,2)])
    for b in range(n):
        for u in range(5):
            m=PA[c][u]+(12 if i>3 else 0);tt=t+b*B+u*Q;org(tt,m,.10,'flutes' if i<6 else 'princ',f-3,rel=.10)
            if i>2:spic(tt,m-12,f,v=2,pan=-.35)
            if i>4:org(tt+Q/2,m-12,.05,'flutes',f-6,rel=.08);spic(tt+Q/2,m-24,f-2,v=2,pan=.35)
        # Shepard scale: every beat one step up, in all octaves at once, loudest in the middle, so it rises for ever
        s=SC[k%7];
        for o in range(1,8):
            m=9+12*o+s+(0 if k%7 or True else 0);w=-((m-(58+k*.30))/15.)**2*4.3
            if 24<=m<=96 and w>-22:org(t+b*B,m,B*.98,'princ' if i>3 else 'soft',f-1+w,att=.05,rel=.25)
            if 33<=m<=93 and w>-14 and i>1:strg(t+b*B,[m],B,f+1+w,att=.06,rel=.25,v=2)
        k+=1
        if i>2:one('bd',t+b*B,'bdrum_mp_1.wav',f-3,1.,nrm=1)
        if i>5:timp(t+b*B,p if p>38 else p+12,f-4)
    t+=q
boom(g(60),0,.9);gong(g(60),-8,'gong_hit_ff.wav');timp(g(60),43,-2)
zt=g(66);roll(g(63),45,zt-g(63)+.02,-6,[(0,-20),(1,3)]);one('cym',zt-4.2,'susp_hit_softmall_roll4_fff_long.wav',-9,d=4.2,rel=.3,sw=[(0,-26),(.6,-10),(1,2)],nrm=1);one('gong',zt-3.4,'gong_roll_long_ff.wav',-12,d=3.4,rel=.5,sw=[(0,-16),(1,2)],nrm=1)
d=3*B                                                                                        # the giant squares turn
org(zt,[45,52,57,60,64,69,72,76],d,'tutti',0,rel=.18);org(zt,[33],d,'ped32',6,rel=.2);strg(zt,[33,45,57,64,69,72,76,81,84],d,2,att=.06,rel=.25,v=3);brass(zt,[33,45,52,57,60,64,69,72],d,0,v=3,att=.03,rel=.2);boom(zt,5,.8);gong(zt,-3,'gong_hit_fff.wav');timp(zt,45,2);roll(zt,45,d,-5)
for b in range(3):
    for u in range(5):
        for h in(0,12):org(zt+b*B+u*Q,M5[u]+h,.10,'full',-3,rel=.09)
        spic(zt+b*B+u*Q,M5[u],2,v=2)
ze=g(69);boom(ze,4,.8);timp(ze,45,2);org(ze,[33,45,57,69,81],.10,'tutti',1,rel=.12);org(ze,[33],.2,'ped32',5,rel=.2)   # and stop
# ---------------------------------------------------------------- XII. whose move was that?
pno(164.05,69,-3);pno(164.05,45,-15)
if __name__=='__main__':
    print(len(EV),'notes');a,b=(float(x) for x in sys.argv[1:3]) if len(sys.argv)>2 else (0,176+INS)
    X=play([e for e in EV if a-12<=e['t']<=b],176.+INS);ir=cathedral();SEND={'org':-3.5,'str':-5.,'brs':-6.,'pno':-10.,'bel':-6.,'prc':-6.};DRY={'org':-5.,'str':-3.,'brs':-6.,'pno':0,'bel':-1.,'prc':-1.}
    M=np.zeros((int((176.+INS)*SR),2),np.float32)
    for n,x in X.items():
        y=x*10**(DRY[n]/20)+reverb(x,ir)*10**(SEND[n]/20)*.9;wav(f'/work/score/{n}.wav',y);M+=y;tt,l=lufs(y);print(f'{n:4s} peak {np.abs(y).max():.2f} max short-term {l.max():.1f}')
    pk=np.abs(M).max();wav('/work/score/music.wav',M);tt,l=lufs(M);print('peak',pk,'loudness every 4 s:',[(round(a),round(b)) for a,b in zip(tt[::8],l[::8])])
