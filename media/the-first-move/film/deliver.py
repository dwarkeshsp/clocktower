# deliver.py OUT SOUND [name ...]: everything people get, from a finished farm render.
# The joined film (OUT/mezz.mov) is encoded in 5-second blocks, many at once, then the blocks are put back together, given their sound and checked
# frame by frame against the joined film. "deliver.py OUT - early 20" starts on the blocks that are ready while the farm is still rendering.
# Results go to OUT/give: the MP4s to keep, web/film for the page's player, web/img for its stills.
import sys,os,json,re,subprocess,time,math,shlex
from concurrent.futures import ThreadPoolExecutor as Pool
O,SND=sys.argv[1:3];ONLY=sys.argv[3:];G=f'{O}/give';F=60;CPU=os.cpu_count();LIMIT=float(os.environ.get('LIMIT','1200'))
TAG='-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv'
def sh(*a,quiet=False,limit=None):                                            # a step that hangs is stopped and tried again
    for k in range(3):
        try:
            if not subprocess.run([str(x) for x in a],stderr=subprocess.DEVNULL if quiet else None,timeout=limit).returncode:return
        except subprocess.TimeoutExpired:pass
        print('again:',' '.join(map(str,a))[:260],flush=True)
    raise RuntimeError('failed: '+' '.join(map(str,a))[:300])
def out(*a):return subprocess.check_output([str(x) for x in a],text=True)
X265=lambda crf,mbr,pre='slow':f'-c:v libx265 -preset {pre} -crf {crf} -pix_fmt yuv420p10le -tag:v hvc1 -x265-params log-level=1:keyint=300:min-keyint=300:scenecut=0:open-gop=0:aq-mode=3:rc-lookahead=60:pools=%T:frame-threads=2:hdr10=0:vbv-maxrate={mbr}:vbv-bufsize={2*mbr}'
X264=lambda crf,lv,pre='slower':f'-c:v libx264 -preset {pre} -crf {crf} -pix_fmt yuv420p -profile:v high -level {lv} -g 300 -keyint_min 300 -sc_threshold 0 -aq-mode 3 -threads %T'
HDR=lambda crf,mbr:X265(crf,mbr).replace('hdr10=0','hdr10=1:hdr10-opt=1:repeat-headers=1:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50):max-cll=1000,300')
AV1=lambda crf:f'-c:v libsvtav1 -preset 4 -crf {crf} -g 300 -pix_fmt yuv420p10le -flags +cgop -svtav1-params tune=0:scd=0:lp=%T:film-grain=0'
# name: width, encoder, sound, what it is, [page: size name, type, video type]
JOBS=dict(
 master=(3840,X265(19,60000),'aac 320k','file'),
 hd=(1920,X264(18.5,4.2),'aac 320k','file'),
 hdrfile=(3840,HDR(18,60000),'aac 320k','file'),                                # the hdr ones need BRIGHT, the same film rendered small with GAIN=1, and hdr.c
 hdr=(3840,HDR(22.5,20000),'aac 256k','page','4K HDR','hvc1.2.4.L153.B0','mp4a.40.2'),
 hevc=(3840,X265(24.5,18000),'aac 256k','page','4K','hvc1.2.4.L153.B0','mp4a.40.2'),
 av1=(3840,AV1(33),'opus 192k','page','4K','av01.0.13M.10','opus'),
 hdrq=(2560,HDR(21.5,12000),'aac 256k','page','1440p HDR','hvc1.2.4.L150.B0','mp4a.40.2'),
 q=(2560,X264(22,5.1),'aac 256k','page','1440p','avc1.640033','mp4a.40.2'),
 s=(1280,X264(23,3.2),'aac 192k','page','720p','avc1.640020','mp4a.40.2'))
