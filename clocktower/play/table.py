"""One table: its lobby, the people at it, and the game they play."""
from __future__ import annotations
import argparse
import asyncio
import json
import os
import random
import secrets
import shutil
import threading
import time
import traceback
from pathlib import Path

from ..engine.agents import HumanSeat
from ..engine.characters import ABILITY, SCRIPTS, SETUPS, kind
from ..engine.pace import WORDS, plain
from ..engine.prompts import player_system
from ..engine.referee import REFEREE
from ..engine.render import render, visible
from ..llm import limiter, make_client
from ..store import GAMES
from .settings import (AWAY, EFFORTS, HOME, KEY_SHAPE, MAX_PEOPLE, MODELS, NAME_LEN, OPEN_KINDS, SIZES, TEAMS, TEXT_LEN,
                       TIMERS, Settings, check_key, provider, redact)
from .store import PlayLedger


class RateLimited(Exception):
    pass


class NotFound(Exception):
    pass


def evil_seats(n):
    return SETUPS[n][2] + 1


def assign(people, players, rng):
    """Seats for people, given the dealt players: those who asked for evil get evil seats, good get
    good, the rest fill what is left. `people` is [(token, team)]; returns {token: seat name}."""
    evil = [p.name for p in players if p.evil and p.thinks_evil]
    good = [p.name for p in players if not p.evil and not p.thinks_evil]
    rng.shuffle(evil)
    rng.shuffle(good)
    # The Lunatic is good but is told they are the Demon. Someone who asked for good would see through that, so
    # it goes to someone who asked for evil or didn't mind (or to nobody but an AI), unless every good seat is needed.
    fooled = [p.name for p in players if p.thinks_evil and not p.evil]
    # The Marionette is the reverse: evil, but told they are good.
    puppets = [p.name for p in players if p.evil and not p.thinks_evil]
    if sum(team == 'evil' for _, team in people) > len(evil):
        evil = puppets + evil
    elif puppets:
        good = good + puppets
        rng.shuffle(good)
    if sum(team == 'good' for _, team in people) > len(good):
        good = fooled + good
    else:
        evil = evil + fooled
        rng.shuffle(evil)
    out = {}
    for want in ('evil', 'good', 'any'):
        for token, team in people:
            if team != want:
                continue
            pool = {'evil': evil, 'good': good}.get(team) or rng.choice([x for x in (evil, good) if x])
            out[token] = pool.pop()
    return out


def clean_name(name):
    name = ''.join(c for c in str(name or '') if c.isprintable())
    return ' '.join(name.split())[:NAME_LEN]


def clean_text(v):
    if not isinstance(v, str):
        return ''
    v = ''.join(' ' if c.isspace() and c not in '\n\t' else c for c in v[:TEXT_LEN])  # a no-break space still parts words
    return ''.join(c for c in v if c.isprintable() or c in '\n\t')


def clean(a):
    """An action from the page, coerced to the schema's shape (the engine validates names and limits)."""
    a = a if isinstance(a, dict) else {}
    names = lambda v: [x[:NAME_LEN] for x in v if isinstance(x, str)][:3] if isinstance(v, list) else []
    one = lambda v: v[:NAME_LEN] if isinstance(v, str) else None
    whispers = [{'to': names(w.get('to')), 'text': clean_text(w.get('text'))}
                for w in (a.get('whispers') or [])[:1] if isinstance(w, dict)] if isinstance(a.get('whispers'), list) else []
    return {'say': clean_text(a.get('say')), 'whispers': whispers, 'nominate': one(a.get('nominate')), 'turn_to': one(a.get('turn_to')),
            'vote': a.get('vote') if isinstance(a.get('vote'), bool) else None,
            'targets': names(a.get('targets')), 'slayer_shot': one(a.get('slayer_shot')), 'character': one(a.get('character')),
            'damsel_guess': one(a.get('damsel_guess')), 'puzzle_guess': one(a.get('puzzle_guess')),
            'gossip': clean_text(a.get('gossip')) or None, 'ask_storyteller': clean_text(a.get('ask_storyteller')) or None,
            'juggle': [{'player': one(x.get('player')), 'character': one(x.get('character'))}
                       for x in (a.get('juggle') if isinstance(a.get('juggle'), list) else [])[:5] if isinstance(x, dict)]}


