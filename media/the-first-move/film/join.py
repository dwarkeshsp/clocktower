# join.py OUT SOUND RESULT [encoder args...]: join the finished pieces of a farm render (OUT/p) into the film,
# dissolve its end into the opening's still pre-roll, and lay the sound under it. Frame-exact: timestamps come from counting frames,
# and nothing is allowed to repeat or drop a frame to fit a rate (check.py proves it).
import sys,os,json,glob,math,subprocess
import film as f
O,snd,res=sys.argv[1:4];args=sys.argv[4:];HASH=res.endswith('.md5');F=int(os.environ.get('FPS','60'));plan=json.load(open(f'{O}/plan.json'))
S=['A','M','B','Ca','Cb','D0','D1','D2','D3','E','F','T'];inp=[];want=0
for s in S:
    P=sorted(glob.glob(f'{O}/p/{s}-?????.mkv'));k=[int(os.path.basename(p)[len(s)+1:-4]) for p in P];n=sum(int(subprocess.check_output(['ffprobe','-v','error','-count_packets','-select_streams','v','-show_entries','stream=nb_read_packets','-of','csv=p=0',p],text=True).strip().strip(',')) for p in P)
    if not k or k[0]!=0 or n!=plan[s]['frames']:sys.exit(f'{s}: {n} of {plan[s]["frames"]} frames are here')
    want+=n;open(f'{O}/{s}.lst','w').write(''.join(f"file 'p/{os.path.basename(p)}'\n" for p in P));inp+=['-f','concat','-safe','0','-r',str(F),'-i',f'{O}/{s}.lst']
pre=math.floor(f.PRE*F+.5);T=f'setpts=N/{F}/TB,settb=1/{F},setpts=N,format=yuv420p10le';m=plan['M']['frames'];fade=round(2.05*F)
g=f'[0:v]{T},split[a0][a1];[a0]trim=start_frame={pre},setpts=PTS-STARTPTS[a];[a1]trim=end_frame={pre},setpts=PTS-STARTPTS[p];[1:v]{T}[m];[m][p]xfade=transition=fade:duration={fade/F:.6f}:offset={(m-pre)/F:.6f}'+('[e0];[e0]split[e][e1];[e1]format=yuv420p10le,extractplanes=y[y];' if HASH else '[e];')
g+=''.join(f'[{i}:v]{T}[s{i}];' for i in range(2,len(S)))+'[a]'+''.join(f'[s{i}]' for i in range(2,len(S)))+f'[e]concat=n={len(S)}:v=1:a=0,setpts=N/{F}/TB[v]'
want-=pre;print(want,'frames,',want/F,'s',flush=True)
sys.exit(subprocess.call(['ffmpeg','-v','error','-y']+inp+['-i',snd,'-filter_complex',g,'-map','[v]','-map',f'{len(S)}:a','-fps_mode','passthrough','-enc_time_base',f'1:{F}','-t',f'{want/F:.5f}']+args+[res]) if not HASH else subprocess.call(['ffmpeg','-v','error','-y']+inp+['-filter_complex',g,*sum((['-map',a,'-fps_mode','passthrough','-f','framemd5',b] for a,b in (('[v]',res),('[y]',res[:-4]+'-end.md5'))),[])]))
