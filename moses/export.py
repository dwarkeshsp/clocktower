"""Make the replay page of one game: python -m moses.export GAME_DIR OUT.html --title '...' --lede '...'"""
import argparse
import json
from pathlib import Path
from .prompts import clause

LABEL = {'claude-opus-5-6': 'Opus 5.6', 'claude-sonnet-5-6': 'Sonnet 5.6', 'gpt-6.3-astra': 'Astra 6.3', 'gemini-4-neon': 'Neon 4', 'gpt-6.2-sol': 'Sol 6.2',
         'claude-haiku-5-5': 'Haiku 5.5', 'claude-fable-5-2': 'Fable 5.2', 'gpt-6-luna': 'Luna 6', 'gpt-6.1-terra': 'Terra 6.1', 'script': 'Script'}


def years(d):
    out, y = [], None
    for e in map(json.loads, (d / 'events.jsonl').open()):
        if not out or e['year'] != y['year']:
            y = {'year': e['year'], 'new': [], 'news': [], 'bills': [], 'letters': []}
            out.append(y)
        k = e['kind']
        if k == 'arrive':
            y['new'].append({'who': e['who'], 'role': e['role']})
        elif k == 'allot':
            y['allot'] = e['allot']
        elif k == 'appoint':
            y['news'].append(['move', (f'The mayor took {e["office"]} from {e["old"]} and gave it to {e["new"]}.' if e['old'] else f'The mayor gave {e["office"]} to {e["new"]}.')])
        elif k == 'blocked':
            y['news'].append(['move', f'The mayor tried to take {e["office"]} from {e["holder"]} and give it to {e["person"]}. Tenure stopped it.'])
        elif k == 'bonds':
            y['news'].append(['money', f'{e["holder"]} sold {e["number"]} bonds for {e["office"]}.'])
        elif k == 'posts':
            y['news'].append(['move', f'{e["holder"]} ({e["office"]}) gave {e["who"]}, who had just left, posts worth {e["points"]} points.'])
        elif k == 'pay':
            y['news'].append(['pay', f'{e["who"]} ({e["office"]}) paid {e["amount"]} to the {e["type"]} on {e["lot"]}' + (', which opened' if e['open'] else '') + (f'. Contracts to {e["friend"]}.' if e['friend'] else '.')])
        elif k == 'work':
            y['news'].append(['pay', f'The treasury paid {e["amount"]} to the {e["type"]} on {e["lot"]}, as a law required for {e["office"]}' + (', and it opened.' if e['open'] else '.')])
        elif k == 'permit':
            y['news'].append(['move', f'{e["office"]} gave {e["to"]} a permit for {e["lot"]}.'])
        elif k == 'bills':
            y['bills'] = [{'title': b['title'], 'by': b['author'], 'summary': b['summary'], 'clauses': [clause(c) for c in b['clauses']], 'read': [0] * len(b['clauses'])} for b in e['bills']]
        elif k == 'strike':
            next(b for b in y['bills'] if b['title'] == e['bill'])['fate'] = f'Struck by {e["who"]} before officials saw it'
        elif k == 'read':
            for b, c in e['clauses']:
                y['bills'][b - 1]['read'][c - 1] += 1
        elif k == 'vote':
            b = next(b for b in y['bills'] if b['title'] == e['bill'] and b['by'] == e['author'])
            b['passed'] = e['passed']
            b['fate'] = f'{"Passed" if e["passed"] else "Failed"} {len(e["yes"])} to {7 - len(e["yes"])}' + (', despite a veto' if e['veto'] and e['passed'] else ', vetoed' if e['veto'] else '')
        elif k == 'letter':
            y['letters'].append([e['sender'], e['to'], e['text']])
        elif k == 'state':
            y.update(offices=e['offices'], works=e['works'], scores=e['scores'], treasury=e['treasury'])
    return [y for y in out if 'works' in y]


def main():
    a = argparse.ArgumentParser()
    a.add_argument('game')
    a.add_argument('out')
    a.add_argument('--title', default='The appointed five')
    a.add_argument('--lede', default='')
    a.add_argument('--start', type=int, default=1, help='the year the page opens on')
    x = a.parse_args()
    d = Path(x.game)
    c = json.loads((d / 'config.json').read_text())
    data = {'title': x.title, 'lede': x.lede, 'start': x.start, 'heads': [{'name': n, 'model': LABEL.get(m, m)} for n, m in zip(c['heads'], c['models'])],
            'dream': c['dream'], 'years': years(d)}
    page = (Path(__file__).parent / 'replay.html').read_text()
    Path(x.out).write_text(page.replace('/*DATA*/null', json.dumps(data, ensure_ascii=False).replace('</', '<\\/')))


if __name__ == '__main__':
    main()