def public_view(evs, start=0, dead=None, ghosts=None):
    """Deaths as the town knows them (the engine's own record runs ahead at night) and used ghost votes,
    scanning events from `start` (callers keep the sets and scan only new events)."""
    dead, ghosts = set() if dead is None else dead, set() if ghosts is None else ghosts
    for ev in evs[start:]:
        k, d = ev['kind'], ev['data']
        if ev['to'] != 'public':
            continue
        if k == 'dawn':
            dead.update(d['deaths'])
            dead.difference_update(d.get('risen') or ())
            ghosts.difference_update(d.get('risen') or ())
        elif k == 'struck' or k == 'execution' and d.get('died'):
            dead.add(d['player'])
        elif k == 'slayer' and d.get('died'):
            dead.add(d['target'])
        elif k == 'boom':
            dead.update(d['dead'])
        elif k == 'pointing' and d['died']:
            dead.add(d['died'])
        elif k == 'vote' and d.get('ghost'):
            ghosts.add(d['voter'])
    return dead, ghosts


def reads(out, humans):
    """What the good AI seats believed about each human seat at their last belief probe (probe.py):
    {seat: {'evil': mean chance evil, 'by': [{'seat', 'evil', 'demon', 'character'}]}}."""
    path = Path(out) / 'probes.jsonl' if out else None
    if not humans or not path or not path.exists():
        return {}
    latest = {}
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if r.get('team') == 'good' and r.get('players') and r.get('player') not in humans:
            if r['player'] not in latest or r.get('day', 0) >= latest[r['player']].get('day', 0):
                latest[r['player']] = r
    out_ = {}
    for h in sorted(humans):
        by = [{'seat': p, 'day': r.get('day'), **{k: r['players'][h].get(k) for k in ('evil', 'demon', 'character')}}
              for p, r in sorted(latest.items()) if h in r['players']]
        vals = [b['evil'] for b in by if b['evil'] is not None]
        if by:
            out_[h] = {'evil': round(sum(vals) / len(vals), 3) if vals else None, 'by': by}
    return out_


