# narration + score + sound effects -> one master, loudness-controlled
import os,sys,json,numpy as np
sys.path[:0]=['/work/score','/work/film'];os.chdir('/work/film')
from eng import *
import film as f
from scipy.signal import firwin
from scipy.ndimage import maximum_filter1d,uniform_filter1d
LEN=176+f.INS;L=int(LEN*SR);V=f.VO;db=lambda x:10**(x/20);END=f.FIN
P=[('g01',0,4.3,V['g01a']),('g01',4.45,6.5,V['g01b']+4.45),('g01',6.9,9.9,V['g01c']+6.9),('g02',0,4.4,V['g02a']),('g02',4.9,7.85,V['g02b']+4.9),('g02',7.85,11.78,V['g02c']+7.85),('g02',11.78,16.2,V['g02d']+11.78),('g02',16.6,99,V['g02e']+16.6),('g03',0,99,V['g03']),('g04',0,2.4,V['g04']),('g04',2.65,6.75,V['g04']+2.10),('g04',7.5,99,V['g04']+7.5),('g05',0,99,V['g05']),('g06',0,4.4,V['g06a']),('g06',4.85,7.1,V['g06b']),('g06',7.7,99,V['g06c']),('p1',0,1.7,V['p1a']),('p1',3.95,5.75,V['p1b']),('p1',7.80,8.72,V['p1c']),('p1',9.02,10.4,V['p1c']+.925),('p1',11.76,14.2,V['p1d']),('p1',15.08,16.72,V['p1e']),('p1',17.12,99,V['p1e']+1.72),('g08',0,4.6,V['g08a']),('g08',5.3,8.6,V['g08b']),('g08',9.6,99,V['g08c']),('g09',0,99,V['g09']),('g10',0,2.6,V['g10a']),('g10',3.65,99,V['g10b'])]
B_=json.load(open('/work/score/best.json'))
def bq(x,f0,g,q=.8):   # one peaking band
    from scipy.signal import lfilter
    A=10**(g/40);w=2*np.pi*f0/SR;a=np.sin(w)/2/q;b=[1+a*A,-2*np.cos(w),1-a*A];c=[1+a/A,-2*np.cos(w),1-a/A];return lfilter(np.array(b)/c[0],np.array(c)/c[0],x,axis=0)
def smooth(e,up,dn):   # fast down, slow back, on a 1 ms grid
    o=np.empty_like(e);y=e[0];a,b=np.exp(-1/(up*1000)),np.exp(-1/(dn*1000))
    for i,v in enumerate(e):y=v+(y-v)*(a if v<y else b);o[i]=y
    return o
def comp(x,th,ratio,up=.004,dn=.12):
    n=len(x)//48;l=20*np.log10(np.sqrt((x[:n*48].mean(1).reshape(n,48)**2).mean(1))+1e-7);l=uniform_filter1d(l,9);g=-np.maximum(0,l-th)*(1-1/ratio);g=smooth(g,up,dn);return x*db(np.interp(np.arange(len(x)),np.arange(n)*48+24,g))[:,None]
