# scan.py VIDEO: list frames that jump out from their neighbours, near-black stretches, and compare the last frame with the first
import sys,subprocess,numpy as np
v=sys.argv[1];W,H=160,90
p=subprocess.Popen(['ffmpeg','-v','error','-i',v,'-vf',f'scale={W}:{H}:flags=area','-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE);a=np.frombuffer(p.stdout.read(),np.uint8).reshape(-1,H,W,3).astype(np.float32);n=len(a);print(n,'frames')
d=np.abs(a[1:]-a[:-1]).mean((1,2,3));m=a.mean((1,2,3))
base=np.array([np.median(d[max(0,i-9):i+10]) for i in range(len(d))]);r=d/(base+.15)
o=[i for i in np.argsort(-r) if r[i]>2.6 and d[i]>.9];o.sort()
for i in o:print(f'{(i+1)/60:8.3f}s frame {i+1}: change {d[i]:.2f}, usual {base[i]:.2f}')
b=np.where(m<1.2)[0]
if len(b):
    s=b[0];q=b[0]
    for x in list(b[1:])+[10**9]:
        if x!=q+1:print(f'near black {s/60:.2f}-{q/60:.2f}s');s=x
        q=x
print('last vs first',np.abs(a[-1]-a[0]).mean().round(3),'usual step there',d[:5].mean().round(3),d[-5:].mean().round(3));np.save(v+'.npy',np.stack([d,m[1:]]))
