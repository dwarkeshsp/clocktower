# farm.py OUT [SHOT,SHOT,...] [frames per piece]: render the shots of OUT/plan.json in short pieces, one per GPU at a time.
# Finished pieces are kept in OUT/p, so running it again carries on where it stopped.
import json,os,sys,subprocess,threading,time
O=sys.argv[1];plan=json.load(open(f'{O}/plan.json'));want=sys.argv[2].split(',') if len(sys.argv)>2 and sys.argv[2]!='all' else list(plan);C=int(sys.argv[3]) if len(sys.argv)>3 else 60
FPS=os.environ.get('FPS','60');PER=int(os.environ.get('PER','1'))
SEC=dict(A=3.4,B=5.5,Ca=19,Cb=15,D0=7.5,D1=5.6,D2=8.4,D3=7.2,E=7.3,F=21,T=8,M=7)   # rough seconds a frame, only used to start the slow pieces first
ENC='-vf scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int -c:v libx264 -preset faster -crf 6 -threads 12 -pix_fmt yuv420p10le -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv'
os.makedirs(f'{O}/p',exist_ok=True);L=threading.Lock();log=open(f'{O}/farm.log','a',buffering=1)
def say(*a):log.write(time.strftime('%H:%M:%S ')+' '.join(map(str,a))+'\n')
jobs=[]
for n in want:
    k=plan[n]['frames']
    for a in range(0,k,C):
        b=min(a+C,k)-1
        if not os.path.exists(f'{O}/p/{n}-{a:05d}.mkv'):jobs.append((SEC.get(n,10)*(b-a+1),n,a,b))
jobs.sort(reverse=True);total=sum(j[0] for j in jobs);left=[total];t0=time.time();tries={};bad=[]
gpus=[l.split(':')[0].split()[1] for l in subprocess.check_output(['nvidia-smi','-L'],text=True).splitlines() if l.startswith('GPU')]
say(len(jobs),'pieces on',len(gpus),'GPUs, about',round(total/len(gpus)/60),'min')
def work(g):
    while True:
        with L:
            if not jobs:return
            c,n,a,b=jobs.pop(0)
        t=time.time();tmp=f'{O}/p/{n}-{a:05d}.tmp.mkv';lg=f'{O}/p/{n}-{a:05d}.log'
        env=dict(os.environ,CUDA_VISIBLE_DEVICES=g,FPS=FPS,ENC=ENC);n=='M' and env.update(LIVE='1')
        r=subprocess.call(['./film',plan[n]['scene'],f'{O}/{n}.txt',tmp,str(a),str(b),'1'],env=env,stdout=subprocess.DEVNULL,stderr=open(lg,'w'))
        ok=r==0 and f'{b-a+1} frames in' in open(lg).read() and 'oidn:' not in open(lg).read()
        with L:
            if ok:
                os.rename(tmp,f'{O}/p/{n}-{a:05d}.mkv');left[0]-=c;d=time.time()-t0;f=1-left[0]/total
                say(n,a,b,f'gpu {g} {(time.time()-t)/(b-a+1):.2f} s/frame | {100*f:.1f}% | {d/60:.0f} min gone, about {d/60*(1-f)/max(f,1e-3):.0f} left')
            else:
                k=tries[(n,a)]=tries.get((n,a),0)+1;say('FAILED',n,a,b,'gpu',g,'code',r,'try',k,open(lg).read()[-200:].replace('\n',' | '))
                if k<3:jobs.append((c,n,a,b))
                else:bad.append((n,a))
T=[threading.Thread(target=work,args=(g,)) for g in gpus for _ in range(PER)];[t.start() for t in T];[t.join() for t in T];say('ALL DONE' if not bad else f'MISSING {bad}')
