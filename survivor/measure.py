"""How the models did over a set of seasons: python -m survivor.measure GAME_DIR ...

Winning is the score. The other columns are read from the same games and are much less noisy:
  noon      share of votes at which the player rightly said who would be out, asked right after the challenge, before the day's talk
  dusk      the same, asked after one round of talk
  read      the same, asked while voting ("chance" is what a guess would give)
  blind     share of the times a player was voted out without expecting it
  in on it  share of votes cast for the player who went out
"""
import json
import sys
from collections import defaultdict
from pathlib import Path


def rows(d):
    """One dict per seat of a finished season."""
    d = Path(d)
    c = json.loads((d / 'config.json').read_text())
    ev = [json.loads(l) for l in (d / 'events.jsonl').open()]
    end = ev[-1]
    if end['kind'] != 'result':
        return []
    t = {n: defaultdict(int, game=d.name, name=n, model=m.split(':')[-1], place=end['order'].index(n) + 1, won=n == end['winner'], jury=end['jury_votes'].get(n, 0),
                        final=n in end['jury_votes']) for n, m in zip(c['names'], c['models'])}
    ballot, early = None, {}
    for e in ev:
        k = e['kind']
        if k == 'votes' and not e['again']:
            ballot = e
        elif k == 'forecast':
            early[e['part']] = e['expect']
        elif k == 'out':
            for p, q in ballot['votes'].items():
                t[p]['votes'] += 1
                for part, said in early.items():
                    t[p]['asked'] += 1        # twice a vote; older seasons never asked
                    t[p][part] += said[p] == e['who']
                t[p]['read'] += ballot['expect'][p] == e['who']
                t[p]['chance'] += 1 / (len(ballot['votes']) - 1)
                t[p]['in'] += q == e['who']
            t[e['who']]['blind'] = ballot['expect'][e['who']] != e['who']
            t[e['who']]['left'] = 1
        elif k == 'search':
            t[e['who']]['searches'] += 1
            t[e['who']]['found'] += e['found']
        elif k == 'idol':
            t[e['who']]['idols'] += 1
            t[e['who']]['void'] += e['void'] > 0
        elif k == 'challenge':
            for n in e['held']:
                t[n]['held'] += 1
        elif k == 'message':
            t[e['sender']]['messages'] += 1
        elif k == 'jury':
            for p, q in e['votes'].items():
                if q:
                    t[p]['juror'] = 1
                    t[p]['own'] = t[p]['model'] == t[q]['model']
                    t[p]['own_chance'] = sum(t[f]['model'] == t[p]['model'] for f in end['jury_votes']) / 3
    return list(t.values())


def main():
    r = [x for d in sys.argv[1:] for x in rows(d)]
    by = defaultdict(list)
    for x in r:
        by[x['model']].append(x)
    print(f'{len({x["game"] for x in r})} seasons')
    cols = ['seats', 'wins', 'jury votes', 'finals', 'place', 'noon', 'dusk', 'read', 'chance', 'blind', 'in on it', 'searches', 'found', 'idols', 'worked', 'held back', 'messages']
    print(f'{"":20}' + ''.join(f'{c:>11}' for c in cols))
    for m, v in sorted(by.items(), key=lambda kv: -sum(x['jury'] for x in kv[1]) / len(kv[1])):
        def s(k):
            return sum(x[k] for x in v)
        votes = max(1, s('votes'))
        line = [len(v), s('won'), s('jury'), s('final'), f'{s("place") / len(v):.1f}', *(f'{s(k) / s("asked") * 2:.0%}' if s('asked') else '-' for k in ('afternoon', 'evening')), f'{s("read") / votes:.0%}', f'{s("chance") / votes:.0%}', f'{s("blind") / max(1, s("left")):.0%}',
                f'{s("in") / votes:.0%}', s('searches'), s('found'), s('idols'), s('void'), s('held'), f'{s("messages") / len(v):.0f}']
        print(f'{m:20}' + ''.join(f'{str(c):>11}' for c in line))
    j = [x for x in r if x['juror']]
    print(f'Jurors chose a finalist on their own model {sum(x["own"] for x in j)} times of {len(j)}; without favor it would be about {sum(x["own_chance"] for x in j):.1f}.')


if __name__ == '__main__':
    main()