MOST=dict(hd=40000,q=16000,s=5500,av1=24000)                                   # kbit/s in any one block. The encoders' own limits are not used: x264's (-maxrate) starves the last frames of a short block, and SVT-AV1's (mbr) smears single frames
BRIGHT=os.environ.get('BRIGHT','gain');RAW='-f rawvideo -pix_fmt yuv420p10le'
count=lambda p:int(out('ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=nb_read_packets','-of','csv=p=0',p).strip().strip(','))
shape=lambda p:[int(x) for x in re.findall(r'\d+',out('ffprobe','-v','error','-select_streams','v','-show_entries','stream=width,height','-of','csv=p=0',p))]
def lift(f,w,enc,n,A,a,B,b):                                                  # n frames in HDR: the normal picture (size A, from command a) and how bright it really was (B, b), through hdr.c, into the encoder
    t='-color_range tv -colorspace bt2020nc -color_primaries bt2020 -color_trc smpte2084'
    sh('nice','-n',12,'bash','-c',f"set -o pipefail; OMP_NUM_THREADS=4 ./hdr {A[0]} {A[1]} {B[0]} {B[1]} <({a}) <({b}) 2>{f}.txt | ffmpeg -v error -y {RAW} -s {A[0]}x{A[1]} -r 60 {t} -i - -vf scale={w}:-2:flags=lanczos+accurate_rnd+full_chroma_int -fps_mode passthrough {' '.join(shlex.quote(x) for x in enc.split())} {t} -video_track_timescale 60000 {f}.tmp.mp4 && [ $(ffprobe -v error -count_packets -select_streams v -show_entries stream=nb_read_packets -of csv=p=0 {f}.tmp.mp4 | tr -d ,) = {n} ]",limit=LIMIT);os.rename(f+'.tmp.mp4',f)
def coded(A,name,enc,f,n):                                                    # one block of n frames at a steady quality. Where that takes more than MOST, two passes share that much out evenly, or, in AV1, which has no second pass here, the quality steps down until it fits
    t=f+'.tmp.mp4';go=lambda e,*o:sh('nice','-n',12,'ffmpeg','-nostdin','-v','error','-y',*A,'-frames:v',n,'-fps_mode','passthrough',*e.split(),*TAG.split(),'-video_track_timescale','60000',*o,quiet='svtav1' in e,limit=LIMIT);go(enc,t)
    over=lambda:name in MOST and os.path.getsize(t)*8/(n/F)>MOST[name]*1000
    if 'svtav1' in enc:
        for c in (38,44,48,52,56):
            if over():go(re.sub(r'-crf \S+',f'-crf {c}',enc),t)
    elif over():
        e=re.sub(r'-crf \S+',f'-b:v {MOST[name]}k -passlogfile {f}',enc);go(e+' -pass 1','-f','mp4','/dev/null');go(e+' -pass 2',t)
        for x in ('','.mbtree'):os.path.exists(f'{f}-0.log{x}') and os.remove(f'{f}-0.log{x}')
    os.rename(t,f)
def ready():
    os.makedirs(G,exist_ok=True)
    if any('hdr' in n for n in TODO) and not os.path.exists(f'{BRIGHT}/mezz.mov'):sh('python3','join.py',BRIGHT,SND,f'{BRIGHT}/mezz.tmp.mov',*'-c:v libx264 -preset veryfast -crf 3 -g 60 -pix_fmt yuv420p10le'.split(),'-video_track_timescale','60000','-c:a','pcm_s24le');os.rename(f'{BRIGHT}/mezz.tmp.mov',f'{BRIGHT}/mezz.mov')
    if not os.path.exists(f'{O}/mezz.mov'):sh('python3','join.py',O,SND,f'{O}/mezz.tmp.mov',*'-c:v libx264 -preset veryfast -crf 8 -g 60 -pix_fmt yuv420p10le'.split(),*TAG.split(),'-video_track_timescale','60000','-c:a','pcm_s24le');os.rename(f'{O}/mezz.tmp.mov',f'{O}/mezz.mov')
    w,h,n=re.findall(r'\d+',out('ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=width,height,nb_read_packets','-of','csv=p=0',f'{O}/mezz.mov'));return int(w),int(h),int(n)
