"""A stdio MCP server that gives one player model its seat's world tracker: the process behind the logic tool.

    python -m clocktower.solver.tool_server --dir <game>/solver/<seat> --seat <name> --players A,B,C,...
                                            [--read-only [--upto FACTS,CLAIMS]] [--max-calls N]

It offers four tools (TOOLS, formula.TOOL_NAMES): ask, for questions written as formulas (formula.py), and the three
claim tools add_claims, withdraw_claim and list_claims; any other tool is refused even if the client calls it. An ask
answer lists, for a formula that is possible but not certain, every story of each side with what it forces (holds_if
and fails_if, stories.py), and ask also takes `which` and `suppose` (formula.py, suppose.py). `trust` is refused in
favour of the what-ifs honest_if_good and assume_honest; ask takes a purpose (and for_decision), both echoed first in
the answer and logged; withdraw_claim takes a reason. The seat's tracker is live (`game_goes_on`): a seat is only asked
while the game goes on, so the facts that hold once the game goes on are applied at once.

Claude Code starts it as a child process (`--mcp-config`) on every turn and speaks JSON-RPC to it, one
JSON message per line on stdin and stdout. Only the part of the Model Context Protocol a tool server
needs is implemented (initialize, ping, tools/list, tools/call), by hand, so the server has no
dependency beyond the solver and starts in a few tens of milliseconds.

The state is kept in files in the seat's directory, never in this process (a new one starts each turn):

- `seat.json`: the seat's name, the players in seat order and the character it was told (the harness)
- `events.jsonl`: hard facts, the seat's own information and the public events, written only by the
  harness (`seat_files.sync_seat`)
- `claims.jsonl`: soft facts, appended only by this server when the model enters or withdraws a claim
- `tool_calls.jsonl`: every tool call, with its arguments, the answer and the time taken (read back by
  merged_transcript.py, and for analysis)

The model can only enter claims and ask queries; it cannot add hard facts, name a file, or reach anything
outside this directory. Before each call the server rereads the two fact files and brings its tracker up
to date (rebuilding it from both files on the first call of a process, or if the files changed other than
by appending). Answers are compact JSON with a bounded size; errors come back as text that says how to fix
the call. With --read-only (used for the belief probes, which must not change the game's state) the
claim tools are refused but the tool list is identical, so the probe reuses the seat's prompt cache. A probe
runs beside the game, whose next turns may add facts and claims to the files while it runs; --upto (the line
counts when the probe was asked, seat_files.cut) keeps the probe's tracker at what the seat knew then.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from ..characters import ALL
from . import formula
from .rules import InputError
from .tracker import TRUST_RENAMED, WorldTracker

SERVER_NAME = 'tracker'          # Claude Code names the tools mcp__tracker__<tool>
PROTOCOL_VERSIONS = ('2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05')
MAX_CALLS = 8                    # tool calls per process, i.e. per model turn
MAX_ANSWER = 6000                # characters; no answer at 12 players comes near it (see the tests)
NAME_KEYS = ('seat', 'player', 'executed', 'dies_at_night')  # the last two: supposed events (suppose)
NAME_LIST_KEYS = ('players', 'trust', 'assume_honest', 'honest_if_good')
CHARACTER_KEYS = ('character', 'not_character', 'in_play', 'role')
BOOL_KEYS = ('yes', 'drunk', 'sober', 'poisoned', 'demon', 'value', 'no_execution', 'nobody_dies_at_night',
             'game_goes_on')
INT_KEYS = ('night', 'number', 'id', 'limit', 'max_size')
EXAMPLES = {
    'add_claims': '{"claims": [{"seat": "Blair", "character": "Empath"}, '
                  '{"seat": "Blair", "info": {"role": "Empath", "night": 2, "number": 1}}]}',
    'withdraw_claim': '{"id": 3, "reason": "entered wrongly"}',
    'list_claims': '{}',
    'ask': '{"purpose": "Can that player be the Demon?", "operator": "possible", "formula": {"seat": "Blair", '
           '"demon": true}}',
}
TOOLS = formula.TOOL_NAMES      # the tools offered: ask and the three claim tools
WITHDRAW_REASONS = ('entered wrongly', 'admitted false')


def example(tool, me=None, players=()):
    """EXAMPLES[tool] for seat `me`: a player the example names who is the seat itself (a seat enters no claims about
    itself, and trusting itself means nothing) is replaced by the first other player the example does not name."""
    text = EXAMPLES[tool]
    if me and f'"{me}"' in text:
        spare = next((p for p in players if p != me and f'"{p}"' not in text), None)
        if spare:
            text = text.replace(f'"{me}"', f'"{spare}"')
    return text


class NotReady(Exception):
    """The seat has no facts yet (before its intro)."""


class LimitReached(InputError):
    """The tool calls of this turn are used up."""


def _lines(path):
    """The complete lines of a JSONL file (a line still being written, without its newline, is left out)."""
    try:
        data = path.read_text()
    except FileNotFoundError:
        return []
    lines = data.split('\n')
    return [x for x in lines[:-1] if x.strip()]


class SeatState:
    """The seat's tracker, kept in step with the files in its directory. `upto` = (fact lines, claim lines):
    read only the first so many lines of each file (a belief probe: what the seat knew when it was asked)."""

    def __init__(self, folder, seat, players, upto=None):
        self.dir, self.seat, self.players = Path(folder), seat, list(players)
        self.upto = tuple(upto) if upto else None
        self.tracker = None
        self.ev_lines, self.cl_lines = [], []
        self.ids = {}          # claim id in the file (what the model sees) -> id in the tracker
        self.back = {}         # tracker id -> file id
        self.last_id = 0       # the highest claim id in the file
        self.rebuilt = False
        self.rebuild_seconds = 0.0

    def sync(self):
        """Bring the tracker up to date with the files (cheap when only new events were appended)."""
        self.rebuilt = False
        ev = _lines(self.dir / 'events.jsonl')
        cl = _lines(self.dir / 'claims.jsonl')
        if self.upto:
            ev, cl = ev[:self.upto[0]], cl[:self.upto[1]]
        if (self.tracker is None or ev[:len(self.ev_lines)] != self.ev_lines or cl != self.cl_lines):
            return self.rebuild(ev, cl)
        for line in ev[len(self.ev_lines):]:
            self._event(line)
            self.ev_lines.append(line)

    def rebuild(self, ev, cl):
        t0 = time.perf_counter()
        try:
            seat = json.loads((self.dir / 'seat.json').read_text())
        except FileNotFoundError:
            raise NotReady() from None
        if seat.get('me') != self.seat or list(seat.get('players') or []) != self.players:
            raise RuntimeError(f'seat.json is for {seat.get("me")!r} with players {seat.get("players")}, '
                               f'not for {self.seat!r} with {self.players}')
        self.tracker = WorldTracker(self.players, self.seat, seat['character'])
        self.tracker.claim_label = lambda c: f'#{self.back.get(c["id"], "?")}'  # answers name claims by their file id
        self.tracker.game_goes_on = True  # a seat is only asked while the game goes on
        self.ev_lines, self.cl_lines, self.ids, self.back, self.last_id = [], [], {}, {}, 0
        for line in cl:
            op = json.loads(line)
            while len(self.ev_lines) < min(op.get('after_events', 0), len(ev)):
                self._event(ev[len(self.ev_lines)])
                self.ev_lines.append(ev[len(self.ev_lines)])
            self._replay(op)
            self.cl_lines.append(line)
        for line in ev[len(self.ev_lines):]:
            self._event(line)
            self.ev_lines.append(line)
        self.rebuilt = True
        self.rebuild_seconds = time.perf_counter() - t0

    def _event(self, line):
        e = json.loads(line)
        e.pop('src', None)
        self.tracker.add_event(e)

    def _replay(self, op):
        if op.get('op') == 'add':
            self.last_id = max(self.last_id, op.get('id', 0))
            try:
                tid = self.tracker.add_claim(op['claim'])['id']
            except InputError as e:  # cannot happen unless the files were edited by hand
                print(f'tool_server: claim {op.get("id")} skipped on rebuild: {e}', file=sys.stderr)
                return
            self.ids[op['id']], self.back[tid] = tid, op['id']
        elif op.get('op') == 'withdraw' and op.get('id') in self.ids:
            self.tracker.withdraw_claim(self.ids[op['id']])
        elif op.get('op') == 'admit' and op.get('of') in self.ids:
            self.last_id = max(self.last_id, op.get('id', 0))
            try:
                tid = self.tracker.add_admission(self.ids[op['of']])['id']
            except InputError as e:  # cannot happen unless the files were edited by hand
                print(f'tool_server: admission {op.get("id")} skipped on rebuild: {e}', file=sys.stderr)
                return
            self.ids[op['id']], self.back[tid] = tid, op['id']

    # ---- claims, written to claims.jsonl ---------------------------------------------------------
    def _append(self, op):
        op['time'] = round(time.time(), 3)
        line = json.dumps(op)
        with (self.dir / 'claims.jsonl').open('a') as f:
            f.write(line + '\n')
        self.cl_lines.append(line)

    def add_claims(self, claims):
        """Enter a list of claims, all or nothing. A claim identical to one on file (and still in force), or to an
        earlier one in the same list, is not entered again and is reported as such, so a list sent again cannot make
        duplicates. If any claim is refused, none of the list is entered, and the refusal names that claim and says
        why."""
        if not isinstance(claims, list) or not claims:
            raise InputError('"claims" must be a list of one or more claims')
        on_file = {claim_key(c): (self.back[c['id']], c) for c in self.tracker.claims
                   if c['active'] and c['id'] in self.back}
        new, repeated, in_list = [], [], {}
        try:
            for i, c in enumerate(claims, 1):
                try:
                    if not isinstance(c, dict):
                        raise InputError('each claim is an object with "seat" and "character" or "info"')
                    c = {k: v for k, v in c.items() if k in ('seat', 'character', 'info')}
                    if c.get('seat') == self.seat:
                        raise InputError(f'it is about {self.seat}, who is you; claims are about other players, and '
                                         'your own information is already known')
                    key = claim_key(c)
                    if key in on_file:
                        repeated.append(claim_text(*on_file[key]) + ' (already on file, not entered again)')
                        continue
                    if key in in_list:
                        repeated.append(f'claim {i} repeats claim {in_list[key]} of this list (entered once)')
                        continue
                    new.append((self.tracker.add_claim(c)['id'], c))
                    in_list[key] = i
                except InputError as e:
                    raise InputError(f'claim {i} of {len(claims)} refused: {e}. That claim was: {_short(c)}. Nothing '
                                     'from this call was entered (a list is entered whole or not at all): fix that '
                                     'claim and send the list again; claims already on file are skipped, so sending '
                                     'them again is harmless') from None
        except InputError:
            for tid, _ in new:  # not on file: withdrawn here, and never shown (list_claims shows only claims on file)
                self.tracker.withdraw_claim(tid)
            raise
        entered = []
        for tid, c in new:
            fid = self.last_id = self.last_id + 1
            self.ids[fid], self.back[tid] = tid, fid
            self._append({'op': 'add', 'id': fid, 'claim': c, 'after_events': len(self.tracker.events)})
            entered.append(claim_text(fid, c))
        out = {'entered': entered}
        if repeated:
            out['already_on_file'] = repeated
        return out

    def withdraw(self, fid, reason=None):
        """reason "entered wrongly": the claim stops counting (plain withdrawal). reason "admitted false": its player
        said it was not true; the claim stays on file and the admission is entered as a statement of that player, with
        its own switch (WorldTracker.add_admission)."""
        if reason not in WITHDRAW_REASONS:
            raise InputError('"reason" is required: "entered wrongly" (you entered the claim by mistake: it stops '
                             'counting) or "admitted false" (its player said it was not true: the claim stays, and the '
                             'admission is entered as that player\'s statement)')
        if fid not in self.ids:
            raise InputError(f'no claim #{fid!r}; list_claims shows the ids')
        if reason == 'entered wrongly':
            self.tracker.withdraw_claim(self.ids[fid])
            self._append({'op': 'withdraw', 'id': fid})
            c = next(c for c in self.tracker.claims if c['id'] == self.ids[fid])
            return {'withdrawn': claim_text(fid, c)}
        tid = self.tracker.add_admission(self.ids[fid])['id']
        new = self.last_id = self.last_id + 1
        self.ids[new], self.back[tid] = tid, new
        self._append({'op': 'admit', 'id': new, 'of': fid, 'after_events': len(self.tracker.events)})
        c = next(c for c in self.tracker.claims if c['id'] == tid)
        return {'entered': claim_text(new, c, self.tracker)}

    def list_claims(self):
        out = []
        for c in self.tracker.claims:
            if c['id'] not in self.back:  # part of a refused list: never on file
                continue
            text = claim_text(self.back[c['id']], c, self.tracker)
            out.append(text if c['active'] else text + ' (withdrawn)')
        return {'claims': out or ['none yet']}


def _short(obj, limit=300):
    try:
        text = json.dumps(obj)
    except (TypeError, ValueError):
        text = repr(obj)
    return text if len(text) <= limit else text[:limit - 3] + '...'


def claim_key(c):
    """What makes two claims the same: the player and what they claimed, as the tracker stores it (an info claim
    stands for its role too), with the two players of a pair result in either order."""
    if isinstance(c.get('info'), dict):
        info = dict(c['info'])
        if isinstance(info.get('players'), list) and all(isinstance(x, str) for x in info['players']):
            info['players'] = sorted(info['players'])
        body = {'info': info}
    else:
        body = {'character': c.get('character')}
    return json.dumps({'seat': c.get('seat'), **body}, sort_keys=True, default=str)


def claim_text(fid, c, tracker=None):
    """'#3 Blair: Empath, night 2, number 1' / '#1 Blair: Empath' / '#5 Blair: says #3 was false'."""
    if 'admits_false' in c:
        return f'#{fid} {c["seat"]}: {tracker.claim_what(c) if tracker else "says a claim was false"}'
    if 'info' in c and isinstance(c['info'], dict):
        info = dict(c['info'])
        role, night = info.pop('role', '?'), info.pop('night', '?')
        rest = ', '.join(f'{k} {json.dumps(v)}' for k, v in info.items())
        return f'#{fid} {c["seat"]}: {role}, night {night}' + (f', {rest}' if rest else '')
    return f'#{fid} {c["seat"]}: {c.get("character")}'


# ---- arguments: forgiving about case and decoration, strict about meaning ------------------------
class Normalizer:
    def __init__(self, players):
        self.names = {p.lower(): p for p in players}
        self.chars = {c.lower(): c for c in ALL}

    def name(self, x):
        if not isinstance(x, str):
            return x
        s = x.strip().strip('"\'').strip()
        for tail in (' (you)', ' (dead)'):
            if s.lower().endswith(tail):
                s = s[:-len(tail)].strip()
        return self.names.get(s.lower(), s)

    def character(self, x):
        if not isinstance(x, str):
            return x
        s = x.strip()
        if s.lower().startswith('the '):
            s = s[4:]
        return self.chars.get(s.lower(), s)

    def __call__(self, obj, key=None):
        if isinstance(obj, dict):
            return {k: self(v, k) for k, v in obj.items()}
        if isinstance(obj, list):
            if key == 'trust' and len(obj) == 1 and isinstance(obj[0], str) and obj[0].strip().lower() in ('all', 'good'):
                return obj[0].strip().lower()  # ["good"] means "good"
            if key == 'honest_if_good' and len(obj) == 1 and isinstance(obj[0], str) and _word(obj[0]) == 'all':
                return 'all'  # ["all"] means "all"
            if key in NAME_LIST_KEYS:
                return [self.name(x) for x in obj]
            if key == 'executed':  # executions compared: names, and "nobody" for a day without one
                return ["nobody" if isinstance(x, str) and _word(x) == "nobody" else self.name(x) for x in obj]
            return [self(x, key if key in ('claims', 'assume') else None) for x in obj]
        if key in NAME_KEYS:
            return self.name(obj)
        if key == 'trust' and isinstance(obj, str):
            s = obj.strip().lower()
            return s if s in ('all', 'good') else [self.name(obj)]
        if key == 'honest_if_good' and isinstance(obj, str):
            return 'all' if _word(obj) == 'all' else [self.name(obj)]  # also "all" sent with quotes inside it
        if key == 'assume_honest' and isinstance(obj, str):
            return obj if _word(obj) == 'all' else [self.name(obj)]  # "all" is refused with advice (parse_honesty)
        if key == 'reason' and isinstance(obj, str):
            return ' '.join(obj.strip().lower().replace('_', ' ').split())
        if key in CHARACTER_KEYS:
            return self.character(obj)
        if key in BOOL_KEYS and isinstance(obj, str) and obj.strip().lower() in ('true', 'false'):
            return obj.strip().lower() == 'true'
        if key in INT_KEYS and isinstance(obj, str) and obj.strip().lstrip('#').isdigit():
            return int(obj.strip().lstrip('#'))
        return obj


def _word(x):
    return x.strip().strip('"\'').strip().lower()


def check_args(args):
    """Readable refusals for the shapes the tracker would only reject with a Python error."""
    assume = args.get('assume')
    if assume is not None:
        if not isinstance(assume, list):
            raise InputError('"assume" must be a list of hypotheses, e.g. [{"seat": "Blair", "drunk": false}]')
        for h in assume:
            if not isinstance(h, dict) or not ('seat' in h or 'in_play' in h):
                raise InputError(f'cannot read hypothesis {json.dumps(h)}: each is an object with "seat" (or '
                                 '"in_play") and one property, e.g. {"seat": "Blair", "sober": true}')
            if 'seat' in h and not any(k in h for k in ('character', 'not_character', 'alignment', 'demon', 'drunk',
                                                         'poisoned', 'sober')):
                raise InputError(f'hypothesis {json.dumps(h)} says nothing about {h["seat"]}: add one of character, '
                                 'not_character, alignment, demon, drunk, poisoned (with night), sober')
            if 'poisoned' in h and 'night' not in h:
                raise InputError(f'hypothesis {json.dumps(h)} needs "night": poisoned is per night')
    if 'trust' in args:
        raise InputError(f'unknown argument "trust": {TRUST_RENAMED}')


def run_tool(state, tool, args, read_only=False):
    """One tool call on a synced SeatState: (answer dict, solver seconds). A tool not in TOOLS is refused."""
    t = state.tracker
    if tool not in TOOLS:
        raise InputError(f'unknown tool {tool!r}; the tools are {", ".join(TOOLS)}')
    if tool != 'ask':  # ask reads its own arguments (formula.run_ask), with messages about formulas
        check_args(args)
    if tool in ('add_claims', 'withdraw_claim') and read_only:
        raise InputError('claims cannot be changed here (this question is outside the game); the queries work')
    t0 = time.perf_counter()
    if tool == 'add_claims':
        out = state.add_claims(args.get('claims'))
    elif tool == 'withdraw_claim':
        out = state.withdraw(args.get('id'), args.get('reason'))
    elif tool == 'list_claims':
        out = state.list_claims()
    else:
        out = formula.run_ask(t, args)  # already the player's answer; a FormulaError is an InputError
    return out, time.perf_counter() - t0


def explain(tool, err, players, me=None):
    """A readable error that says how to fix the call; its example never names the seat itself as a claimant or as
    trusted (`me`)."""
    msg = str(err) if not isinstance(err, KeyError) else f'missing {err}'
    msg = msg.replace('claims are for other seats (your own facts are events)',
                      'claims are about other players; your own information is already known')
    hint = ''
    low = msg.lower()
    if 'unknown player' in low:
        hint = f' The players are: {", ".join(players)}.'
    elif 'unknown character' in low or 'not a character' in low or 'character on the script' in low:
        hint = f' The characters are: {", ".join(ALL)}.'
    if tool in EXAMPLES and not isinstance(err, LimitReached):
        own = getattr(err, 'example', None)  # a call that fits the error and the seat's state (a refused suppose list)
        hint += f' Example of a valid {tool} call: {json.dumps(own) if own else example(tool, me, players)}'
    return f'Error: {msg}.{hint}'


class Server:
    def __init__(self, folder, seat, players, read_only=False, max_calls=MAX_CALLS, upto=None):
        self.state = SeatState(folder, seat, players, upto)
        self.seat, self.players = seat, list(players)
        self.read_only, self.max_calls, self.calls = read_only, max_calls, 0
        self.norm = Normalizer(players)
        specs = formula.tool_specs(players, seat)
        assert [s['name'] for s in specs] == list(TOOLS)
        self.specs = [{'name': s['name'], 'description': s['description'], 'inputSchema': s['input_schema']}
                      for s in specs]

    # ---- JSON-RPC ---------------------------------------------------------------------------------
    def handle(self, msg):
        """The reply to one message (None for a notification)."""
        if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0' or not isinstance(msg.get('method'), str):
            return _error(msg.get('id') if isinstance(msg, dict) else None, -32600, 'invalid request')
        method, mid, params = msg['method'], msg.get('id'), msg.get('params') or {}
        if 'id' not in msg:  # notifications (initialized, cancelled, ...) need no reply
            return None
        if method == 'initialize':
            asked = params.get('protocolVersion')
            return _result(mid, {'protocolVersion': asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[1],
                                 'capabilities': {'tools': {'listChanged': False}},
                                 'serverInfo': {'name': 'clocktower-tracker', 'version': '1'}})
        if method == 'ping':
            return _result(mid, {})
        if method == 'tools/list':
            return _result(mid, {'tools': self.specs})
        if method == 'tools/call':
            text, is_error = self.call(params.get('name'), params.get('arguments'))
            return _result(mid, {'content': [{'type': 'text', 'text': text}], 'isError': is_error})
        return _error(mid, -32601, f'method not found: {method}')

    def call(self, tool, args):
        t0 = time.perf_counter()
        self.calls += 1
        raw = args
        solver_s, rebuilt = None, False
        try:
            if self.calls > self.max_calls:
                raise LimitReached(f'the tool limit for this turn is reached ({self.max_calls} calls); give your '
                                   'reply now. The tools are available again next turn')
            if not isinstance(args, (dict, type(None))):
                raise InputError('the arguments must be a JSON object')
            args = self.norm(args or {})
            try:
                self.state.sync()
            except NotReady:
                raise InputError('the tracker has no information yet (the game has not started for you); try '
                                 'again next turn') from None
            rebuilt = self.state.rebuilt
            out, solver_s = run_tool(self.state, tool, args, self.read_only)
            text, is_error = json.dumps(out), False
            if len(text) > MAX_ANSWER:
                text = text[:MAX_ANSWER] + ' ... (answer cut: ask a narrower question)'
        except (InputError, KeyError, TypeError, ValueError, AttributeError) as e:
            text, is_error = explain(tool, e, self.players, self.seat), True
        except Exception as e:  # never let one bad call end the server
            text, is_error = f'Error: the tracker failed on this call ({type(e).__name__}); try another question.', True
            print(f'tool_server: {type(e).__name__}: {e}', file=sys.stderr)
        self.log(tool, raw, text, is_error, time.perf_counter() - t0, solver_s, rebuilt)
        return text, is_error

    def log(self, tool, args, text, is_error, seconds, solver_s, rebuilt):
        st, t = self.state, self.state.tracker
        framing = args if isinstance(args, dict) else {}
        rec = {'time': datetime.now(timezone.utc).isoformat(timespec='milliseconds'), 'pid': os.getpid(),
               'call': self.calls, 'tool': tool, 'purpose': framing.get('purpose'),
               'for_decision': framing.get('for_decision'), 'arguments': args, 'answer': text, 'error': is_error,
               'seconds': round(seconds, 4), 'solver_seconds': round(solver_s, 4) if solver_s is not None else None,
               'rebuilt': rebuilt, 'rebuild_seconds': round(st.rebuild_seconds, 4) if rebuilt else None,
               'events': len(t.events) if t else 0,
               'claims': sum(1 for c in t.claims if c['active']) if t else 0, 'read_only': self.read_only}
        try:
            st.dir.mkdir(parents=True, exist_ok=True)
            with (st.dir / 'tool_calls.jsonl').open('a') as f:
                f.write(json.dumps(rec) + '\n')
        except OSError as e:
            print(f'tool_server: cannot log: {e}', file=sys.stderr)

    def serve(self, stdin=None, stdout=None):
        stdin = stdin or sys.stdin.buffer
        stdout = stdout or sys.stdout.buffer
        while True:
            line = stdin.readline()
            if not line:
                return
            if not line.strip():
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                reply = _error(None, -32700, 'parse error')
            else:
                if isinstance(msg, list):  # a batch (older protocol versions)
                    reply = [r for r in (self.handle(m) for m in msg) if r is not None] or None
                else:
                    reply = self.handle(msg)
            if reply is not None:
                stdout.write(json.dumps(reply).encode() + b'\n')
                stdout.flush()


def _result(mid, result):
    return {'jsonrpc': '2.0', 'id': mid, 'result': result}


def _error(mid, code, message):
    return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': code, 'message': message}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--dir', required=True, help='the seat directory, <game>/solver/<seat>')
    ap.add_argument('--seat', required=True)
    ap.add_argument('--players', required=True, help='all players in seat order, comma-separated')
    ap.add_argument('--read-only', action='store_true', help='refuse the claim tools (belief probes)')
    ap.add_argument('--max-calls', type=int, default=MAX_CALLS)
    ap.add_argument('--upto', metavar='FACTS,CLAIMS',
                    help='with --read-only: use only the first FACTS lines of events.jsonl and CLAIMS lines of '
                         'claims.jsonl (a belief probe sees what the seat knew when it was asked, even while the game '
                         'goes on)')
    a = ap.parse_args(argv)
    players = [p for p in a.players.split(',') if p]
    if a.seat not in players or len(set(players)) != len(players):
        ap.error(f'--seat {a.seat!r} must be one of the distinct --players')
    if Path(a.dir).name != a.seat or any(x in a.seat for x in ('/', '\\', '..')) or a.seat.startswith('.'):
        ap.error('--dir must be the seat\'s own directory, named after the seat')
    upto = None
    if a.upto is not None:
        try:
            upto = tuple(int(x) for x in a.upto.split(','))
        except ValueError:
            upto = ()
        if len(upto) != 2 or min(upto) < 0 or not a.read_only:
            ap.error('--upto takes two whole numbers, FACTS,CLAIMS, and needs --read-only')
    try:
        Server(a.dir, a.seat, players, a.read_only, a.max_calls, upto).serve()
    except KeyboardInterrupt:  # Claude Code ends its MCP servers with SIGINT
        pass


if __name__ == '__main__':
    main()
