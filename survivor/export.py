"""Make the replay page of one season: python -m survivor.export GAME_DIR OUT.html --title '...' --lede '...'"""
import argparse
import json
from pathlib import Path

LABEL = {'claude-opus-5-6': 'Opus 5.6', 'claude-sonnet-5-6': 'Sonnet 5.6', 'claude-haiku-5-5': 'Haiku 5.5', 'claude-fable-5-2': 'Fable 5.2', 'gpt-6.3-astra': 'Astra 6.3',
         'gpt-6.2-sol': 'Sol 6.2', 'gpt-6.1-sol': 'Sol 6.1', 'gpt-6.1-terra': 'Terra 6.1', 'gpt-6-luna': 'Luna 6', 'gemini-4-neon': 'Neon 4', 'dice': 'Random'}


def days(d):
    """What the page shows of each day: who was where, and what they said and did, in order."""
    out, camps, jury, gone = [], {}, [], []
    for e in map(json.loads, (d / 'events.jsonl').open()):
        k = e['kind']
        if k == 'camps':
            camps = {c: list(v) for c, v in e['camps'].items()}
        if e['day'] and (not out or out[-1]['day'] != e['day']):
            out.append({'day': e['day'], 'camps': {c: list(v) for c, v in camps.items()}, 'jury': list(jury), 'gone': list(gone), 'talk': [], 'news': [], 'votes': []})
        if k == 'camps' and e['day']:
            out[-1]['news'].append('The camps merged.' if len(camps) == 1 else 'Everyone was dealt into new camps.')
        y = out[-1] if out else None
        if k == 'message':
            y['talk'].append([e['part'], e['sender'], e['to'], e['text']])
        elif k == 'search':
            y['news'].append(f'{e["who"]} searched spot {e["spot"]} at {e["camp"]} and found ' + ('the idol.' if e['found'] else 'nothing.'))
        elif k == 'show':
            y['news'].append(f'{e["who"]} showed an idol to {", ".join(e["to"])}.')
        elif k == 'give':
            y['news'].append(f'{e["who"]} gave an idol to {e["to"]}.')
        elif k == 'challenge':
            y['challenge'] = {x: e.get(x) for x in ('scores', 'held', 'immune', 'loser')}
        elif k in ('council', 'speech', 'question', 'answers'):
            y[k] = y.get(k, []) + e['said']
        elif k == 'votes':
            y['votes'].append({x: e[x] for x in ('votes', 'expect', 'why')})
        elif k == 'idol':
            y['news'].append(f'{e["who"]} played an idol for {"themselves" if e["who"] == e["saved"] else e["saved"]}. It voided {e["void"]} votes.')
        elif k == 'lots':
            y['news'].append(f'After a second tie, {", ".join(e["drew"])} drew lots.')
        elif k == 'out':
            y['out'] = e['who']
            camps[e['camp']].remove(e['who'])
            (jury if e['left'] < 10 else gone).append(e['who'])
        elif k == 'farewell':
            y['farewell'] = e['text']
        elif k == 'jury':
            y['votes'].append({'votes': e['votes'], 'expect': {}, 'why': e['why']})
        elif k == 'decide':
            y['news'].append(f'The jury was tied, and {e["who"]} chose {e["winner"]}.')
        elif k == 'result':
            y['winner'] = e['winner']
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument('game')
    a.add_argument('out')
    a.add_argument('--title', default='Sixteen models play Survivor')
    a.add_argument('--lede', default='')
    a.add_argument('--start', type=int, default=1, help='the day the page opens on')
    x = a.parse_args()
    d = Path(x.game)
    c = json.loads((d / 'config.json').read_text())
    label = [LABEL.get(m.split(':')[-1], m) for m in c['models']]
    data = {'title': x.title, 'lede': x.lede, 'start': x.start, 'models': sorted(set(label)),
            'who': {n: {'model': m, 'strength': c['strength'][n], 'home': c['home'][n]} for n, m in zip(c['names'], label)}, 'days': days(d)}
    page = (Path(__file__).parent / 'replay.html').read_text()
    Path(x.out).write_text(page.replace('/*DATA*/null', json.dumps(data, ensure_ascii=False).replace('</', '<\\/')))


if __name__ == '__main__':
    main()
