"""Print a game to read: python -m uprising.show DIR [--who NAME] [--max 25]"""
import argparse
import json
from pathlib import Path

a = argparse.ArgumentParser(description=__doc__)
a.add_argument('dir')
a.add_argument('--who', help='only what this citizen sent and received, plus their choices')
a.add_argument('--max', type=int, default=25, help='messages per day')
x = a.parse_args()
d = Path(x.dir)
c = json.loads((d / 'config.json').read_text())
N, V, M = c['names'], c['worth'], c['models']
tag = lambda i: f'{N[i]}({V[i]:+d},{len(c["friends"][i])}n,{M[i].split("-")[1][:5]})'
who = N.index(x.who) if x.who else None
day, shown = 0, 0
for line in (d / 'events.jsonl').open():
    e = json.loads(line)
    if e['day'] != day:
        day, shown = e['day'], 0
        print(f'\n===== day {day}')
    if e['kind'] == 'message' and (who is None or who == e['sender'] or who in e['to']):
        shown += 1
        if shown <= x.max:
            print(f'  {tag(e["sender"])} -> {", ".join(N[t] for t in e["to"])}: {e["text"]}')
    elif e['kind'] == 'rise':
        print(f'-- {len(e["rose"])} rose (need {c["need"]}):', ', '.join(tag(i) for i in e['rose'][:40]))
    elif e['kind'] == 'denounce':
        print('-- denounced:', ', '.join(f'{tag(int(i))}>{N[t]}' for i, t in e['named'].items()), '| arrested:', ', '.join(tag(t) for t in e['arrested']))
    elif e['kind'] == 'credit':
        print('-- credit:', {N[int(i)]: N[t] for i, t in e['credit'].items()})