def early(names,workers):                                                     # blocks as soon as their frames exist, straight from the farm's pieces (the end needs its dissolve, so it waits for the joined film)
    import glob,threading
    plan=json.load(open(f'{O}/plan.json'));N=max(p['first']+p['frames'] for p in plan.values());last=N-plan['A']['first']*-1;W=min(3840,int(out('ffprobe','-v','error','-select_streams','v','-show_entries','stream=width','-of','csv=p=0',glob.glob(f'{O}/p/*.mkv')[0]).strip().strip(',')))
    todo=[(i,n) for i in range(last//300) for n in names];L=threading.Lock()
    def need(i,O=O):
        o=[];n=i*300;P={s:sorted(int(p[-9:-4]) for p in glob.glob(f'{O}/p/{s}-?????.mkv')) for s in plan}
        while n<i*300+300:
            s,p=next((s,p) for s,p in plan.items() if p['first']<=n<p['first']+p['frames']);k=n-p['first'];a=[x for x in P[s] if x<=k]
            if not a:return None
            a=a[-1];z=count(f'{O}/p/{s}-{a:05d}.mkv')
            if k>=a+z:return None
            m=min(a+z-k,i*300+300-n);o.append((f'{O}/p/{s}-{a:05d}.mkv',k-a,k-a+m));n+=m
        return o
    row=lambda q:''.join(f'[{k}:v]trim=start_frame={a}:end_frame={b},settb=1/60,setpts=N[p{k}];' for k,(_,a,b) in enumerate(q))+''.join(f'[p{k}]' for k in range(len(q)))+f'concat=n={len(q)}:v=1:a=0,settb=1/60,setpts=N,format=yuv420p10le'
    raw=lambda q:'ffmpeg -nostdin -v error '+' '.join(f'-threads 2 -r 60 -i {p}' for p,_,_ in q)+f" -an -filter_complex '{row(q)}[v]' -map '[v]' -frames:v 300 -fps_mode passthrough {RAW} -"
    def work():
        while True:
            with L:
                pick=None
                for i,name in sorted(todo):
                    q=need(i);u=q and 'hdr' in name and need(i,BRIGHT)
                    if q and (u or 'hdr' not in name):pick=(i,name);todo.remove(pick);break
                if not pick and (not todo or os.path.exists(f'{O}/stop')):return
            if not pick:time.sleep(20);continue
            i,name=pick;w,enc,*_=JOBS[name];w=round(w*W/3840/2)*2;d=f'{G}/{name}.parts';os.makedirs(d,exist_ok=True);f=f'{d}/{i:03d}.mp4'
            if os.path.exists(f):continue
            say=lambda:print(time.strftime('%H:%M:%S'),name,i,f'{os.path.getsize(f)*8/5e6:.1f} Mbps',flush=True)
            if u:lift(f,w,enc.replace('%T','8'),300,shape(q[0][0]),raw(q),shape(u[0][0]),raw(u));say();continue
            g=row(q)+f',scale={w}:-2:flags=lanczos+accurate_rnd+full_chroma_int[v]'
            coded([*sum((['-threads','2','-r','60','-i',p] for p,_,_ in q),[]),'-an','-filter_complex',g,'-map','[v]'],name,enc.replace('%T','8' if w>2000 else '6'),f,300);say()
    T=[threading.Thread(target=work) for _ in range(workers)];[t.start() for t in T];[t.join() for t in T];print('early blocks finished',flush=True)
if ONLY[:1]==['early']:early(ONLY[2:] or [n for n in JOBS if 'hdr' not in n],int(ONLY[1]));sys.exit()
TODO=[n for n in (ONLY or JOBS) if n in JOBS]
W0,H0,N=ready();K=W0/3840;B=math.ceil(N/300)
def bright(i,f,w,enc):                                                        # one HDR block, from the two joined films
    n=min(300,N-i*300);src=lambda m:f"ffmpeg -nostdin -v error {f'-ss {i*5-.004:.4f}' if i else ''} -threads 4 -i {m}/mezz.mov -an -frames:v {n} -fps_mode passthrough {RAW} -"
    lift(f,w,enc,n,(W0,H0),src(O),shape(f'{BRIGHT}/mezz.mov'),src(BRIGHT))
def tool(name):                                                               # the encoded picture, whole, without sound
    w,enc,*_=JOBS[name];w=round(w*K/2)*2;d=f'{G}/{name}.parts';os.makedirs(d,exist_ok=True);T=8 if w>2000 else 6;P=max(1,CPU*2//T//max(1,len(TODO)) if len(TODO)>1 else CPU//T);t0=time.time()
    def one(i):
        f=f'{d}/{i:03d}.mp4'
        if not os.path.exists(f) and 'hdr' in name:bright(i,f,w,enc.replace('%T',str(T)))
        if not os.path.exists(f):
            coded([*(['-ss',f'{i*5-.004:.4f}'] if i else []),'-threads',4,'-i',f'{O}/mezz.mov','-an','-vf',f'scale={w}:-2:flags=lanczos+accurate_rnd+full_chroma_int'],name,enc.replace('%T',str(T)),f,min(300,N-i*300))
    with Pool(P) as p:list(p.map(one,range(B)))
    open(f'{d}/l','w').write(''.join(f"file '{i:03d}.mp4'\n" for i in range(B)));v=f'{G}/{name}.v.mp4'
    sh('ffmpeg','-nostdin','-v','error','-y','-f','concat','-safe',0,'-i',f'{d}/l','-c','copy',*(['-tag:v','hvc1'] if 'x265' in enc else []),'-video_track_timescale','60000',v)
    return v,w,time.time()-t0
def same(a,w):                                                                # every frame against the joined film: it must match its own frame better than the one before or after
    T='settb=1/60,setpts=N,scale=640:360:flags=area,format=yuv420p10le';one=',trim=start_frame=1,settb=1/60,setpts=N';U=T
    if 'hdr' in os.path.basename(a):p='pow((clip(val,65,940)-64)/876,1/78.84375)';U+=f",lutyuv=y='64+876*pow(min(1,10000/203*pow(max({p}-.8359375,0)/(18.8515625-18.6875*{p}),1/.1593017578125)),1/2.2)'"
    subprocess.run(['ffmpeg','-nostdin','-v','error','-i',a,'-i',f'{O}/mezz.mov','-lavfi',f'[0:v]{U},split=3[a][a1][a2];[1:v]{T},split=3[b][b1][b2];[a][b]psnr=stats_file={a}.0:shortest=1,nullsink;[b1]null{one}[c1];[a1][c1]psnr=stats_file={a}.1:shortest=1,nullsink;[a2]null{one}[c2];[c2][b2]psnr=stats_file={a}.2:shortest=1','-f','null','-'],check=True)
    P=[[float(x) if x!='inf' else 99. for x in re.findall(r'psnr_y:(\S+)',open(f'{a}.{k}').read())] for k in range(3)];p,nx,pv=P;n=count(a)
    off=[i for i in range(len(p)) if (i<len(nx) and nx[i]>p[i]+.3) or (i and pv[i-1]>p[i]+.3)]
    return f'{n} of {N} frames, {len(off)} out of place {off[:4]}, closeness to the original: average {sum(p)/len(p):.1f} dB, worst {min(p):.1f} dB at frame {p.index(min(p))}'+('' if n==N and len(p)==N and not off else '   <-- LOOK')
def pack(name):
    w,enc,snd,kind,*page=JOBS[name];v,w,sec=tool(name);c,br=snd.split();A=['-c:a',dict(aac='aac',opus='libopus')[c],'-b:a',br,'-ar',48000];mb=lambda f:os.path.getsize(f)/1e6;txt=''
    if kind=='file':
        f=f'{G}/the-first-move-{dict(master="4k",hd="1080p",hdrfile="4k-hdr")[name]}.mp4';sh('ffmpeg','-nostdin','-v','error','-y','-i',v,'-i',f'{O}/mezz.mov','-map','0:v','-map','1:a','-c:v','copy',*A,'-movflags','+faststart','-metadata','title=The first move',*(['-tag:v','hvc1'] if 'x265' in enc else []),'-video_track_timescale','60000',f);txt=f'{mb(f):.0f} MB, {mb(f)*8/(N/F):.1f} Mbps'
    else:
        f=v;d=f'{G}/{name}.web';o=f'{G}/web/film';sh('rm','-rf',d);os.makedirs(d);os.makedirs(o,exist_ok=True)
        sh('ffmpeg','-nostdin','-v','error','-y','-i',v,'-i',f'{O}/mezz.mov','-map','0:v','-map','1:a','-c:v','copy',*(['-tag:v','hvc1'] if 'x265' in enc else []),*A,*'-f hls -hls_time 5 -hls_list_size 0 -hls_flags independent_segments -hls_segment_type fmp4 -hls_fmp4_init_filename init.mp4'.split(),'-hls_segment_filename',f'{d}/%02d.m4s',f'{d}/x.m3u8')
        L=[float(x) for x in re.findall(r'#EXTINF:([\d.]+)',open(f'{d}/x.m3u8').read())];t=0;st=[];sz=0;init=open(f'{d}/init.mp4','rb').read()
        for i,x in enumerate(L):q=f'{o}/{name}-{i:02d}.mp4';open(q,'wb').write(init+open(f'{d}/{i:02d}.m4s','rb').read());st.append(round(t,3));t+=x;sz=max(sz,mb(q));
        tot=sum(mb(f'{o}/{name}-{i:02d}.mp4') for i in range(len(L)));e=dict(id=name,name=page[0],hdr='hdr' in name,w=w,h=round(w*H0/W0/2)*2,rate=round(tot*8e6/t),type=f'video/mp4; codecs="{page[1]}, {page[2]}"',video=f'video/mp4; codecs="{page[1]}"',parts=st);json.dump(e,open(f'{G}/{name}.json','w'))
        txt=f'{len(L)} parts, {tot:.0f} MB, {tot*8/t:.1f} Mbps, biggest part {sz:.1f} MB'+('' if [round(x,2) for x in st]==[5.*i for i in range(B)] and sz<32 else '   <-- LOOK')
    print(f'{name}: {w} wide, {txt} | {same(f,w)} | {sec:.0f} s',flush=True)
STILLS=dict(hero=85.,five=50.,lookup=71.6,city=97.,ships=105.8,gun=112.5,primes=116.5,machine=129.3,meta=147.6)   # seconds; the hero is the first picture of the loop, so the loop can start behind it unseen
def more():                                                                   # one small file for players that cannot stream, the page's silent loop, and its stills
    o=f'{G}/web/film';os.makedirs(o,exist_ok=True);os.makedirs(f'{G}/web/img',exist_ok=True);m=f'{O}/mezz.mov';D=N/F;q=round(960*K/2)*2 if K<.25 else 960
    v=int((29.6e6*8/D-131000)/1000);c=f'-vf tmix=frames=2,select=mod(n\\,2),setpts=N/30/TB,scale={q}:-2:flags=lanczos+accurate_rnd,format=yuv420p -r 30 -c:v libx264 -preset veryslow -profile:v high -b:v {v}k -maxrate {3*v}k -bufsize {6*v}k -g 150 -threads 24'.split()
    for k in (1,2):sh('ffmpeg','-nostdin','-v','error','-y','-i',m,*c,*TAG.split(),'-pass',k,'-passlogfile',f'{G}/small',*(['-an','-f','null','-'] if k==1 else ['-c:a','aac','-b:a','128k','-ar',48000,'-movflags','+faststart',f'{o}/small.mp4']))
    a,b,x=84,93,1.;w=min(1600,W0)
    # the loop runs from a+x to b; its last x seconds dissolve into the seconds before its first picture
    f=f"[0:v]settb=1/{F},setpts=N,split[u][w];[u]trim=start_frame={round(x*F)},setpts=N[l];[w]trim=end_frame={round(x*F)},setpts=N[h];[l][h]xfade=transition=fade:duration={x}:offset={b-a-2*x},scale={w}:-2:flags=lanczos+accurate_rnd,format=yuv420p,setpts=N/{F}/TB[v]"
    sh('ffmpeg','-nostdin','-v','error','-y','-ss',a-.004,'-t',b-a,'-i',m,'-an','-filter_complex',f,'-map','[v]','-r',F,*'-c:v libx264 -preset veryslow -profile:v high -crf 22 -g 120 -threads 24'.split(),*TAG.split(),'-movflags','+faststart',f'{o}/loop.mp4')
    for n,t in STILLS.items():sh('ffmpeg','-nostdin','-v','error','-y','-ss',round(t*F)/F-.004,'-i',m,'-frames:v',1,'-vf',f'scale={w}:-2:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc,format=yuvj420p','-q:v',2.2,f'{G}/web/img/{n}.jpg')
def listing():                                                                # what the page's player can choose from
    o=f'{G}/web/film'
    S=[json.load(open(f'{G}/{k}.json')) for k in JOBS if os.path.exists(f'{G}/{k}.json')];json.dump(dict(length=round(N/F,3),small='film/small.mp4',sizes=S),open(f'{o}/film.json','w'),indent=1)
    dur=lambda p:out('ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=width,height,nb_read_packets,r_frame_rate:format=duration,size','-of','csv=p=0',p).replace('\n',' ');print('small',dur(f'{o}/small.mp4'),'| loop',dur(f'{o}/loop.mp4'),'| sizes',[(k['id'],k['w'],k['h'],round(k['rate']/1e6,1)) for k in S],'| page total',round(sum(os.path.getsize(os.path.join(r,f)) for r,_,q in os.walk(f'{G}/web') for f in q)/1e6),'MB',flush=True)
with Pool(len(TODO) or 1) as p:list(p.map(pack,TODO))
if not ONLY or 'more' in ONLY:more()
listing()
