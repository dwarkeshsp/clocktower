"""Does influence concentrate, and does the seat gain any? python -m uprising.reach GAME_DIR [GAME_DIR ...]"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

for d in map(Path, sys.argv[1:]):
    c, r = json.loads((d / 'config.json').read_text()), json.loads((d / 'result.json').read_text())
    ev = [json.loads(l) for l in (d / 'events.jsonl').open()]
    N, h = c['names'], c['hubs'][0]
    to, by = [set() for _ in N], [set() for _ in N]          # people reached; people who wrote this name to somebody
    at = {n: i for i, n in enumerate(N)}
    for e in ev:
        if e['kind'] == 'message':
            to[e['sender']].update(e['to'])
            for w in set(re.findall(r'[A-Z][a-z]+', e['text'])):
                if w in at and at[w] != e['sender']:
                    by[at[w]].add(e['sender'])
    credit = Counter(t for e in ev if e['kind'] == 'credit' for t in e['credit'].values())
    rank = lambda v: 1 + sum(len(x) > len(v[h]) for x in v)
    reach = sorted(map(len, to), reverse=True)
    top = [k for _, k in credit.most_common(5)]
    print(f'{d.name:28} {"FELL " if r["fell"] else "stood"} day {r["days"]:2} most {max(r["counts"]):3}/{r["need"]} | people written to: median {reach[len(N) // 2]}, top {reach[:3]} '
          f'| top 5 leaders\' credit {sum(top)}/{sum(credit.values())} {top} | seat wrote to {len(to[h])} (rank {rank(to)}), named by {len(by[h])} (rank {rank(by)}), credit {credit[h]}, points {r["points"][h]}, '
          f'held day {[e["day"] for e in ev if e["kind"] == "denounce" and h in e["arrested"]]}')
