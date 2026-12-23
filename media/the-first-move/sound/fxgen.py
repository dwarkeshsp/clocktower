import os,json,urllib.request,sys
from concurrent.futures import ThreadPoolExecutor as P
K=os.environ['ELEVENLABS_API_KEY'];O='/work/fx/'
L={ # name:(seconds,influence,loop,prompt)
'grind':(6,.6,0,'Enormous stone slab slowly lifting and grinding upward inside a vast cathedral, deep heavy low rumble, stone dust falling, no music'),
'grindend':(3,.6,0,'Huge heavy stone block locks into place with one deep solid thud and a trickle of grit, vast reverberant hall, no music'),
'tock':(1.5,.7,0,'One single dry stone tile click, heavy marble tile set down on marble, close and clean, short'),
'clack':(1.5,.7,0,'One single heavy mechanical clockwork clunk of a giant tower clock escapement, wood and iron, close, short'),
'embers':(14,.5,1,'Quiet glowing embers, tiny soft crackles and pops in a huge dark silent space, very sparse, no wind, no music'),
'wind':(16,.5,1,'Cold high altitude wind around the top of a tall stone tower at night, soft, airy, lonely, no music'),
'shaft':(14,.5,1,'Inside a tall hollow stone shaft looking up, deep airy resonance, faint moaning draught, distant drips of echo, no music'),
'rush':(6,.6,0,'Accelerating upward flight through a narrow stone shaft, air rushing past faster and faster, rising whoosh building to maximum, cuts off, no music'),
'burst':(5,.6,0,'Massive cinematic burst out into the open sky, huge deep boom followed by a wide rush of open air and falling debris, no music'),
'pass':(3,.6,0,'Fast fly-by whoosh passing very close to a stone tower, deep doppler air swoosh, no music'),
'pass2':(3,.6,0,'Heavy low whoosh of a big object passing the listener slowly, deep air displacement, no music'),
'hum':(16,.5,1,'Vast city of electric machines at night heard from street level, deep transformer hum, tiny sizzling sparks, rhythmic relay ticks, no music'),
'swarm':(12,.5,1,'Thousands of tiny glowing sparks streaming past, fine granular sizzling texture, soft and delicate, no music'),
'gears':(12,.6,1,'Colossal stone and iron clockwork turning, heavy rhythmic ratchets and gears, slow and powerful, no music'),
'turn':(8,.6,0,'A gigantic stone mechanism the size of a city turning over, tectonic grinding, growing louder, ends with one colossal impact, no music'),
'impact':(6,.6,0,'One colossal sub bass impact of a mountain sized stone door shutting, long dark reverberant tail, no music'),
'machine':(12,.6,1,'Old mechanical tape computer, slow heavy iron levers and pawls stepping back and forth in rhythm, large room, no music'),
'ice':(8,.5,0,'Molten glass and stone cooling, gentle crackling, tinkling contraction pings, intimate, no music'),
'suck':(3,.6,0,'Short reversed suction whoosh, everything rushing backwards in time, ends abruptly, no music'),
}
def one(a):
    n,i=a;d,inf,loop,p=L[n];f=f'{O}{n}_{i}.mp3'
    if os.path.exists(f):return n,i,'have'
    for k in range(4):
        try:
            b=dict(text=p,duration_seconds=d,prompt_influence=inf,model_id='eleven_text_to_sound_v2')
            if loop:b['loop']=True
            r=urllib.request.Request('https://api.elevenlabs.io/v1/sound-generation?output_format=mp3_44100_192',json.dumps(b).encode(),{'xi-api-key':K,'content-type':'application/json'});x=urllib.request.urlopen(r,timeout=100);y=x.read();open(f,'wb').write(y);return n,i,len(y),x.headers.get('character-cost')
        except urllib.error.HTTPError as e:e_=(e.code,e.read()[:160])
        except Exception as e:e_=repr(e)
        import time;time.sleep(3+3*k)
    return n,i,e_
T=[(n,i) for n in (sys.argv[2:] or L) for i in range(int(sys.argv[1]))]
with P(4) as p:
    for r in p.map(one,T):print(*r,flush=True)
