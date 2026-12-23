# deliver.py OUT SOUND [name ...]: everything people get, from a finished farm render.
# The joined film (OUT/mezz.mov) is encoded in 5-second blocks, many at once, then the blocks are put back together, given their sound and checked
# frame by frame against the joined film. Results go to OUT/give: the MP4s to keep, web/film for the page's player, web/img for its stills.
import sys,os,json,re,subprocess,time,math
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
X264=lambda crf,mbr,lv,pre='slower':f'-c:v libx264 -preset {pre} -crf {crf} -maxrate {mbr}k -bufsize {2*mbr}k -pix_fmt yuv420p -profile:v high -level {lv} -g 300 -keyint_min 300 -sc_threshold 0 -aq-mode 3 -threads %T'
AV1=lambda crf,mbr:f'-c:v libsvtav1 -preset 4 -crf {crf} -g 300 -pix_fmt yuv420p10le -flags +cgop -svtav1-params tune=0:scd=0:lp=%T:mbr={mbr}:film-grain=0'
# name: width, encoder, sound, what it is, [page: size name, type, video type]
JOBS=dict(
 master=(3840,X265(17,80000),'aac 320k','file'),
 hd=(1920,X264(17,24000,4.2),'aac 320k','file'),
 hevc=(3840,X265(23,22000),'aac 256k','page','4K','hvc1.2.4.L153.B0','mp4a.40.2'),
 av1=(3840,AV1(32,20000),'opus 192k','page','4K','av01.0.13M.10','opus'),
 q=(2560,X264(20.5,16000,5.1),'aac 256k','page','1440p','avc1.640033','mp4a.40.2'),
 s=(1280,X264(22,4500,3.2),'aac 192k','page','720p','avc1.640020','mp4a.40.2'))
def ready():
    os.makedirs(G,exist_ok=True)
    if not os.path.exists(f'{O}/mezz.mov'):sh('python3','join.py',O,SND,f'{O}/mezz.tmp.mov',*'-c:v libx264 -preset veryfast -crf 8 -g 60 -pix_fmt yuv420p10le'.split(),*TAG.split(),'-video_track_timescale','60000','-c:a','pcm_s24le');os.rename(f'{O}/mezz.tmp.mov',f'{O}/mezz.mov')
    w,h,n=re.findall(r'\d+',out('ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=width,height,nb_read_packets','-of','csv=p=0',f'{O}/mezz.mov'));return int(w),int(h),int(n)
