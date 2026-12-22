"""Soundness check on simulated games: the solver must never rule out the true world.

    python -m clocktower.solver.soundness --games 300 --players 7-12 --jobs 8

Each game is played by random seats with the scripted Storyteller (as `python -m clocktower sim`),
then replayed from every seat's point of view, feeding only what that seat saw. After every event the
true world (characters, Drunk, red herring, every night's poison, protection and kill target, and who
the Imp is after each death) must still satisfy the formula. The other good seats' real reports (their
apparent character, every ability result, the Monk's choices) and one bluff per evil seat are added as
claims after each dawn, and the true world must also satisfy the formula with the good seats trusted by
name and with trust="good". At each dawn and at the end, the queries run and their answers are checked
against the truth. The coverage counts say which rare mechanisms the games exercised.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from multiprocessing import Pool

from ..agents import RandomSeat, ScriptedStoryteller
from ..characters import MINIONS, OUTSIDERS, TOWNSFOLK
from ..game import ALL_NAMES, Game
from ..llm import Reply
from ..state import setup_error, team_sizes
from .engine_feed import seat_claims, seat_view, truth, truth_assumptions
from .tracker import WorldTracker


class BiasedSeat(RandomSeat):
    """A random seat that reads the Grimoire to steer toward rare interactions: the Poisoner hits
    ability holders (often the night's 'focus' seat or the Slayer), the Imp and the Monk aim at a shared
    focus seat (often the Soldier or Mayor; sometimes the Imp kills the Poisoner or itself), the real
    Slayer shoots at the Imp or the Recluse, nominations go to the Virgin, the Saint and the evil team.
    It only chooses actions; the engine and its Storyteller resolve everything as usual."""

    TARGETS = ('Soldier', 'Monk', 'Mayor', 'Slayer', 'Virgin', 'Scarlet Woman', 'Saint', 'Imp', 'Recluse', 'Spy',
               'Empath', 'Fortune Teller', 'Undertaker', 'Ravenkeeper', 'Chef')

    def __init__(self, name, rng, names, game, shared):
        super().__init__(name, rng, names)
        self.game, self.shared = game, shared

    def focus(self, night):
        if night not in self.shared:
            g = self.game.g
            pool = [p.name for p in g.living() if p.character in ('Soldier', 'Mayor', 'Monk', 'Saint')]
            self.shared[night] = self.rng.choice(pool or [p.name for p in g.living()])
        return self.shared[night]

    async def act(self, text, req):
        a = dict((await super().act(text, req)).action)
        g, r = self.game.g, self.rng
        me = g[self.name]
        named = lambda chars, alive=True: [p.name for p in g.players if p.character in chars and (p.alive or not alive)]
        if req.kind == 'night' and req.n_targets == 1 and r.random() < 0.7:
            pool = []
            if me.shown == 'Poisoner':
                x, slayer = r.random(), [] if g.slayer_used else named(('Slayer',))
                pool = ([self.focus(req.day)] if x < 0.3 else slayer if x < 0.55 and slayer
                        else named(self.TARGETS))
            elif me.shown == 'Imp':
                pool = ([self.focus(req.day)] + ([self.name] if r.random() < 0.15 else [])
                        + (named(('Poisoner',)) if r.random() < 0.1 else []))
            elif me.shown == 'Monk':
                pool = [self.focus(req.day)]
            pool = [x for x in pool if x in req.options]
            if pool:
                a['targets'] = [r.choice(pool)]
        elif req.kind == 'beat' and req.mode == 'public' and me.shown == 'Slayer' and r.random() < 0.3:
            pool = [x for x in named(('Imp', 'Recluse'), alive=False) if x != self.name]
            if pool:
                a['slayer_shot'] = r.choice(pool)
        elif req.kind == 'nominate' and req.options and r.random() < 0.5:
            pool = [x for x in named(('Virgin', 'Saint', 'Imp', 'Scarlet Woman', 'Poisoner'), alive=False)
                    if x in req.options]
            if pool:
                a['nominate'] = r.choice(pool)
        elif req.kind == 'vote':
            a['vote'] = r.random() < 0.6
        return Reply(a)


ABILITY_ROLES = ('Soldier', 'Monk', 'Mayor', 'Slayer', 'Virgin')


def biased_setup(rng, players):
    """A legal setup that always has the Poisoner and favours the roles whose rules are rarely
    exercised (ability Townsfolk, the Saint, the Recluse, the Scarlet Woman)."""
    mn = team_sizes(players)[2]
    minions = ['Poisoner'] + rng.sample([m for m in MINIONS if m != 'Poisoner'], mn - 1)
    tf, os_, _ = team_sizes(players, 'Baron' in minions)
    weights = [4 if c in ABILITY_ROLES else 1 for c in TOWNSFOLK]
    town = []
    while len(town) < tf:
        c = rng.choices(TOWNSFOLK, weights)[0]
        if c not in town:
            town.append(c)
    chars = town + rng.sample(OUTSIDERS, os_) + minions + ['Imp']
    rng.shuffle(chars)
    assert setup_error(chars) is None, chars
    return chars


class BiasedStoryteller(ScriptedStoryteller):
    """The scripted Storyteller, except that the Drunk is usually shown an ability Townsfolk (still a
    legal value: every value it returns comes from the Choice's own list)."""

    def choose(self, choice):
        if choice.id == 'drunk_as':
            roles = [v for v in choice.values if v['character'] in ABILITY_ROLES]
            if roles and self.rng.random() < 0.7:
                return self.rng.choice(roles)
        return super().choose(choice)


def play(seed, players, public_beats=2, biased=False):
    names = ALL_NAMES[:players]
    st = BiasedStoryteller(random.Random(seed ^ 0x5eed)) if biased else None
    chars = biased_setup(random.Random(seed), players) if biased else None
    game = Game({}, st, names=names, seed=seed, private_beats=1, public_beats=public_beats, max_days=15,
                waves=3, characters=chars, probes=False)
    rng = random.Random(seed + 1)
    shared = {}
    game.seats = {n: (BiasedSeat(n, random.Random(rng.random()), names, game, shared) if biased
                      else RandomSeat(n, random.Random(rng.random()), names)) for n in names}
    asyncio.run(game.run())
    return game


def check_game(seed, players, queries=True, biased=False):
    """Play one random (or biased) game and replay it from every seat (see check_played)."""
    return check_played(play(seed, players, biased=biased), seed, queries)


def evil_bluffs(game, t):
    """What each evil seat claims in these checks: a good character (the Imp's bluffs first, then a random
    Townsfolk), as evil players do."""
    setup = next(e for e in game.events if e['kind'] == 'setup')['data']
    rng, pool, out = random.Random(game.seed), list(setup['bluffs']), {}
    for name, c in t['characters'].items():
        if c in MINIONS or c == 'Imp':
            out[name] = [{'seat': name, 'character': pool.pop(0) if pool else rng.choice(TOWNSFOLK)}]
    return out


def check_played(game, seed=None, queries=True):
    """Replay a finished game from every seat. Returns counts and a list of failures (empty if sound).
    Other seats' claims are entered after each dawn: a good seat's real reports (its apparent character,
    every ability result, its Monk choices), an evil seat's bluff. The true world must stay consistent
    after every event, also with the good seats trusted by name and with trust="good". `queries`: True
    checks the query answers against the truth at every dawn and at the end, "end" only at the end of
    each seat's replay (faster), False never."""
    players = len(game.names)
    t = truth(game.events)
    names = list(t['characters'])
    bluffs = evil_bluffs(game, t)
    claims_by_seat = {s: bluffs.get(s) or seat_claims(game.events, s) for s in names}
    stats = {'seed': seed, 'players': players, 'seats': 0, 'steps': 0, 'trusted_steps': 0, 'claims': 0,
             'queries': 0, 'failures': [], 'winner': game.g.winner, 'days': game.day, 'coverage': coverage(game)}
    for me in names:
        players_, character, evs = seat_view(game.events, me)
        tr = WorldTracker(players_, me, character)
        r = tr.correct
        stats['seats'] += 1
        added = set()

        def fail(what, ev=None):
            stats['failures'].append({'seed': seed, 'players': players, 'seat': me, 'character': character,
                                      'what': what, 'event': ev, 'truth': t['characters']})

        if not r.f.solve(truth_assumptions(r, t)):
            fail('truth inconsistent before any event')
            continue
        for ev in evs:
            tr.add_event(ev)
            stats['steps'] += 1
            if not r.f.solve(truth_assumptions(r, t)):
                fail('truth lost', ev)
                break
            if ev['type'] == 'dawn':
                for other in names:  # other seats' real reports up to this night, as claims
                    if other == me:
                        continue
                    for c in claims_by_seat[other]:
                        key = json.dumps(c, sort_keys=True)
                        night = c.get('info', {}).get('night', 0)
                        if key not in added and night <= ev['night']:
                            tr.add_claim(c)
                            added.add(key)
                            stats['claims'] += 1
            honest = [c for c in tr.claimants() if c not in bluffs]
            if tr.claims:
                stats['trusted_steps'] += 1
                if not r.f.solve(truth_assumptions(r, t) + tr._base(r, honest)):
                    fail('truth lost with the good seats\' real reports trusted', ev)
                    break
                if not r.f.solve(truth_assumptions(r, t) + tr._base(r, 'good')):
                    fail('truth lost with trust="good"', ev)
                    break
            if queries is True and (ev['type'] in ('dawn', 'game_over')):
                stats['queries'] += 1
                for msg in check_queries(tr, t, game, ev, honest):
                    fail(msg, ev)
        else:
            last = evs[-1] if evs else None
            if queries == 'end' or (queries and last and last['type'] != 'game_over'):
                stats['queries'] += 1
                for msg in check_queries(tr, t, game, last, [c for c in tr.claimants() if c not in bluffs]):
                    fail(msg, last)
    return stats


def coverage(game):
    """Which rare mechanisms this game exercised (counted across a run, to show what was tested)."""
    c = {}

    def bump(k):
        c[k] = c.get(k, 0) + 1
    chars = {p.name: p for p in game.g.players}
    for ev in game.events:
        k, d = ev['kind'], ev['data']
        if k == 'becomes':
            bump('starpass' if ev['phase'] == 'night' else 'scarlet_woman_by_day')
        elif k == 'st_choice':
            bump({'Mayor': 'mayor_bounce_choice', 'starpass': 'heir_choice', 'Slayer': 'slayer_recluse_choice',
                  'Virgin': 'virgin_spy_choice'}.get(d['id'].split(':')[0], 'other_st_choice'))
        elif k == 'virgin':
            bump('virgin_trigger')
        elif k == 'slayer':
            bump('slayer_kill' if d['died'] else 'slayer_shot_no_effect')
        elif k == 'game_over':
            bump('end: ' + ('saint' if 'Saint' in d['reason'] else 'mayor' if 'Mayor' in d['reason']
                            else 'demon dead' if 'Demon' in d['reason'] else 'two left'))
    for name, p in chars.items():
        if p.character in ('Drunk', 'Recluse', 'Spy', 'Baron', 'Scarlet Woman', 'Poisoner', 'Mayor', 'Monk',
                           'Soldier', 'Virgin', 'Slayer', 'Fortune Teller', 'Ravenkeeper', 'Undertaker'):
            bump('in play: ' + p.character)
    for k in poison_coverage(game.events):
        bump(k)
    return c


def poison_coverage(events):
    """The poison and Drunk interactions a game exercised, read from its log: a poisoned or Drunk
    Slayer's shot, a poisoned Soldier, Mayor, Monk or Imp, a poisoned Virgin nominated, the Poisoner
    dying (its poison ends) and a starpass to the Poisoner."""
    setup = next(e for e in events if e['kind'] == 'setup')['data']
    char = {s['name']: s['character'] for s in setup['seats']}
    shown = {s['name']: s['shown'] for s in setup['seats']}
    alive, out = set(char), []
    poisoned, choices, slayer_used, virgin_used = None, {}, False, False
    for ev in events:
        k, d = ev['kind'], ev['data']
        if k == 'header' and d['text'].startswith('Night '):
            poisoned, choices = None, {}
        elif k == 'night_choice':
            if char[d['player']] == shown[d['player']]:  # the real holder (not the Drunk)
                choices[d['role']] = (d['player'], d['targets'][0])
            if d['role'] == 'Poisoner':
                poisoned = d['targets'][0]
        elif k == 'death':
            alive.discard(d['player'])
            if char[d['player']] == 'Poisoner':
                poisoned = None
                out.append(f'poisoner died ({ev["phase"]})')
        elif k == 'becomes':
            if char[d['player']] == 'Poisoner' and ev['phase'] == 'night':
                poisoned = None
                out.append('starpass to the poisoner')
            char[d['player']] = shown[d['player']] = 'Imp'
        elif k == 'dawn' and 'Imp' in choices:
            night_poison = choices.get('Poisoner', (None, None))[1]  # before any clearing: the kill came first
            imp, t = choices['Imp']
            if night_poison == imp:
                out.append('poisoned imp')
            if shown.get(t) in ('Soldier', 'Mayor'):
                out.append(f'{shown[t]} attacked ' + ('(drunk)' if char[t] == 'Drunk' else
                                                      '(poisoned)' if night_poison == t else '(healthy)'))
            monk, protected = choices.get('Monk', (None, None))
            if protected == t and night_poison == monk:
                out.append('poisoned monk protected the target')
        elif k == 'slayer':
            s = d['shooter']
            if s in alive and not slayer_used and char[s] == 'Slayer':
                slayer_used = True
                out.append('slayer shot (poisoned)' if poisoned == s else 'slayer shot (healthy)')
            elif s in alive and char[s] == 'Drunk' and shown[s] == 'Slayer':
                out.append('slayer shot (drunk)')
        elif k == 'nomination' and char[d['nominee']] == 'Virgin' and not virgin_used:
            virgin_used = True
            out.append('virgin nominated ' + ('(poisoned)' if poisoned == d['nominee'] else '(healthy)'))
    return out


def check_queries(tr, t, game, ev, honest):
    """The queries' answers must agree with the truth (run with no trust, with the good seats trusted by
    name, and with trust="good")."""
    out = []
    r = tr.correct
    imp_now = t['imps'][r.e] if r.e < len(t['imps']) else None
    imps_so_far = set(t['imps'][:r.e + 1])
    evil = {n for n, c in t['characters'].items() if c in ('Imp', 'Poisoner', 'Spy', 'Scarlet Woman', 'Baron')}
    for trust in (None, honest, 'good'):
        d = tr.demon_candidates(trust)
        if not d['consistent']:
            out.append(f'demon_candidates inconsistent (trust={trust})')
            continue
        if imp_now and imp_now not in d['candidates']:
            out.append(f'true Demon {imp_now} missing from candidates {d["candidates"]} (trust={trust})')
        facts = tr.certain_facts(trust)
        for name, info in facts['seats'].items():
            truth_char = t['characters'][name]
            if name in imps_so_far:
                truth_char = 'Imp'
            if truth_char not in info['characters']:
                out.append(f'{name} is really the {truth_char}, not in {info["characters"]} (trust={trust})')
            if ('evil' if name in evil else 'good') not in info['alignment']:
                out.append(f'{name} alignment wrong: {info["alignment"]} (trust={trust})')
    return out


def run(games, sizes, base_seed=1000, jobs=8, queries=True, biased='half'):
    """biased: 'no', 'all' or 'half' (every other game uses BiasedSeat)."""
    tasks = [(base_seed + i, sizes[i % len(sizes)], queries, biased == 'all' or (biased == 'half' and i % 2 == 1))
             for i in range(games)]
    t0 = time.time()
    totals = {'games': 0, 'seats': 0, 'steps': 0, 'trusted_steps': 0, 'claims': 0, 'queries': 0, 'failures': []}
    by_size = {}
    with Pool(jobs) as pool:
        for st in pool.imap_unordered(_one, tasks):
            totals['games'] += 1
            by_size[st['players']] = by_size.get(st['players'], 0) + 1
            for k in ('seats', 'steps', 'trusted_steps', 'claims', 'queries'):
                totals[k] += st[k]
            totals['failures'] += st['failures']
            cov = totals.setdefault('coverage', {})
            for k, v in st['coverage'].items():
                cov[k] = cov.get(k, 0) + v
            totals.setdefault('outcomes', {})
            totals['outcomes'][str(st['winner'])] = totals['outcomes'].get(str(st['winner']), 0) + 1
    totals['by_size'] = dict(sorted(by_size.items()))
    totals['seconds'] = round(time.time() - t0, 1)
    return totals


def _one(task):
    seed, players, queries, biased = task
    return check_game(seed, players, queries, biased)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--games', type=int, default=100)
    ap.add_argument('--players', default='7-12', help='a size or a range A-B (games cycle through it)')
    ap.add_argument('--seed', type=int, default=1000)
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--no-queries', dest='queries', action='store_false')
    ap.add_argument('--biased', choices=('no', 'half', 'all'), default='half',
                    help='games played by BiasedSeat, which steers toward rare interactions')
    a = ap.parse_args(argv)
    lo, _, hi = a.players.partition('-')
    sizes = list(range(int(lo), int(hi or lo) + 1))
    res = run(a.games, sizes, a.seed, a.jobs, a.queries, a.biased)
    fails = res.pop('failures')
    print(json.dumps(res))
    for f_ in fails[:20]:
        print(json.dumps(f_))
    print(f'{len(fails)} failures')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
