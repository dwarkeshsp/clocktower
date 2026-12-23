# the lines about the primes, whose words have to land on the picture
from tts import tts
from concurrent.futures import ThreadPoolExecutor as P
import json,os
V='onwK4e9ZLuTAKqWW03F9'
G={'p1':"[quietly] And some of them can count. [long pause] This one knows the primes. [long pause] Every number launches a ship. [pause] Its factors shoot it down. [pause] The ones still flying... are prime.",
'p2':"[quietly] Every number launches a ship. [pause] Its factors shoot it down. [long pause] The ones still flying... are prime."}
def go(a):
    g,s=a;f=f'/work/vo/{g}_{s}.mp3'
    if os.path.exists(f):return
    for k in range(3):
        r=tts(V,G[g],f,seed=300+s*17,stab=.5 if s%2 else .35)
        if r:
            c=r['characters'];e=r['character_end_times_seconds'];b=r['character_start_times_seconds'];t=''.join(c);o=[]
            for w in('And some','This one','Every number','Its factors','The ones','are prime'):
                i=t.find(w)
                if i>=0:o.append((w,round(b[i],2)))
            print(g,s,round(e[-1],1),o);return
with P(3) as p:list(p.map(go,[(g,s) for g in G for s in range(5 if g=='p1' else 4)]))