W0,H0,N=ready();K=W0/3840;B=math.ceil(N/300)
def tool(name):                                                               # the encoded picture, whole, without sound
    w,enc,*_=JOBS[name];w=round(w*K/2)*2;d=f'{G}/{name}.parts';os.makedirs(d,exist_ok=True);T=8 if w>2000 else 6;P=max(1,CPU*2//T//max(1,len(TODO)) if len(TODO)>1 else CPU//T);t0=time.time()
    def one(i):
        f=f'{d}/{i:03d}.mp4'
        if not os.path.exists(f):
            sh('ffmpeg','-nostdin','-v','error','-y',*(['-ss',f'{i*5-.004:.4f}'] if i else []),'-threads',4,'-i',f'{O}/mezz.mov','-an','-frames:v',min(300,N-i*300),'-vf',f'scale={w}:-2:flags=lanczos+accurate_rnd+full_chroma_int','-fps_mode','passthrough',*enc.replace('%T',str(T)).split(),*TAG.split(),'-video_track_timescale','60000',f+'.tmp.mp4',quiet='svtav1' in enc,limit=LIMIT);os.rename(f+'.tmp.mp4',f)
    with Pool(P) as p:list(p.map(one,range(B)))
    open(f'{d}/l','w').write(''.join(f"file '{i:03d}.mp4'\n" for i in range(B)));v=f'{G}/{name}.v.mp4'
    sh('ffmpeg','-nostdin','-v','error','-y','-f','concat','-safe',0,'-i',f'{d}/l','-c','copy',*(['-tag:v','hvc1'] if 'x265' in enc else []),'-video_track_timescale','60000',v)
    return v,w,time.time()-t0
def same(a,w):                                                                # every frame against the joined film: it must match its own frame better than the one before or after
    T='settb=1/60,setpts=N,scale=640:360:flags=area,format=yuv420p10le';one=',trim=start_frame=1,settb=1/60,setpts=N'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-i',a,'-i',f'{O}/mezz.mov','-lavfi',f'[0:v]{T},split=3[a][a1][a2];[1:v]{T},split=3[b][b1][b2];[a][b]psnr=stats_file={a}.0:shortest=1,nullsink;[b1]null{one}[c1];[a1][c1]psnr=stats_file={a}.1:shortest=1,nullsink;[a2]null{one}[c2];[c2][b2]psnr=stats_file={a}.2:shortest=1','-f','null','-'],check=True)
    P=[[float(x) if x!='inf' else 99. for x in re.findall(r'psnr_y:(\S+)',open(f'{a}.{k}').read())] for k in range(3)];p,nx,pv=P;n=int(out('ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=nb_read_packets','-of','csv=p=0',a).strip().strip(','))
    off=[i for i in range(len(p)) if (i<len(nx) and nx[i]>p[i]+.3) or (i and pv[i-1]>p[i]+.3)]
    return f'{n} of {N} frames, {len(off)} out of place {off[:4]}, closeness to the original: average {sum(p)/len(p):.1f} dB, worst {min(p):.1f} dB at frame {p.index(min(p))}'+('' if n==N and len(p)==N and not off else '   <-- LOOK')
def pack(name):
    w,enc,snd,kind,*page=JOBS[name];v,w,sec=tool(name);c,br=snd.split();A=['-c:a',dict(aac='aac',opus='libopus')[c],'-b:a',br,'-ar',48000];mb=lambda f:os.path.getsize(f)/1e6;txt=''
    if kind=='file':
        f=f'{G}/the-first-move-{"4k" if name=="master" else "1080p"}.mp4';sh('ffmpeg','-nostdin','-v','error','-y','-i',v,'-i',f'{O}/mezz.mov','-map','0:v','-map','1:a','-c:v','copy',*A,'-movflags','+faststart','-metadata','title=The first move',*(['-tag:v','hvc1'] if 'x265' in enc else []),'-video_track_timescale','60000',f);txt=f'{mb(f):.0f} MB, {mb(f)*8/(N/F):.1f} Mbps'
    else:
        f=v;d=f'{G}/{name}.web';o=f'{G}/web/film';sh('rm','-rf',d);os.makedirs(d);os.makedirs(o,exist_ok=True)
        sh('ffmpeg','-nostdin','-v','error','-y','-i',v,'-i',f'{O}/mezz.mov','-map','0:v','-map','1:a','-c:v','copy',*(['-tag:v','hvc1'] if 'x265' in enc else []),*A,*'-f hls -hls_time 5 -hls_list_size 0 -hls_flags independent_segments -hls_segment_type fmp4 -hls_fmp4_init_filename init.mp4'.split(),'-hls_segment_filename',f'{d}/%02d.m4s',f'{d}/x.m3u8')
        L=[float(x) for x in re.findall(r'#EXTINF:([\d.]+)',open(f'{d}/x.m3u8').read())];t=0;st=[];sz=0;init=open(f'{d}/init.mp4','rb').read()
        for i,x in enumerate(L):q=f'{o}/{name}-{i:02d}.mp4';open(q,'wb').write(init+open(f'{d}/{i:02d}.m4s','rb').read());st.append(round(t,3));t+=x;sz=max(sz,mb(q));
        tot=sum(mb(f'{o}/{name}-{i:02d}.mp4') for i in range(len(L)));e=dict(id=name,name=page[0],w=w,h=round(w*H0/W0/2)*2,rate=round(tot*8e6/t),type=f'video/mp4; codecs="{page[1]}, {page[2]}"',video=f'video/mp4; codecs="{page[1]}"',parts=st);json.dump(e,open(f'{G}/{name}.json','w'))
        txt=f'{len(L)} parts, {tot:.0f} MB, {tot*8/t:.1f} Mbps, biggest part {sz:.1f} MB'+('' if [round(x,2) for x in st]==[5.*i for i in range(B)] and sz<32 else '   <-- LOOK')
    print(f'{name}: {w} wide, {txt} | {same(f,w)} | {sec:.0f} s',flush=True)
STILLS=dict(hero=85.,five=50.,lookup=71.6,city=97.,ships=105.8,gun=112.5,primes=116.5,machine=129.3,meta=147.6)   # seconds; the hero is the first picture of the loop, so the loop can start behind it unseen
def more():                                                                   # one small file for players that cannot stream, the page's silent loop, and its stills
    o=f'{G}/web/film';os.makedirs(o,exist_ok=True);os.makedirs(f'{G}/web/img',exist_ok=True);m=f'{O}/mezz.mov';D=N/F;q=round(960*K/2)*2 if K<.25 else 960
    v=int((32.4e6*8/D-131000)/1000);c=f'-vf tmix=frames=2,select=mod(n\\,2),setpts=N/30/TB,scale={q}:-2:flags=lanczos+accurate_rnd,format=yuv420p -r 30 -c:v libx264 -preset veryslow -profile:v high -b:v {v}k -maxrate {3*v}k -bufsize {6*v}k -g 150 -threads 24'.split()
    for k in (1,2):sh('ffmpeg','-nostdin','-v','error','-y','-i',m,*c,*TAG.split(),'-pass',k,'-passlogfile',f'{G}/small',*(['-an','-f','null','-'] if k==1 else ['-c:a','aac','-b:a','128k','-ar',48000,'-movflags','+faststart',f'{o}/small.mp4']))
    a,b,x=84,93,1.;w=min(1600,W0)
    # the loop runs from a+x to b; its last x seconds dissolve into the seconds before its first picture
    f=f"[0:v]settb=1/{F},setpts=N,split[u][w];[u]trim=start_frame={round(x*F)},setpts=N[l];[w]trim=end_frame={round(x*F)},setpts=N[h];[l][h]xfade=transition=fade:duration={x}:offset={b-a-2*x},scale={w}:-2:flags=lanczos+accurate_rnd,format=yuv420p,setpts=N/{F}/TB[v]"
    sh('ffmpeg','-nostdin','-v','error','-y','-ss',a-.004,'-t',b-a,'-i',m,'-an','-filter_complex',f,'-map','[v]','-r',F,*'-c:v libx264 -preset veryslow -profile:v high -crf 23 -maxrate 9000k -bufsize 12000k -g 120 -threads 24'.split(),*TAG.split(),'-movflags','+faststart',f'{o}/loop.mp4')
    for n,t in STILLS.items():sh('ffmpeg','-nostdin','-v','error','-y','-ss',round(t*F)/F-.004,'-i',m,'-frames:v',1,'-vf',f'scale={w}:-2:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt709:out_color_matrix=bt601:in_range=tv:out_range=pc,format=yuvj420p','-q:v',2.2,f'{G}/web/img/{n}.jpg')
    S=[json.load(open(f'{G}/{k}.json')) for k in ('hevc','av1','q','s') if os.path.exists(f'{G}/{k}.json')];json.dump(dict(length=round(N/F,3),small='film/small.mp4',sizes=S),open(f'{o}/film.json','w'),indent=1)
    dur=lambda p:out('ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=width,height,nb_read_packets,r_frame_rate:format=duration,size','-of','csv=p=0',p).replace('\n',' ');print('small',dur(f'{o}/small.mp4'),'| loop',dur(f'{o}/loop.mp4'),'| sizes',[(k['id'],k['w'],k['h'],round(k['rate']/1e6,1)) for k in S],'| page total',round(sum(os.path.getsize(os.path.join(r,f)) for r,_,q in os.walk(f'{G}/web') for f in q)/1e6),'MB',flush=True)
TODO=[n for n in (ONLY or JOBS) if n in JOBS]
with Pool(len(TODO) or 1) as p:list(p.map(pack,TODO))
if not ONLY or 'more' in ONLY:more()
