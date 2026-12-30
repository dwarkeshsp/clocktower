"""Read a game as a chronicle: python -m moses.show GAME_DIR [--letters]"""
import json
import sys
from pathlib import Path
from .prompts import clause

d, letters = Path(sys.argv[1]), '--letters' in sys.argv
c = json.loads((d / 'config.json').read_text())
model = dict(zip(c['heads'], c['models']))
print('\n'.join(f'{h}: {m}' for h, m in model.items()))
who = lambda n: f'{n} [{model[n]}]' if n in model else n
year = 0
for e in map(json.loads, (d / 'events.jsonl').open()):
    if e['year'] != year:
        year = e['year']
        print(f'\n===== YEAR {year}')
    k = e['kind']
    if k == 'arrive':
        print(f'  new {e["role"]}: {e["who"]} {e["taste"]} {e["wish"] or ""}')
    elif k == 'allot':
        print(f'  allotted {e["allot"]} left {e["left"]}')
    elif k == 'appoint':
        print(f'  MAYOR MOVES {e["office"]}: {who(e["old"]) or "nobody"} -> {who(e["new"])}')
    elif k == 'vacant':
        print(f'  UP FOR APPOINTMENT: {e["offices"]}')
    elif k == 'blocked':
        print(f'  BLOCKED BY TENURE: {e["office"]} stays with {who(e["holder"])}, not {who(e["person"])}')
    elif k == 'bonds':
        print(f'  bonds: {e["office"]} ({who(e["holder"])}) sells {e["number"]}')
    elif k == 'strike':
        print(f'  STRUCK by {who(e["who"])} ({e["office"]}): "{e["bill"]}" of {who(e["author"])}')
    elif k == 'permit':
        print(f'  permit from {e["office"]} to {e["to"]} for {e["lot"]}')
    elif k == 'work':
        print(f'  treasury pays {e["amount"]} -> {e["type"]} {e["lot"]} (by law, for {e["office"]}){" OPEN" if e["open"] else ""}')
    elif k == 'posts':
        print(f'  posts {e["points"]} {e["office"]} ({who(e["holder"])}) -> {e["who"]}, {e["role"]}')
    elif k == 'pay':
        print(f'  pay {e["amount"]} {e["office"]} ({who(e["who"])}) -> {e["type"]} {e["lot"]}{" OPEN" if e["open"] else ""}{" contracts " + e["friend"] if e["friend"] else ""}')
    elif k == 'vote':
        print(f'  BILL "{e["bill"]}" by {who(e["author"])}: {"PASSED" if e["passed"] else "failed"} {len(e["yes"])}-{7 - len(e["yes"])}{" VETO" if e["veto"] else ""} :: ' + ' '.join(clause(x) for x in e['clauses']))
    elif k == 'bills':
        for b in e['bills']:
            print(f'  filed "{b["title"]}" ({who(b["author"])}): {b["summary"]}')
    elif k == 'letter' and letters:
        print(f'  LETTER {who(e["sender"])} -> {", ".join(map(who, e["to"]))}: {e["text"]}')
    elif k == 'state':
        print('  STATE ' + '; '.join(f'{n}: {who(o["holder"])} {o["cash"]}m bonds {o["bonds"]} tolls {o["tolls"]} tenure {o["tenure"]}' for n, o in e['offices'].items()) + f' | scores {e["scores"]}')
