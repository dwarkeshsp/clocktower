# turn folders of recordings into pitched, trimmed, tuned instruments: bank/<name>.npz
import numpy as np,subprocess,glob,re,os,sys
from concurrent.futures import ProcessPoolExecutor as P
SR=48000;V='/work/smp/vsco/';N={'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
def dec(f): return np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i',f,'-ac','2','-ar',str(SR),'-f','f32le','-'],capture_output=True).stdout,np.float32).reshape(-1,2).copy()
def nm(f):   # note name in a file name, middle C = C3
    m=re.findall(r'(?:^|_)([A-G])(#?)(-?\d)(?=_|v|\.|$)',os.path.basename(f));return None if not m else 24+N[m[-1][0]]+(1 if m[-1][1] else 0)+12*int(m[-1][2])
def hz(m): return 440*2**((m-69)/12)
def tune(x,guess,octs=(0,)):   # measured pitch near a guess: strongest harmonic comb
    a=int(.35*SR);n=min(len(x)-a,1<<17)
    if n<6000:a=0;n=min(len(x),1<<16)
    y=x[a:a+n].mean(1)*np.hanning(n);F=np.abs(np.fft.rfft(y,1<<19));df=SR/(1<<19);best=(-1,guess)
    for o in octs:
        for c in np.arange(-70,71,2):
            m=guess+o+c/100;f=hz(m);s=0
            for h in range(1,9):
                k=int(round(h*f/df))
                if k<len(F)-3: s+=F[k-2:k+3].max()**.5/h**.35
            odd=sum(F[int(round((h+.5)*f/df))]**.5 for h in range(1,5) if (h+.5)*f<SR/2)
            s-=.0*odd
            if s>best[0]:best=(s,m)
    return best[1]
def trim(x,db=-44,pre=.004):
    p=np.abs(x).max(1);k=np.nonzero(p>p.max()*10**(db/20))[0];a=max(0,int(k[0]-pre*SR)) if len(k) else 0;b=k[-1]+1 if len(k) else len(x);return x[a:b]
def one(a):
    name,f,guess,vel,octs,mx=a;x=trim(dec(f))[:int(mx*SR)]
    x=x-x.mean(0);m=tune(x,guess,octs) if guess is not None else 60.
    return name,os.path.basename(f),guess,m,vel,x
J=[]
def add(name,pat,vel=lambda f:int((re.findall(r'v(\d)',os.path.basename(f)) or [1])[-1]),g=nm,octs=(0,),mx=9.):
    for f in sorted(glob.glob(pat)): J.append((name,f,g(f),vel(f),octs,mx))
k=lambda f:int(re.findall(r'_(\d+)(?:_rr1)?\.wav',f)[0])
one_=lambda f:1
add('orgL',V+'Keys/Organ/Loud/*Man3*',one_,lambda f:35+k(f),mx=12.6);add('orgLP',V+'Keys/Organ/Loud/*Pedal*',one_,lambda f:35+k(f),(0,-12),12.6)
add('orgQ',V+'Keys/Organ/Quiet/*Man3*',one_,lambda f:k(f)-86,mx=12.6);add('orgQP',V+'Keys/Organ/Quiet/*Pedal*',one_,lambda f:k(f)-28,(0,-12),12.6)
for n,p in (('vln','Strings/Violin Section/susVib'),('vla','Strings/Viola Section/susvib'),('vc','Strings/Cello Section/susvib'),('cb','Strings/Solo Contrabass/SusVib'),('vlnT','Strings/Violin Section/Trem'),('vlaT','Strings/Viola Section/trem'),('vcT','Strings/Cello Section/trem'),('vlnS','Strings/Violin Section/Spic'),('vlaS','Strings/Viola Section/spic'),('vcS','Strings/Cello Section/spic'),('cbS','Strings/Solo Contrabass/Spic'),('hn','Brass/F Horn/sus'),('tbn','Brass/Tenor Trombone/sus'),('tuba','Brass/Tuba/sus'),('tpt','Brass/Trumpet/sus')): add(n,V+p+'/*.wav',octs=(0,12))
add('harp',V+'Strings/Harp/*.wav',one_,octs=(0,12));add('glock',V+'Percussion/Glock/*.wav',one_,octs=(0,12,24));add('mar',V+'Percussion/Marimba/*.wav',one_,octs=(0,12))
sal=lambda f:12+N[re.match(r'([A-G])(#?)(\d)',os.path.basename(f))[1]]+(1 if '#' in f else 0)+12*int(re.match(r'([A-G])(#?)(\d)',os.path.basename(f))[3])
add('pno','/work/smp/sal/Samples/*.flac',lambda f:int(re.findall(r'v(\d+)\.',f)[0]),sal,mx=14)
z=lambda f:None
add('timp',V+'Percussion/Timpani/*.wav',g=z);add('timpR',V+'Percussion/Timpani/Rolls/*.wav',g=z,mx=14);add('gong',V+'VSCO 1 Percussion/varMetal/Gong/*.wav',one_,z,mx=20);add('bd',V+'VSCO 1 Percussion/drums/bass/*.wav',one_,z);add('cym',V+'VSCO 1 Percussion/varMetal/Cymbals/susp/*.wav',one_,z,mx=14);add('blow',V+'Keys/Organ/Rode_Blower.wav',one_,z,mx=40)
if __name__=='__main__':
    os.makedirs('/work/bank',exist_ok=True);B={}
    with P(64) as p:
        for n,f,g,m,v,x in p.map(one,J,chunksize=2): B.setdefault(n,[]).append((f,g,m,v,x))
    for n,L in B.items():
        off=np.cumsum([0]+[len(x) for *_,x in L]);G=np.array([max(1e-9,np.abs(x).max()) for *_,x in L],np.float32);D=np.concatenate([np.round(x/g*32767).astype(np.int16) for (*_,x),g in zip(L,G)])
        np.savez(f'/work/bank/{n}.npz',m=np.array([l[2] for l in L]),v=np.array([l[3] for l in L]),off=off,gain=G,data=D,name=np.array([l[0] for l in L]))
        e=[round((l[2]-l[1])*100) for l in L if l[1] is not None];r=[(np.sqrt((x[int(.3*SR):int(1.5*SR)]**2).mean())) for *_,x in L]
        print(f'{n:6s} {len(L):3d} files {off[-1]/SR:6.0f}s  midi {min(l[2] for l in L):.1f}-{max(l[2] for l in L):.1f} layers {sorted(set(l[3] for l in L))} cents',e[:40],'rms %.3f-%.3f'%(min(r),max(r)))