# ---- one table ---------------------------------------------------------------------------------------
class Table:
    """A lobby, the people at it, and its current game."""

    def __init__(self, args, runner=None, hub=None, tid=None):
        self.args, self.hub = args, hub
        self.settings = hub.settings if hub else Settings()
        self.id = tid or secrets.token_urlsafe(9)
        self.lock = threading.RLock()
        self.people = {}       # token -> {id, name, team, host, seat}
        self.host_key = os.environ.get('CLOCKTOWER_HOST_KEY') if not hub else None
        self.host_key = self.host_key or secrets.token_urlsafe(12)
        free = [m[0] for m in MODELS if self.settings.free(m[0])]
        pick = lambda m: m if m == 'random' or (m and self.settings.free(m)) else (free[0] if free else 'random')
        model = getattr(args, 'model', None)
        self.config = {'script': getattr(args, 'script', None) or 'tb', 'players': 10, 'good_model': pick(getattr(args, 'good_model', None) or model),
                       'evil_model': pick(getattr(args, 'evil_model', None) or model), 'timer': 300 if hub else 0,
                       'effort': self.default_effort()}
        self.status, self.error, self.game, self.result = 'lobby', None, None, None
        self.seats = {}        # seat name -> HumanSeat (current game)
        self.seat_map = {}     # seat name -> token (current game; kept, so a resumed game seats people again)
        self.game_id, self.run, self.seed, self.out, self.paid_by = None, 0, None, None, None
        self.runner = runner or run_game
        self.links = {}
        self.dealt = set()     # tokens of the people in the current game
        self.seen = {}         # token -> when that player's page last checked in
        self.ended = None      # why the game was ended early: 'host' or 'idle'
        self.keys = {}         # provider -> a player's own API key: memory only, never saved or shown
        self.final = None      # the reveal and each human seat's last view, kept once a game is over
        self.games = []        # every log folder this table has made (deleted with it)
        self.created = self.active = time.time()
        self.finished = None
        self.keep = False      # never closed for idleness (the table a local server opens at start)
        self._scan = (None, 0, set(), set())
        self.asks = {'key': None, 'asked': [], 'open': set()}  # the round of turns being taken now (track)

    def default_effort(self):
        """`python -m clocktower play --effort X` if given, else the server's setting (PLAY_EFFORT)."""
        return getattr(self.args, 'effort', None) or self.settings.effort

    # ---- persistence ---------------------------------------------------------------------------------
    FIELDS = ('id', 'host_key', 'people', 'config', 'status', 'error', 'game_id', 'run', 'seed', 'out', 'paid_by',
              'seat_map', 'ended', 'final', 'games', 'created', 'finished', 'result')

    def snapshot(self):
        with self.lock:
            return {**{k: getattr(self, k) for k in self.FIELDS}, 'dealt': sorted(self.dealt)}

    def save(self):
        if self.hub:
            self.hub.store.save_table(self.id, self.snapshot())

    @classmethod
    def from_snapshot(cls, args, data, hub, runner=None):
        t = cls(args, runner, hub, data['id'])
        for k in cls.FIELDS:
            if k in data:
                setattr(t, k, data[k])
        t.dealt = set(data.get('dealt') or [])
        t.config.setdefault('effort', t.default_effort())  # tables saved before the host could choose it
        t.config.setdefault('script', 'tb')
        now = time.time()
        t.seen = {tok: now for tok in t.people}  # everyone gets the usual grace to come back
        return t

    # ---- lobby ---------------------------------------------------------------------------------------
    def join(self, name, team, host_key=None):
        name = clean_name(name)
        if not name:
            raise ValueError('Enter a name.')
        if team not in TEAMS:
            raise ValueError('Choose good, evil or either.')
        with self.lock:
            if len(self.people) >= MAX_PEOPLE:
                raise ValueError(f'The table is full ({MAX_PEOPLE} people).')
            token = secrets.token_urlsafe(18)
            first = not any(p['host'] for p in self.people.values())  # the first to join hosts
            self.people[token] = {'id': secrets.token_hex(4), 'name': name, 'team': team,
                                  'host': first or host_key == self.host_key, 'seat': None}
            self.seen[token] = self.active = time.time()
        self.save()
        return token

    def person(self, token):
        p = self.people.get(token or '') if isinstance(token, str) else None
        if not p:
            raise PermissionError('Unknown player: join the table first.')
        return p

    def update_me(self, token, name=None, team=None):
        with self.lock:
            p = self.person(token)
            if name is not None:
                name = clean_name(name)
                if name:
                    p['name'] = name
            if team is not None and self.status in ('lobby', 'over'):
                if team not in TEAMS:
                    raise ValueError('Choose good, evil or either.')
                p['team'] = team
        self.save()

    def claim_host(self, token, key=None):
        """Anyone at the table may become a host (friends trust each other); hosts set up and start games."""
        with self.lock:
            self.person(token)['host'] = True
        self.save()

    def host(self, token, what='do that'):
        p = self.person(token)
        if not p['host']:
            raise PermissionError(f'Only the host can {what}.')
        return p

    def ready(self, model):
        """Whether the table can play this model now: free, or a host gave a key for its provider."""
        return model == 'random' or self.settings.free(model) or provider(model) in self.keys

    def set_config(self, token, cfg):
        with self.lock:
            self.host(token, 'change the table')
            if self.status in ('playing', 'paused'):
                raise ValueError('A game is under way.')
            ids = {m[0] for m in MODELS} | {self.config['good_model'], self.config['evil_model']}
            if 'players' in cfg:
                n = int(cfg['players'])
                if n not in SIZES:
                    raise ValueError(f'Tables seat {SIZES[0]} to {SIZES[-1]} players.')
                self.config['players'] = n
            if 'script' in cfg:
                if cfg['script'] not in SCRIPTS:
                    raise ValueError('Unknown script.')
                self.config['script'] = cfg['script']
            for k in ('good_model', 'evil_model'):
                if k in cfg:
                    if cfg[k] not in ids:
                        raise ValueError(f'Unknown model {cfg[k]}.')
                    if not self.ready(cfg[k]):
                        raise ValueError(f'{cfg[k]} needs your own {provider(cfg[k]).title()} API key.')
                    self.config[k] = cfg[k]
            if 'effort' in cfg:
                if cfg['effort'] not in self.efforts():
                    raise ValueError('Unknown AI thinking level.')
                self.config['effort'] = cfg['effort']
            if 'timer' in cfg:
                t = int(cfg['timer'])
                if t not in TIMERS:
                    raise ValueError('Unknown timer.')
                self.config['timer'] = t
        self.save()

    def efforts(self):
        """The thinking levels a host may pick (plus this table's own, if the server was started with another)."""
        return list(dict.fromkeys([*EFFORTS, self.config['effort']]))

    def set_key(self, token, prov, key):
        """A host's own API key for this table's games: kept in memory only. An empty key removes it."""
        if prov not in ('anthropic', 'openai'):
            raise ValueError('Keys are for Anthropic or OpenAI.')
        key = (key or '').strip() if isinstance(key, str) else ''
        with self.lock:
            self.host(token, 'add an API key')
            if self.status == 'playing':
                raise ValueError('A game is under way.')
        if not key:
            with self.lock:
                self.keys.pop(prov, None)
                for k in ('good_model', 'evil_model'):  # back to a model the table can still play
                    if not self.ready(self.config[k]):
                        self.config[k] = next((m[0] for m in MODELS if self.ready(m[0])), 'random')
            self.save()
            return {'keys': sorted(self.keys)}
        if not KEY_SHAPE.match(key):
            raise ValueError("That doesn't look like an API key.")
        (self.hub.check_key if self.hub else check_key)(prov, key)
        with self.lock:
            self.keys[prov] = key
        return {'keys': sorted(self.keys)}

    def kick(self, token, target):
        with self.lock:
            self.host(token)
            if self.status in ('playing', 'paused'):
                raise ValueError('A game is under way.')
            gone = [t for t, p in self.people.items() if p['id'] == target and t != token]
            for t in gone:
                del self.people[t]
        self.save()

    def problem(self):
        """Why the game can't start yet, or None. Counts only: never who chose what."""
        n, people = self.config['players'], list(self.people.values())
        if not people:
            return 'Nobody has joined.'
        if len(people) > n:
            return f'{len(people)} people have joined a {n}-player table: add seats.'
        evil = sum(p['team'] == 'evil' for p in people)
        good = sum(p['team'] == 'good' for p in people)
        if evil > evil_seats(n):
            return f'Too many people chose evil: a {n}-player table has {evil_seats(n)} evil seats.'
        if good > n - evil_seats(n):
            return f'Too many people chose good: a {n}-player table has {n - evil_seats(n)} good seats.'
        return self.payer()[1]

    def payer(self):
        """Who pays for this game's AI seats: (None | 'house' | 'player', problem or None)."""
        c = self.config
        if len(self.people) >= c['players']:
            return None, None
        models = {c['good_model'], c['evil_model']} - {'random'}
        if not models:
            return None, None
        provs = {provider(m) for m in models}
        if provs <= set(self.keys):
            return 'player', None
        if all(self.settings.free(m) for m in models) and not provs & set(self.keys):
            return 'house', None
        names = dict((m[0], m[1]) for m in MODELS)
        return None, ('A game is paid either by the free allowance or by your own keys: add a key for '
                      + ' and '.join(sorted(p.title() for p in provs - set(self.keys)))
                      + ', or pick ' + ' / '.join(names.get(m, m) for m in self.settings.free_models if m in names)
                      + ' or practice bots for both teams.')

    def start(self, token):
        with self.lock:
            self.host(token, 'begin')
            if self.status in ('playing', 'paused'):
                raise ValueError('A game is already under way.')
            why = self.problem()
            if why:
                raise ValueError(why)
            paid_by = self.payer()[0]
            if self.hub:
                self.hub.admit(self, paid_by)
            for p in self.people.values():
                p['seat'] = None
            self.status, self.error, self.result, self.game, self.seats, self.final = 'playing', None, None, None, {}, None
            self.ended, self.seat_map, self.paid_by, self.run = None, {}, paid_by, 1
            self.asks = {'key': None, 'asked': [], 'open': set()}
            now = time.time()
            self.seen.update({t: now for t in self.people})
            self.game_id = secrets.token_hex(4)
            self.seed = getattr(self.args, 'seed', None)
            self.seed = self.seed if self.seed is not None else random.randrange(2 ** 32)
            root = Path(self.hub.settings.data_dir / 'games') if self.hub and self.hub.settings.data_dir else \
                Path(getattr(self.args, 'out', None) or GAMES / 'play')
            self.out = str(root / f'{time.strftime("%Y%m%d-%H%M%S")}-{self.id}-{self.game_id}')
            self.games.append(self.out)
            self.dealt = set(self.people)
        self.save()
        self.launch()

    def launch(self):
        cfg = {**self.config, 'referee': self.referee(), 'seed': self.seed, 'out': self.out, 'game_id': self.game_id,
               'probes': self.settings.probes and self.paid_by is not None}
        threading.Thread(target=self._run, args=(cfg,), daemon=True, name=f'game-{self.id}').start()

    def referee(self):
        """The model that rules on free text (referee.py): the eval's, if this table can pay for it, else one it already uses."""
        return next((m for m in (REFEREE, self.config['good_model'], self.config['evil_model'])
                     if m != 'random' and self.ready(m)), None)

    def resume(self, token):
        """Continue a game that a server restart paused (it was paid by keys the restart forgot)."""
        with self.lock:
            self.host(token, 'resume the game')
            if self.status != 'paused':
                raise ValueError('No game is paused.')
            if self.payer()[0] != 'player':
                raise ValueError('Add your API key again first: the server forgot it when it restarted.')
            if self.hub:
                self.hub.admit(self, 'player')
            self.status, self.run = 'playing', self.run + 1
        self.save()
        self.launch()

    def humans(self, g):
        """Called by the engine once the characters are dealt (or a game resumes): the people's seats."""
        with self.lock:
            if not self.seat_map:
                tokens = [(t, p['team']) for t, p in self.people.items() if t in self.dealt]
                self.seat_map = {seat: tok for tok, seat in assign(tokens, g.players, random.Random()).items()}
            timeout = self.config['timer'] or None
            self.seats = {}
            for seat, token in self.seat_map.items():
                if token in self.people:
                    self.people[token]['seat'] = seat
                self.seats[seat] = HumanSeat(seat, timeout, away=lambda t=token: time.time() - self.seen.get(t, 0) > AWAY)
            seats = dict(self.seats)
        self.save()
        return seats

    def track(self, name, seat):
        """Note when the engine asks this seat (a person or an AI) for a turn and when it has answered, so
        the page can say how many players the table is waiting on (`progress`). The engine is untouched: only
        this seat object's `act` is wrapped."""
        act = seat.act

        async def tracked(text, request):
            key = (request.kind, request.day, request.beat, request.mode)
            with self.lock:
                a = self.asks
                # one round = every seat's turn for the same request (those choosing whom to talk to, one after
                # another, are one round); votes and public talk go one seat at a time, so each is its own
                if not a['open'] and (key != a['key'] or name in a['asked'] or request.kind == 'vote' or request.mode == 'public'):
                    a = self.asks = {'key': key, 'asked': [], 'open': set()}
                a['key'] = key
                a['asked'].append(name)
                a['open'].add(name)
            try:
                return await act(text, request)
            finally:
                with self.lock:
                    a['open'].discard(name)
        seat.act = tracked
        return seat

    def progress(self, seat, n):
        """How the round of turns in progress stands, for a seat's page: how many seats the table is waiting
        on now (`waiting`, and whether this seat is one of them), how many have had their turn this round
        (`done`) out of how many (`of`). Counts only, never names: which seats are people (the slow ones) stays
        secret. None at night and whenever nobody is being asked."""
        with self.lock:
            a = self.asks
            kind, asked, open_ = (a['key'] or (None,))[0], len(a['asked']), set(a['open'])
        if kind not in OPEN_KINDS or not open_:
            return None
        return {'kind': kind, 'waiting': len(open_), 'you': seat in open_, 'done': asked - len(open_),
                'of': asked}

    def client(self):
        """The API client for this game: the house's keys, or the host's own (never the house's then)."""
        import anthropic
        own = self.paid_by == 'player'
        if own and self.keys.get('anthropic'):
            c = anthropic.AsyncAnthropic(api_key=self.keys['anthropic'], max_retries=8, timeout=900)
        else:
            c = make_client()
        c.openai_api_key = self.keys.get('openai') if own else None
        return c

    def ledger_spent(self):
        """What the current game has spent so far (from the store, so it counts every call)."""
        if self.hub and self.game_id:
            return self.hub.store.spent(game=self.game_id)
        return 0.0

    def ledger(self):
        cap = {'house': self.settings.game_cap, 'player': self.settings.byo_game_cap}.get(self.paid_by)
        if not self.hub:
            cap = getattr(self.args, 'cap', None)
        return PlayLedger(self.id, self.game_id, self.paid_by or 'none', cap, self.hub.store if self.hub else None,
                          self.settings.daily_cap if self.hub else None, self.settings.budget_timezone,
                          self.settings.budget_period)

    def _run(self, cfg):
        try:
            result = self.runner(self, cfg)
            with self.lock:
                self.result = result
                if self.ended is None and (result or {}).get('stopped', '') and str(result['stopped']).startswith('halted'):
                    self.ended = 'host'
        except Exception as e:
            print(redact(traceback.format_exc(), self.keys.values()), flush=True)
            with self.lock:
                self.error = redact(f'{type(e).__name__}: {e}', self.keys.values())
        with self.lock:
            if self.status == 'shutdown':  # the server is stopping: the game resumes when it starts again
                return
            self.status, self.finished = 'over', time.time()
            try:
                self.final = self.finish()
            except Exception:
                traceback.print_exc()
            if self.paid_by == 'player':
                self.scrub()
        self.save()

    def scrub(self):
        """Take any trace of the host's key out of the game's logs (providers echo masked keys in errors)."""
        out = Path(self.out) if self.out else None
        keys = list(self.keys.values())
        for name in ('events.jsonl', 'transcript.md', 'result.json', 'calls.jsonl'):
            f = out / name if out else None
            if f and f.exists():
                text = f.read_text()
                clean_ = redact(text, keys)
                if clean_ != text:
                    f.write_text(clean_)
        if self.result:
            self.result = json.loads(redact(json.dumps(self.result), keys))

    def reset(self, token):
        with self.lock:
            self.host(token, 'do that')
            if self.status in ('playing', 'paused'):
                raise ValueError('A game is under way.')
            self.status, self.game, self.result, self.error, self.seats, self.final = 'lobby', None, None, None, {}, None
            self.seat_map, self.dealt = {}, set()
            for p in self.people.values():
                p['seat'] = None
        self.save()

    def end(self, token=None, why='host'):
        """End the game for everyone (the host, or nobody left watching): it halts at its next turn and
        the Grimoire is shown."""
        with self.lock:
            if token is not None:
                self.host(token, 'end the game')
            game = self.game
            if self.status == 'paused':
                self.status, self.ended, self.finished = 'over', why, time.time()
                self.error = 'The paused game has ended.'
                self.save()
                return
            if self.status != 'playing' or not game or not game.out:
                raise ValueError('No game is under way.')
            self.ended = why
            (game.out / game.STOP).touch()
            seats = list(self.seats.values())
        for seat in seats:  # anyone being waited on passes, so the game reaches its next turn now
            seat.submit({})

    # ---- views -----------------------------------------------------------------------------------
    def touch(self, token):
        if token in self.people:
            self.seen[token] = self.active = time.time()

    def lobby(self, token, base=None):
        with self.lock:
            self.touch(token)
            me = self.people.get(token) if isinstance(token, str) else None
            seat = me['seat'] if me and token in self.dealt else None
            # Match state(): a saved seat alone cannot open a game after a paused game ends.
            seated = bool(seat and ((self.game and self.game.g) or
                                   (self.final and seat in self.final['me'] and self.out)))
            n = self.config['players']
            tf, os_, mn = SETUPS[n]
            now = time.time()
            base = base or (self.links.get('friends') if self.links else None)
            invite = f'{base}/t/{self.id}' if base and self.hub else base
            names = {m[0]: m[1] for m in MODELS}
            return {
                'table': self.id, 'status': self.status, 'error': self.error, 'game': self.game_id,
                'me': None if not me else {'name': me['name'], 'team': me['team'], 'host': me['host'], 'id': me['id'],
                                           'seated': seated, 'in_game': token in self.dealt},
                'people': [{'id': p['id'], 'name': p['name'], 'host': p['host'], 'you': t == token,
                            'online': now - self.seen.get(t, 0) < 15} for t, p in self.people.items()],
                'config': self.config, 'setup': {'townsfolk': tf, 'outsiders': os_, 'minions': mn, 'demons': 1},
                'scripts': [{'key': s.key, 'name': s.name} for s in SCRIPTS.values()],
                'sizes': SIZES, 'evil_seats': evil_seats(n), 'problem': self.problem(),
                'models': [{'id': i, 'name': nm, 'elo': elo, 'seat_cost': c, 'provider': provider(i),
                            'free': self.settings.free(i) or i == 'random', 'ready': self.ready(i)}
                           for i, nm, elo, c in MODELS if i == 'random' or provider(i) in ('anthropic', 'openai')],
                'free_models': [names.get(m, m) for m in self.settings.free_models if self.settings.free(m)],
                'keys': sorted(self.keys) if me and me['host'] else [], 'paid_by': self.payer()[0],
                'caps': {'game': self.settings.game_cap, 'byo_game': self.settings.byo_game_cap},
                'timers': TIMERS, 'efforts': self.efforts(), 'max_people': MAX_PEOPLE,
                'links': {} if not me else {'friends': invite, 'host': f'{invite}#host={self.host_key}' if invite and me['host'] else None},
                'home': HOME,
            }

    def view(self, game):
        """(events, town-known dead, used ghost votes) for the current game, scanning only new events."""
        evs = list(game.events)
        with self.lock:
            src, n, dead, ghosts = self._scan
            if src is not game or n > len(evs):
                n, dead, ghosts = 0, set(), set()
            public_view(evs, n, dead, ghosts)
            self._scan = (game, len(evs), dead, ghosts)
            return evs, set(dead), set(ghosts)

    @staticmethod
    def seat_view(g, starting, seat, dead, ghosts):
        """What the seat knows about itself and the town."""
        me, start = g[seat], starting or {}
        known, bluffs, dealt = {}, [], start.get(seat)
        if 'minions' in me.memory:  # a Lunatic: what they were told as the Demon they take themselves for
            known, bluffs = dict.fromkeys(me.memory['minions'], 'Minion'), me.memory['bluffs']
        elif dealt in g.script.evil and dealt != 'Marionette':  # what the evil team was told at the start
            known = {name: 'Marionette' if c == 'Marionette' else kind(c) for name, c in start.items()
                     if name != seat and c in g.script.evil and (c != 'Marionette' or dealt in g.script.demons)}
            bluffs = g.bluffs if dealt in g.script.demons else []
        return ({'seat': seat, 'character': me.shown, 'kind': kind(me.shown), 'evil': me.thinks_evil,
                 'ability': ABILITY[me.shown], 'known': known, 'bluffs': bluffs, 'alive': seat not in dead},
                [{'name': q.name, 'alive': q.name not in dead, 'ghost': q.name not in ghosts} for q in g.players])

    def finish(self):
        """At the end of a game: the reveal, and each human seat's last view (so a restarted server can
        still show a finished game)."""
        game = self.game
        if not game or not game.g:
            return None
        evs, dead, ghosts = self.view(game)
        me = {seat: self.seat_view(game.g, game.starting, seat, dead, ghosts)[0] for seat in self.seat_map}
        players = self.seat_view(game.g, game.starting, game.g.players[0].name, dead, ghosts)[1]
        return {'reveal': self.reveal(game), 'me': me, 'players': players, 'day': game.day, 'phase': game.phase,
                'spent': round(sum(c.get('cost', 0) for c in game.calls), 2)}

    def reason(self, g):
        stopped = str((self.result or {}).get('stopped') or '')
        if g and g.reason and g.winner:
            return g.reason
        if self.ended == 'host':
            return 'The host ended the game.'
        if self.ended == 'idle':
            return 'Nobody was at the table any more, so the game was closed.'
        if stopped.startswith('budget'):
            cap = self.settings.game_cap if self.paid_by == 'house' else self.settings.byo_game_cap
            return f'The AI budget for this game (${cap:g}) ran out.'
        if stopped.startswith('seat failed'):
            return 'An AI player could not answer, so the game stopped: ' + redact(stopped[len('seat failed: '):], self.keys.values())[:300]
        return redact(stopped or self.error or '', self.keys.values()) or None

    def reveal(self, game):
        g, start = game.g, game.starting or {}
        models = game.meta.get('models', {})
        seat_of = {seat: self.people[t]['name'] for seat, t in self.seat_map.items() if t in self.people}
        return {
            'winner': g.winner, 'reason': self.reason(g),
            'seats': [{'name': q.name, 'character': q.character, 'started': start.get(q.name),
                       'shown': q.shown if q.shown != q.character else None, 'evil': q.evil,
                       'alive': q.alive, 'player': seat_of.get(q.name), 'model': models.get(q.name)}
                      for q in g.players],
            'bluffs': g.bluffs, 'red_herring': g.red_herring,
            'reads': reads(game.out, set(self.seat_map)),
        }

    def state(self, token, since):
        with self.lock:
            p = self.person(token)
            self.touch(token)
            seat, game = (p['seat'] if token in self.dealt else None), self.game
            final = self.final
        if game and game.g and seat:
            evs, dead, ghosts = self.view(game)
            g = game.g
            me, players = self.seat_view(g, game.starting, seat, dead, ghosts)
            day, phase = game.day, game.phase
            spent = round(sum(c.get('cost', 0) for c in game.calls), 2)
        elif seat and final and seat in final['me'] and self.out:
            evs = self.logged_events()
            me, players, day, phase, spent = final['me'][seat], final['players'], final['day'], final['phase'], final['spent']
        else:
            return {'status': self.status, 'seated': False, 'error': self.error, 'table': self.id}
        events = []
        for ev in evs[since:]:
            if ev['kind'] == 'thinking' or not visible(ev, seat):
                continue
            text = render(ev, seat, set(ev['dead']))
            if text is None:
                continue
            events.append({'seq': ev['seq'], 'kind': ev['kind'], 'day': ev['day'], 'phase': ev['phase'],
                           'text': text.strip(), 'data': ev['data'], 'private': ev['to'] != 'public'})
        human = self.seats.get(seat) if game else None
        req = human.pending if human else None
        over = self.status == 'over' or bool(game and game.g and game.g.winner)
        out = {
            'status': self.status, 'seated': True, 'table': self.id, 'game': self.game_id, 'run': self.run, 'now': time.time(),
            'next': len(evs), 'events': events, 'me': me, 'players': players, 'day': day, 'phase': phase,
            'pending': None if req is None else {
                'turn': human.turn, 'kind': req.kind, 'prompt': req.prompt, 'n_targets': req.n_targets,
                'options': req.options, 'characters': req.characters, 'optional': req.optional, 'alive': req.alive, 'mode': req.mode, 'beat': req.beat,
                'deadline': human.deadline, 'words': WORDS['vote' if req.kind == 'vote' else
                                                           'defense' if req.kind == 'defense' else 'beat'],
                'whisper_words': WORDS['whisper']},
            'script': self.config['script'], 'rounds': game.private_rounds(max(day, 1)) if game else None, 'waiting': req is None and not over, 'timer': self.config['timer'],
            'progress': self.progress(seat, len(players)) if game and not over else None,
            'spent': spent, 'paid_by': self.paid_by, 'over': over, 'error': self.error, 'host': p['host'], 'home': HOME,
        }
        if over:
            out['reveal'] = (final or {}).get('reveal') or (self.reveal(game) if game and game.g else None)
        return out

    def logged_events(self):
        f = Path(self.out) / 'events.jsonl'
        if not f.exists():
            return []
        evs = []
        for line in f.read_text().splitlines():
            try:
                evs.append(json.loads(line))
            except ValueError:
                pass
        return evs

    def act(self, token, body):
        with self.lock:
            p = self.person(token)
            self.touch(token)
            human = self.seats.get(p['seat']) if token in self.dealt and self.status == 'playing' else None
        req = human.pending if human else None
        if not req:
            raise ValueError('It is not your turn.')
        action = clean(body.get('action') or {})
        if req.kind != 'vote':  # the engine takes emoji out of everything said: don't let a message vanish that way
            for text in (action['say'], action['gossip'] or '', action['ask_storyteller'] or '',
                         *(w['text'] for w in action['whispers'])):
                if text.strip() and not plain(text):
                    raise ValueError('Emoji are taken out of messages at this table: say it in words.')
        if not human.submit(action, body.get('turn')):
            raise ValueError('That turn has passed.')

    def rules(self):
        script = SCRIPTS[self.config['script']]
        return {'script': script.name, 'text': player_system(self.config['players'], script=script), 'claims': script.fields,
                'characters': [{'name': c, 'kind': kind(c), 'ability': ABILITY[c]} for c in script.all]}

    def transcript(self, token):
        """The whole game with every seat's reasoning, once it is over."""
        self.person(token)
        out = Path(self.out) if self.out else None
        if self.status != 'over' or not out or not (out / 'transcript.md').exists():
            raise ValueError('The chronicle opens when the game is over.')
        return (out / 'transcript.md').read_text()


