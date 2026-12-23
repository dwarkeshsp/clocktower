# a small sampler: recorded instruments, played exactly where the film says
import numpy as np,os
from concurrent.futures import ProcessPoolExecutor as Pool
from scipy.signal import oaconvolve,butter,sosfilt,sosfiltfilt
SR=48000;BK={};B_='/work/bank/'
FOLD={'vlnT','hn','tbn','vlaS','vcS','vcT','vlaT','vln','vla','vc','cb','cbS','vlnS'}
def load(*names):
    for n in names:
        if n in BK:continue
        z=np.load(B_+n+'.npz');m=z['m'].astype(float).copy();nm=[str(x) for x in z['name']]
        if n in('orgLP',):   # the pedal speaks an octave lower than its key
            k=np.array([int(x.split('_')[-1].split('.')[0]) for x in nm]);m=35.+k-12
        BK[n]=dict(m=m,v=z['v'],off=z['off'],g=z['gain'],D=z['data'],nm=nm)
        if n in FOLD:   # octave slips in the pitch tracker: trust the file name
            import re;N={'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
            for i,f in enumerate(nm):
                q=re.findall(r'(?:^|_)([A-G])(#?)(-?\d)(?=_|v|\.|$)',f)[-1];w=24+N[q[0]]+(q[1]=='#')+12*int(q[2]);d=m[i]-w;m[i]=w+(d-12*round(d/12))
def raw(n,i): b=BK[n];return b['D'][b['off'][i]:b['off'][i+1]].astype(np.float32)*(b['g'][i]/32767)
def zone(n,m,v):
    b=BK[n];L=np.unique(b['v']);v=L[-1] if v is None else L[np.abs(L-v).argmin()]
    c=np.abs(b['m']-m)+1e3*(b['v']!=v);k=np.nonzero(c<c.min()+.3)[0];return int(k[hash((n,round(m*10),v))%len(k)])
def longer(x,need):   # hold a note for as long as the music asks: loop its steady part with aligned crossfades
    if len(x)>=need:return x
    L=len(x);s,e=int(.30*L),int(.90*L);xf=min(int(.45*SR),(e-s)//3);out=[x[:e]];n=e;w=np.linspace(0,1,xf,dtype=np.float32)[:,None];fo=np.clip(np.cos(w*np.pi/2),0,1)**1.2;fi=np.clip(np.sin(w*np.pi/2),0,1)**1.2;seg=x[s:e];mo=seg.mean(1);tail=x[e-xf:e]
    a=tail[:3000].mean(1);c=[float((a*mo[d:d+3000]).sum()) for d in range(0,1600,3)];d=int(np.argmax(c))*3;body=seg[d:]
    while n<need:
        p=out.pop();p=p.copy();p[-xf:]=p[-xf:]*fo+body[:xf]*fi;out+= [p,body[xf:]];n+=len(body)-xf
    return np.concatenate(out)
def interp(x,r,N,st=0.):
    p=st+np.arange(N,dtype=np.float64)*r;i=p.astype(np.int64);f=(p-i).astype(np.float32)[:,None];x=np.concatenate([x[:1],x,x[-1:]*0,x[-1:]*0,x[-1:]*0]);i=np.clip(i,0,len(x)-5)
    a,b,c,d=x[i],x[i+1],x[i+2],x[i+3];return b+.5*f*(c-a+f*(2*a-5*b+4*c-d+f*(3*(b-c)+d-a)))
DEC={'pno','harp','glock','mar','timp','gong','bd','cym','vlnS','vlaS','vcS','cbS'}
def note(e):
    n,m,d=e['n'],e['m'],e['d'];b=BK[n];i=e['zi'] if e.get('zi') is not None else zone(n,m,e.get('v'));r=2**((m-b['m'][i])/12) if e.get('zi') is None else e.get('rate',1.)
    rel=e.get('rel',.2);N=int((d+rel)*SR);x=raw(n,i)
    pk0=np.abs(x[:SR]).max()+1e-9
    if e.get('rev'):x=x[::-1];e['st']=max(0,len(x)/SR-d*r)
    if n in DEC or e.get('one'):
        if not e.get('rev'):N=min(N,int(len(x)/r)-8)
        g=(.30/pk0)**e.get('nrm',.8)
    else:
        q=x[int(.3*SR):int(1.5*SR)];g=(.05/(np.sqrt((q**2).mean())+1e-9))**e.get('nrm',.85);x=longer(x,int(N*r)+int(e.get('st',0)*SR)+16)
    y=interp(x,r,max(N,64),e.get('st',0)*SR)*g*10**(e.get('db',0)/20)
    t=np.arange(len(y))/SR;E=np.ones(len(y),np.float32)
    if e.get('att'):E*=np.sin(np.clip(t/e['att'],0,1)*np.pi/2)**2
    k=t>d
    if k.any():E[k]*=np.cos(np.clip((t[k]-d)/rel,0,1)*np.pi/2)**2
    if e.get('sw'):   # swell: gain in dB along the note
        a=e['sw'];E*=10**(np.interp(t,[q[0]*d for q in a],[q[1] for q in a])/20)
    y=y*E[:,None]
    if e.get('lp'):y=sosfilt(butter(2,e['lp'],'low',fs=SR,output='sos'),y,axis=0)
    if e.get('hp'):y=sosfilt(butter(2,e['hp'],'high',fs=SR,output='sos'),y,axis=0)
    p=e.get('pan',0)
    if p:y=y*np.array([min(1,1-p),min(1,1+p)],np.float32)
    return y.astype(np.float32)
def _part(a):
    L,ev=a;o={}
    for e in ev:
        b=e['bus']
        if b not in o:o[b]=np.zeros((L,2),np.float32)
        s=int(e['t']*SR);y=note(e)
        if s<0:y=y[-s:];s=0
        y=y[:max(0,L-s)];o[b][s:s+len(y)]+=y
    # only the touched span travels back
    r={}
    for b,x in o.items():
        k=np.nonzero(np.abs(x).max(1)>0)[0]
        if len(k):r[b]=(int(k[0]),x[k[0]:k[-1]+1])
    return r
def play(EV,secs,procs=48):
    L=int(secs*SR);EV=sorted(EV,key=lambda e:e['t']);n=max(1,min(len(EV),procs*3));C=[EV[len(EV)*i//n:len(EV)*(i+1)//n] for i in range(n)];o={}
    with Pool(procs) as p:
        for r in p.map(_part,[(L,c) for c in C if c]):
            for b,(s,x) in r.items():
                if b not in o:o[b]=np.zeros((L,2),np.float32)
                o[b][s:s+len(x)]+=x
    return o
def wav(f,x):
    import subprocess;p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','f32le','-ar',str(SR),'-ac','2','-i','-','-c:a','pcm_f32le',f],stdin=subprocess.PIPE);p.communicate(x.astype(np.float32).tobytes())
def rd(f):
    import subprocess;return np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-ac','2','-ar',str(SR),'-f','f32le','-'],capture_output=True).stdout,np.float32).reshape(-1,2).copy()
def cathedral(seed=3,rt=1.,pre=.028):   # real church response for the first moments, a longer stone tail behind it
    R=np.random.default_rng(seed);N=int(10*SR);t=np.arange(N)/SR;o=np.zeros((N,2))
    for f,T in ((45,6.8),(90,7.6),(180,7.2),(355,6.6),(710,5.8),(1400,4.7),(2800,3.3),(5600,2.0),(11200,1.0)):
        w=R.standard_normal((N,2));w[:,1]=w[:,0]*.18+w[:,1]*.98;w=sosfilt(butter(2,[f/2**.5,min(f*2**.5,SR/2*.98)],'band',fs=SR,output='sos'),w,axis=0);w/=np.sqrt((w[:SR]**2).mean());o+=w*np.exp(-6.91*t/(T*rt))[:,None]*{45:.8,90:.9,180:1.,355:1.,710:.95,1400:.8,2800:.55,5600:.32,11200:.16}[f]
    o*=np.clip(t/.09,0,1)[:,None]**1.3
    a=rd('/work/smp/ir/KalvtraskChurchIR/Kalvtrask1Stereo24-48.wav');b=rd('/work/smp/ir/BureaChurchIR/BureaChurchRev1at24-48.wav');k=np.abs(a).max(1).argmax();a=a[k+48:];k=np.abs(b).max(1).argmax();b=b[k+48:]
    e=lambda x:x/np.sqrt((x**2).sum()/2);z=np.zeros((N,2));z[:len(a)]+=e(a)*.62;z[:len(b)]+=e(b)[:N]*.45;z+=e(o)*.85
    p=int(pre*SR);z=np.concatenate([np.zeros((p,2)),z[:-p]]);return (z/np.sqrt((z**2).sum()/2)).astype(np.float32)
def reverb(x,ir): return np.stack([oaconvolve(x[:,c],ir[:,c])[:len(x)] for c in(0,1)],1).astype(np.float32)
def lufs(x,win=3.,hop=.5):   # K-weighted short-term loudness
    b=sosfilt(butter(1,60,'high',fs=SR,output='sos'),x,axis=0);h=sosfilt(butter(1,1600,'high',fs=SR,output='sos'),b,axis=0);y=b+.58*h;p=(y**2).sum(1);c=np.cumsum(np.concatenate([[0],p]));w=int(win*SR);t=np.arange(0,len(x)-w,int(hop*SR));return t/SR+win/2,-.691+10*np.log10((c[t+w]-c[t])/w+1e-12)
