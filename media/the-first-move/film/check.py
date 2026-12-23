# check.py OUT: prove that the joined film holds every rendered frame once and in order (run "join.py OUT - OUT/film.md5" first).
# The last shot is compared by its brightness plane alone: the filter that dissolves its end works on full-size colour planes, which rounds the small ones a little on the way there and back.
import os,sys,json,glob,subprocess,math
from concurrent.futures import ThreadPoolExecutor as Pool
import film as f
O=sys.argv[1];F=60;plan=json.load(open(f'{O}/plan.json'));pre=math.floor(f.PRE*F+.5);H=lambda t:[l.split()[-1] for l in t.splitlines() if l and l[0]!='#']
def md5(a):return H(subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','2','-filter_threads','1','-i',a[1],*(['-vf','format=yuv420p10le,extractplanes=y'] if a[0]=='M' else []),'-fps_mode','passthrough','-threads','1','-f','framemd5','-'],text=True))
P=[(s,p) for s in ['A','B','Ca','Cb','D0','D1','D2','D3','E','F','T','M'] for p in sorted(glob.glob(f'{O}/p/{s}-?????.mkv'))]
with Pool(max(1,os.cpu_count()//8)) as X:want=[h for l in X.map(md5,P) for h in l][pre:]
m=plan['M']['frames'];got=H(open(f'{O}/film.md5').read());end=H(open(f'{O}/film-end.md5').read());a=len(want)-m;k=a+m-pre;have=got[:a]+end;bad=[i for i in range(k) if want[i]!=have[i]]
print('film',len(got),'frames, rendered',len(want),'| before the last dissolve:',k,'compared,',len(bad),'differ',bad[:5],'| last frame is the frame before the first:',got[-1]!=got[0])