def run_game(table, cfg):
    """Play one game for the table (in its game thread); a game with a checkpoint continues from it."""
    from ..runner import Shared, play_one
    args = argparse.Namespace(**{**vars(table.args), 'players': str(cfg['players']), 'model': cfg['good_model'],
                                 'good_model': cfg['good_model'], 'evil_model': cfg['evil_model'],
                                 'characters': None, 'probes': cfg.get('probes', False), 'seat_model': None,
                                 'effort': cfg.get('effort') or getattr(table.args, 'effort', None) or 'high',
                                 'script': cfg.get('script', 'tb'), 'referee': cfg.get('referee')})
    out = Path(cfg['out'])
    if out.exists() and not (out / 'checkpoint.pkl').exists():
        shutil.rmtree(out)  # it never reached its first dusk: start it again
    out.parent.mkdir(parents=True, exist_ok=True)

    def serve_(game):
        make = game.seat_factory  # called once per seat when the characters are dealt (or the game resumes)
        game.seat_factory = lambda name, team: table.track(name, make(name, team))
        with table.lock:
            table.game = game

    async def go():
        os.environ.setdefault('ANTHROPIC_WORKSPACE_ID', args.workspace)
        env = Shared(table.client(), table.ledger(), limiter(args.concurrency))
        return await play_one(args, cfg['seed'], out, env, humans=table.humans, serve=serve_)
    return asyncio.run(go())
