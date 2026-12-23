# check.py OUT: prove that the joined film holds every rendered frame once and in order (run "join.py OUT - OUT/film.md5" first)
import sys,json,glob,subprocess,math
import film as f
O=sys.argv[1];F=60;plan=json.load(open(f'{O}/plan.json'));H=lambda t:[l.split()[-1] for l in t.splitlines() if l and l[0]!='#'];want=[]
for s in ['A','B','Ca','Cb','D0','D1','D2','D3','E','F','T','M']:
    h=[]
    for p in sorted(glob.glob(f'{O}/p/{s}-?????.mkv')):h+=H(subprocess.check_output(['ffmpeg','-v','error','-i',p,'-fps_mode','passthrough','-f','framemd5','-'],text=True))
    want+=h[math.floor(f.PRE*F+.5):] if s=='A' else h
got=H(open(f'{O}/film.md5').read());fade=math.floor(f.PRE*F+.5);k=len(want)-fade;bad=[i for i in range(k) if want[i]!=got[i]]
print('film',len(got),'frames, rendered',len(want),'| before the last dissolve:',k,'compared,',len(bad),'differ',bad[:5],'| last frame is the frame before the first:',got[-1]!=got[0])