vo=np.zeros((L,2),np.float32);act=np.zeros(L//48+1)
for n,a,b,t in P:
    x=rd('/work/vo/'+B_[n]);x=x[int(a*SR):int(min(b*SR,len(x)))].copy();k=int(.02*SR);x[:k]*=np.linspace(0,1,k)[:,None];x[-k:]*=np.linspace(1,0,k)[:,None]
    x=sosfilt(butter(2,72,'high',fs=SR,output='sos'),x,axis=0);x=bq(x,220,-1.2);x=bq(x,3600,2.);x=bq(x,9500,1.5,.6)
    q=np.sqrt((x.mean(1)[:len(x)//480*480].reshape(-1,480)**2).mean(1));s=q[q>q.max()*.12];x=x*(.085/np.sqrt((s**2).mean()));x=comp(x,-24,2.6)
    # sibilance
    h=sosfilt(butter(2,5200,'high',fs=SR,output='sos'),x,axis=0);x=x-h+comp(h,-36,3.,.002,.05)
    loud=t>83 and t<157+f.INS;x=x*db(5.2 if loud else 4.2 if 55<t<61 else 0.);i=int(t*SR);vo[i:i+len(x)]+=x
    m=len(x)//48;l=np.sqrt((x[:m*48].mean(1).reshape(m,48)**2).mean(1));act[i//48:i//48+m]=np.maximum(act[i//48:i//48+m],np.clip(l/.03,0,1))
ir=cathedral();er=ir.copy();er=er[:int(1.6*SR)]*np.linspace(1,0,int(1.6*SR))[:,None];hp=sosfilt(butter(2,250,'high',fs=SR,output='sos'),vo,axis=0);vo_=vo+reverb(hp,er)*db(-17.)+reverb(hp,ir)*db(-23)
# duck: only the band the voice lives in gives way, and it comes back between phrases
d=maximum_filter1d(act,340);d=uniform_filter1d(d,200);D=np.interp(np.arange(L),np.arange(len(d))*48,d)[:,None]
mus=rd('/work/score/music.wav')[:L]*db(-6.5);sf=rd('/work/score/sfx.wav')[:L]*db(-7.);mus=np.pad(mus,((0,L-len(mus)),(0,0)));sf=np.pad(sf,((0,L-len(sf)),(0,0)))
t=np.arange(L)/SR;hot=np.interp(t,[82,85,107,109,133,140,150,157],[.35,1,1,.8,.6,.8,1,1])[:,None]
def split(x):
    h=firwin(4801,[260,4200],pass_zero=False,fs=SR);m=np.stack([oaconvolve(x[:,c],h)[2400:2400+len(x)] for c in(0,1)],1);return m,x-m
mm,mr=split(mus);sm,sr_=split(sf);W=butter(2,[300,4000],'band',fs=SR,output='sos')
def lev(x,w):   # level on a 1 ms grid
    y=sosfilt(W,x,axis=0);n=len(y)//48;return 10*np.log10(uniform_filter1d((y[:n*48].reshape(n,48,2)**2).mean((1,2)),w)+1e-9)
lv=lev(vo_,60);lv=maximum_filter1d(lv,380);lb=lev((mm+sm)*db(np.interp(t,[43,45.5,52,57.5,61.0,61.3,63.5],[0,6.5,6.,1.5,1.5,3,0])[:,None]),400);k=min(len(d),len(lv));need=np.clip(9.5-(lv[:k]-lb[:k]),0,12.5)*np.clip(d[:k]*1.15,0,1);need=np.maximum(need,3.*d[:k])
for a_ in(61.12,):need[int(a_*1000):int((a_+1.6)*1000)]=0   # the great hit is never ducked
need=maximum_filter1d(need,260);need=-smooth(-need,.08,.42);need=uniform_filter1d(need,120);N=np.interp(np.arange(L),np.arange(k)*48,need)[:,None]   # just enough room for the words, in their own band
au=np.interp(t,[43,45.5,52,57.5,61.0,61.3,63.5],[0,6.5,6.,1.5,1.5,3,0])[:,None];mm,mr,sm,sr_=mm*db(au),mr*db(au),sm*db(au),sr_*db(au)
bed=(mm+sm)*db(-N)+(mr+sr_)*db(-.38*N);print('deepest duck %.1f dB'%need.max())
bed=comp(bed,-15,1.7,.02,.35);mixd=vo_*db(1.2)+bed
# loop: the last seconds hand over to the pre-roll, so the end can run into the start
n=int((END+2.0)*SR);mixd=mixd[:n]
def limit(x,ceil=db(-1.2),look=.004,rel=.16):
    p=np.abs(x).max(1);k=int(look*SR);p=maximum_filter1d(p,2*k+1);g=np.minimum(1,ceil/(p+1e-9));G=g[::48];o=np.empty_like(G);y=1.;a=np.exp(-1/(rel*1000))
    for i,v in enumerate(G):y=v if v<y else v+(y-v)*a;o[i]=y
    o=np.minimum(np.interp(np.arange(len(x)),np.arange(len(o))*48,o),1);o=np.minimum(uniform_filter1d(o,k),g+0);global GR;GR=o;return x*o[:,None]
def integrated(x):   # gated loudness
    _,l=lufs(x,.4,.1);l=l[l>-70];p=10**(l/10);l=l[l>10*np.log10(p.mean())-10];return 10*np.log10((10**(l/10)).mean())
i0=integrated(mixd);mixd=mixd*db(-15.5-i0);out=limit(mixd);print('integrated before',round(i0,1),'after',round(integrated(out),1),'peak',np.abs(out).max(),'gain reduction',round(20*np.log10(np.abs(mixd).max()/np.abs(out).max()),1))
e=20*np.log10(GR[::480]+1e-9);print('limiter: over 1 dB for %.1f s, over 3 dB for %.1f s, over 6 dB for %.2f s; worst at'%tuple((e<-q).mean()*len(GR)/SR for q in(1,3,6)),[round(float(q)/100,1) for q in np.argsort(e)[:200:40]]);n0=int(round(f.START*SR));o=out[n0:].copy();k=int(.05*SR);o[:k]*=np.linspace(0,1,k)[:,None]**2;wav('/work/score/mix.wav',o);wav('/work/score/vo.wav',vo_[n0:])   # the files start where the film starts;tt,l=lufs(out);print('every 4 s',[(round(a),round(b)) for a,b in zip(tt[::8],l[::8])])
g_=db(-15.5-i0)
for n,a,b,t0 in P:   # how far does each line stand above what is under it, in the speech band?
    i,j=int((t0+.2)*SR),int((t0+min(b-a,6)-.3)*SR);w=butter(2,[300,4000],'band',fs=SR,output='sos');v=sosfilt(w,vo_[i:j],axis=0);q=np.abs(v).max(1);k=maximum_filter1d(q,4800)>.02;u=sosfilt(w,bed[i:j],axis=0);print(n,f'{t0:.1f}','voice over bed %.1f dB'%(10*np.log10((v[k]**2).mean()/(u[k]**2).mean())),end=' | ')
