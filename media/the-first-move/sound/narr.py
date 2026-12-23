from tts import tts
from concurrent.futures import ThreadPoolExecutor as P
import sys,os   # four takes of every line; best.json says which ones the film uses
V='onwK4e9ZLuTAKqWW03F9'
G={'g01':"[quietly] My favorite game... has no players. [pause] You make the first move. [pause] After that, it plays itself.",
'g02':"[quietly] Every square looks at its eight neighbors. [pause] With two or three, it lives. [pause] With exactly three, it's born. [pause] With anything else... it dies. [long pause] That's the whole game.",
'g03':"[quietly] Now. [pause] Lift every turn up as it ends... and play the next one underneath.",
'g04':"[quietly, in awe] Five squares. [pause] One thousand, one hundred and three turns. [long pause] Nobody designed this.",
'g05':"[quietly, in awe] Begin with symmetry... and it never breaks. [long pause] Look up. [pause] The spire is the first move. [pause] The floor... is now.",
'g06':"[quietly] Change the first move, and you get a different cathedral. [long pause] Some die young. [long pause] One becomes a pyramid.",
'g07':"[quietly] And some of them can count. [long pause] This one knows the primes.",
'g08':"[quietly] Anything a computer can do, this board can do. [long pause] Including me, in principle. [long pause] Including... the game itself.",
'g09':"[quietly, in awe] Every light down there is a machine, following the same rules as the squares it's made of.",
'g10':"[quietly] And it just made a move. [long pause] So... whose move was that?"}
def go(a):
    g,s=a;f=f'/work/vo/{g}_{s}.mp3'
    if os.path.exists(f):return
    for k in range(3):
        r=tts(V,G[g],f,seed=100+s*17,stab=.5 if s%2 else .35)
        if r:print(g,s,round(r['character_end_times_seconds'][-1],1));return
if __name__=='__main__':
  os.makedirs('/work/vo',exist_ok=True)
  with P(3) as p:list(p.map(go,[(g,s) for g in G for s in range(4)]))
