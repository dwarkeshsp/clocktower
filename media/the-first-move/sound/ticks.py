import json,sys,os;sys.path.insert(0,'/work/film');os.chdir('/work/film')
import film as f
tk=[];rt=[]
for n in range(4,1104):
    a,b=43.,f.SETTLE+7
    if f.grow.smooth(b)<n:break
    for _ in range(40):
        m=(a+b)/2
        if f.grow.smooth(m)<n:a=m
        else:b=m
    tk.append(round(b,5));rt.append(round(f.grow.r(b),3))
json.dump(dict(ticks=tk,rate=rt,flat=f.FLAT,taps=f.TAPS,bells=[(n,round(t,4)) for n,t in f.BELL],start=f.START,vo=f.VO,scan=[round(f.SCAN+i*f.SCD,4) for i in range(8)],lives=f.LIVES,born=f.BORN,dies=f.DIES),open('/work/score/ticks.json','w'));print(len(tk),tk[:12],tk[-1],max(rt))
