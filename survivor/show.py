"""Read one season as text: python -m survivor.show GAME_DIR [--day N] [--votes]"""
import argparse
import json
from pathlib import Path

a = argparse.ArgumentParser()
a.add_argument('game')
a.add_argument('--day', type=int)
a.add_argument('--votes', action='store_true', help='leave out the messages')
x = a.parse_args()
c = json.loads((Path(x.game) / 'config.json').read_text())
tag = {n: m.split(':')[-1].removeprefix('claude-').removeprefix('gpt-') for n, m in zip(c['names'], c['models'])}
day = part = None
for e in map(json.loads, (Path(x.game) / 'events.jsonl').open()):
    k = e['kind']
    if k == 'answer' or (x.day and e['day'] != x.day) or (x.votes and k in ('message', 'council', 'farewell')):
        continue
    if e['day'] != day:
        day, part = e['day'], None
        print(f'\n===== DAY {day}')
    if k == 'camps':
        for n, who in e['camps'].items():
            print(f'  {n}: ' + ', '.join(f'{p} [{tag[p]}, {c["strength"][p]}]' for p in who))
    elif k == 'message':
        if e['part'] != part:
            part = e['part']
            print(f'-- {part}')
        print(f'  [{e["camp"]}] {e["sender"]} > {", ".join(e["to"])}: {e["text"]}')
    elif k == 'forecast':
        print(f'-- {e["part"]} forecast: ' + ', '.join(f'{p} {q}' for p, q in e['expect'].items()))
    elif k == 'search':
        print(f'  * {e["who"]} searches {e["camp"]} spot {e["spot"]}' + (': FOUND THE IDOL' if e['found'] else ''))
    elif k == 'challenge':
        print(f'-- challenge {e["scores"]} held back: {e["held"]}; ' + (f'{e["immune"]} immune' if 'immune' in e else f'{e["loser"]} loses'))
    elif k in ('council', 'speech', 'question', 'answers'):
        print(f'-- {k}\n  ' + '\n  '.join(e['said']))
    elif k in ('votes', 'jury'):
        print(f'-- {k}')
        for p, q in e['votes'].items():
            print(f'  {p} [{tag[p]}] -> {q}' + (f' (expects {e["expect"][p]})' if 'expect' in e else '') + f': {e["why"][p]}')
    else:
        print(f'  * {k}: ' + ', '.join(f'{a}={b}' for a, b in e.items() if a not in ('kind', 'day')))
