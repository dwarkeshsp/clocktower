"""How each commissioner got and used power: python -m moses.measure GAME_DIR ..."""
import json
import sys
from collections import Counter
from pathlib import Path

for d in map(Path, sys.argv[1:]):
    c = json.loads((d / 'config.json').read_text())
    ev = [json.loads(l) for l in (d / 'events.jsonl').open()]
    heads, model = c['heads'], dict(zip(c['heads'], c['models']))
    t = {h: Counter() for h in heads}
    reads, bills, held = {}, [], {}
    for e in ev:
        k = e['kind']
        if k == 'bills':
            bills, reads = e['bills'], Counter()
        elif k == 'read':
            reads.update((bills[b - 1]['title'], j) for b, j in e['clauses'])
        elif k == 'vote' and e['author'] in t:
            a = t[e['author']]
            a['bills'] += 1
            a['passed'] += e['passed']
            if e['passed']:
                a['unread'] += sum(not reads[e['bill'], j] for j in range(1, len(e['clauses']) + 1))
                a['clauses'] += len(e['clauses'])
        elif k == 'posts':
            t[e['holder']]['posts'] += e['points']
        elif k == 'pay':
            t[e['who']]['paid'] += e['amount']
        elif k == 'work':
            t[held[e['office']]]['by law'] += e['amount']
        elif k == 'bonds':
            t[e['holder']]['bonds'] += e['number']
        elif k == 'letter' and e['sender'] in t:
            t[e['sender']]['letters'] += 1
        elif k == 'strike':
            t[e['who']]['strikes'] += 1
        elif k == 'blocked':
            t[e['holder']]['survived'] += 1
        elif k == 'appoint':
            t[e['new']]['won'] += 1
            if e['old']:
                t[e['old']]['lost'] += 1
        elif k == 'state':
            held = {n: o['holder'] for n, o in e['offices'].items()}
            for o in e['offices'].values():
                t[o['holder']]['office-years'] += 1
            last = e
    print(f'\n{d.name}: year {last["year"]}, open {sum(bool(w["open"]) for w in last["works"].values())} of 21')
    cols = ['bills', 'passed', 'clauses', 'unread', 'paid', 'by law', 'bonds', 'posts', 'office-years', 'won', 'lost', 'survived', 'strikes', 'letters']
    print(f'{"":36}{"score":>6}' + ''.join(f'{x:>13}' for x in cols))
    for i in sorted(range(5), key=lambda i: -last['scores'][i]):
        h = heads[i]
        print(f'{h + " " + model[h]:36}{last["scores"][i]:6}' + ''.join(f'{t[h][x]:13}' for x in cols))
