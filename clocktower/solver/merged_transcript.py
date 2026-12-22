"""A game's transcript with the logic tool's calls put where they were made.

    python -m clocktower.solver.merged_transcript GAME_DIR    # write them again (the game writes them when it ends)

The game writes transcript.md (game.py, render.py): each turn's thinking is one block, and nothing of the tool shows.
When a game in which a team had the tool ends or stops, cli.play_one calls `write`, which puts two more files beside it,
to make the effect of the tool easier to see: tool_calls.jsonl, all players' tool calls in one file in the order of
time, and transcript-with-tool.md. transcript-with-tool.md holds every line of transcript.md in the same order
(rendered again from events.jsonl, as Game.restore writes transcript.md) and only adds lines: inside the thinking of
each turn that called the tool, at the place where the model made the call, the question (the player's words in
`purpose`, the decision it was for, the arguments as sent and how the tool read them) with the answer in one line and
the full answer folded below it (<details>); one line per claim entered or withdrawn; the attempts of a turn that were
discarded and retried, marked as such; a note at every turn whose placement the records do not settle; and a short
header.

Where it all comes from. Nothing under sessions/ (Claude Code's session transcripts, which hold the account's email
address) is ever read: every read goes through `_read`, which refuses such a path.

- events.jsonl: the engine log. A turn's thinking is its `thinking` event (written right after the turn, game.ask),
  whose text is the last attempt's thinking and the text beside its reply.
- calls.jsonl: one record per model call, i.e. per attempt. A turn is a player's records from attempt 0 to its last
  attempt; the transcript shows the last attempt's thinking, the earlier ones were discarded. A record of a turn with
  the tool has `tool_calls` (in order, each with the index of the API request that made it) and `requests` (the tools
  each request called); its `thinking` is the turn's thinking blocks joined by a newline (llm_claude_code.Run).
- conversations/<player>.json: the seat's committed turns as the model wrote them, one assistant message per turn,
  its content blocks in order (thinking, tool calls, the reply). Where a message matches its call record (the same
  thinking, the same tool calls), the place of every call is exact.
- solver/<player>/tool_calls.jsonl: the tool server's answers (the call record keeps only their length). Matched to
  the call records by tool and arguments in order, one server process per attempt (a `pid` with calls numbered from 1),
  and for a committed turn within the time of that turn. A line that matches no record (the turn a resume from a
  checkpoint discarded, which the restored calls.jsonl no longer holds) is not shown in the game; the end of the file
  lists it.

Placement without a matching conversation message (a discarded attempt, or a game without conversation files): Claude
Code's summarized thinking blocks end with a blank line and are joined by a newline, so the record's thinking splits
at three newlines into one part per thinking block, and a request's thinking comes first in it. With one part per
request the place of every call follows. With fewer parts some request had no thinking and the record does not say
which: the turn says so (the first part is put before the first request's calls and the others before the last
requests' calls).

`merged_tool_calls(game)` gives all players' tool-log lines in one list, in the order of time, with the player, the
day, the line in the seat's own file and whether the call was played; [#n] in the transcript is the n-th of them, the
n-th line of tool_calls.jsonl.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePath

from ..render import render

TOOL_PREFIX = 'mcp__tracker__'  # Claude Code's name for the tool server's tools (tool_server.SERVER_NAME 'tracker')
CLAIM_TOOLS = ('add_claims', 'withdraw_claim', 'list_claims')
LINE = 420          # characters of a one-line answer at most
Q = '    > '        # the transcript's prefix of a thinking line (render.render)
QX = '    > ✗ '     # the same inside a discarded attempt


class NoTool(Exception):
    """The game was played without the logic tool: there is nothing to merge."""


# ---- reading (never under sessions/) ---------------------------------------------------------------------------------
def _read(game, rel):
    """The text of GAME/rel, or None if there is no such file. Refuses any path under a sessions/ folder."""
    if 'sessions' in PurePath(rel).parts:
        raise PermissionError(f'refusing to read {rel}: nothing under sessions/ is read')
    path = Path(game) / rel
    return path.read_text() if path.is_file() else None


def _jsonl(game, rel):
    text = _read(game, rel)
    return [json.loads(x) for x in text.splitlines() if x.strip()] if text else []


def _epoch(iso):
    return datetime.fromisoformat(iso).timestamp()


@dataclass
class ToolLine:
    """One line of solver/<seat>/tool_calls.jsonl."""
    seat: str
    line: int                 # 1-based, in the seat's file
    rec: dict
    t: float                  # its time (epoch seconds)
    number: int = 0           # 1-based place in merged_tool_calls (the [#n] of the transcript)
    status: str = 'in no call record'
    day: int | None = None


@dataclass
class Call:
    """One tool call of an attempt: from the call record, with its tool-log line when one matched."""
    name: str
    input: object
    request: int | None
    line: ToolLine | None = None
    after: int = 0            # the thinking blocks of the attempt that come before it


@dataclass
class Attempt:
    index: int                # calls.jsonl line, 0-based
    rec: dict
    calls: list = field(default_factory=list)
    how: str = ''             # 'conversation', 'split', 'uncertain' or '' (no tool call)
    note: str = ''            # why the placement is not certain
    blocks: list = field(default_factory=list)   # the attempt's thinking blocks, as the event text holds them


@dataclass
class Turn:
    player: str
    probe: bool
    attempts: list = field(default_factory=list)
    event: dict | None = None  # the turn's thinking event

    @property
    def final(self):
        return self.attempts[-1]

    @property
    def discarded(self):
        return self.attempts[:-1]

    def has_tools(self):
        return any(a.calls for a in self.attempts)


@dataclass
class Game:
    folder: Path
    config: dict
    events: list
    calls: list
    players: list
    seats: list               # the players with a solver/<seat>/ folder
    lines: dict               # seat -> [ToolLine]
    conversations: dict       # player -> [assistant message]
    turns: list = field(default_factory=list)
    merged: list = field(default_factory=list)   # every ToolLine, in the order of time
    stats: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)


def load(game_dir):
    """Read a finished game's records and match them (turns, thinking events, conversations, tool-log lines). Raises
    NoTool for a game played without the tool."""
    game = Path(game_dir)
    if not (game / 'events.jsonl').is_file():
        raise FileNotFoundError(f'{game} has no events.jsonl: not a game folder')
    config = json.loads(_read(game, 'config.json') or '{}')
    events = _jsonl(game, 'events.jsonl')
    calls = _jsonl(game, 'calls.jsonl')
    setup = next(e for e in events if e.get('kind') == 'setup')
    players = [s['name'] for s in setup['data']['seats']]
    seats = [p for p in players if (game / 'solver' / p).is_dir()]
    if not seats:
        arms = ', '.join(f'{k} {config.get(k)!r}' for k in ('good_solver', 'evil_solver') if k in config)
        raise NoTool(f'{game} was played without the logic tool ({"config.json: " + arms + "; " if arms else ""}no '
                     'solver/<player>/ folder): there is no tool call to merge, and transcript.md is the whole record')
    lines = {}
    for seat in seats:
        lines[seat] = [ToolLine(seat, i, r, _epoch(r['time'])) for i, r in
                       enumerate(_jsonl(game, f'solver/{seat}/tool_calls.jsonl'), 1)]
    conversations = {}
    for p in players:
        text = _read(game, f'conversations/{p}.json')
        if text:
            conversations[p] = [m for m in json.loads(text).get('messages') or [] if m.get('role') == 'assistant']
    g = Game(game, config, events, calls, players, seats, lines, conversations)
    g.turns = _turns(g)
    _match_events(g)
    _match_lines(g)
    _place(g)
    _number(g)
    return g


# ---- turns and their thinking events ---------------------------------------------------------------------------------
def _turns(g):
    """The players' turns from calls.jsonl, in the order of their first record: attempt 0 opens a turn, a later attempt
    belongs to the open turn of that player (a belief probe's records apart from its turns)."""
    turns, open_ = [], {}
    for i, rec in enumerate(g.calls):
        player = rec.get('label')
        if player not in g.players:
            continue
        key = (player, rec.get('kind') == 'probe')
        if rec.get('attempt', 0) == 0 or key not in open_:
            open_[key] = Turn(player, key[1])
            turns.append(open_[key])
        att = Attempt(i, rec, [Call(c.get('name'), c.get('input'), c.get('request')) for c in rec.get('tool_calls') or []])
        open_[key].attempts.append(att)
    return turns


def shown_text(rec):
    """The text of the thinking event a turn whose last attempt is `rec` leaves: its thinking and any text written
    beside the reply (llm_claude_code.ClaudeCodeConversation.send)."""
    return '\n\n'.join(filter(None, (rec.get('thinking') or '', rec.get('text') or '')))


def _match_events(g):
    """Each turn of the game (not a probe) to its thinking event: per player in order, a turn that showed thinking has
    the next event with the same text."""
    pending = {}
    for ev in g.events:
        if ev.get('kind') == 'thinking':
            pending.setdefault(ev['data'].get('player'), []).append(ev)
    for turn in g.turns:
        if turn.probe or not shown_text(turn.final.rec):
            continue
        queue = pending.get(turn.player) or []
        text = shown_text(turn.final.rec)
        k = next((j for j, ev in enumerate(queue) if ev['data'].get('text') == text), None)
        if k is None:
            g.warnings.append(f'{turn.player}: calls.jsonl line {turn.final.index + 1} has no thinking event')
            continue
        turn.event = queue.pop(k)
        del queue[:k]  # events of this player before it belong to no turn left


# ---- tool-log lines to call records ----------------------------------------------------------------------------------
def _groups(lines):
    """The lines of one seat's tool log cut into server processes (one per attempt): a pid whose calls count up from 1.
    Read-only lines (belief probes, which run beside the game) are grouped apart."""
    out = {False: [], True: []}
    for ln in lines:
        ro = bool(ln.rec.get('read_only'))
        last = out[ro][-1] if out[ro] else None
        prev = last[-1].rec if last else None
        if (last and prev.get('pid') == ln.rec.get('pid') and ln.rec.get('call') is not None
                and prev.get('call') is not None and ln.rec['call'] == prev['call'] + 1):
            last.append(ln)
        else:
            out[ro].append([ln])
    return out


def _same(calls, group):
    """Whether a record's calls are those a server process logged: the same tools with the same arguments, in order (a
    call the record left without an answer may have no line)."""
    want = [(c.name, c.input) for c in calls]
    got = [(ln.rec.get('tool'), ln.rec.get('arguments')) for ln in group]
    return got == want or (len(got) < len(want) and got == want[:len(got)])


def _window(turn, att):
    """(start, end) in epoch seconds within which a committed attempt's calls were made, from its thinking event's time
    and the attempt's latency; None when unknown."""
    if att is not turn.final or not turn.event or turn.event.get('time') is None:
        return None
    end = float(turn.event['time'])
    return end - float(att.rec.get('latency') or 0) - 5.0, end + 1.0


def _match_lines(g):
    for seat in g.seats:
        groups = _groups(g.lines[seat])
        for probe in (False, True):
            pool, start = groups[probe], 0
            for turn in (t for t in g.turns if t.player == seat and t.probe == probe):
                for att in turn.attempts:
                    if not att.calls:
                        continue
                    win = _window(turn, att)
                    fits = [j for j in range(start, len(pool)) if _same(att.calls, pool[j])]
                    timely = [j for j in fits if win is None or all(win[0] <= ln.t <= win[1] for ln in pool[j])]
                    j = (timely or fits or [None])[0]
                    if j is None:
                        g.warnings.append(f'{seat}: the tool calls of calls.jsonl line {att.index + 1} have no line in '
                                          f'solver/{seat}/tool_calls.jsonl')
                        continue
                    for c, ln in zip(att.calls, pool[j]):
                        c.line = ln
                        ln.status = ('belief probe' if probe else 'played' if att is turn.final
                                     else 'discarded attempt')
                        ln.day = att.rec.get('day')
                    start = j + 1


# ---- placement inside the thinking -----------------------------------------------------------------------------------
def _from_conversations(g):
    """For each player, the committed turns (whose last attempt ended normally) and their conversation messages paired
    in order; a message pairs with a turn only if its thinking and tool calls are the record's."""
    out = {}
    for player, msgs in g.conversations.items():
        k = 0
        for turn in (t for t in g.turns if t.player == player and not t.probe):
            rec = turn.final.rec
            if rec.get('stop') != 'end_turn':
                continue
            for j in range(k, len(msgs)):
                if _message_fits(msgs[j], rec):
                    out[id(turn)] = msgs[j]
                    k = j + 1
                    break
    return out


def _message_blocks(msg):
    """(thinking texts, [(tool name, input, thinking blocks before it)]) of an assistant message, in order."""
    thinking, tools = [], []
    for b in msg.get('content') or []:
        if not isinstance(b, dict):
            continue
        if b.get('type') == 'thinking' and b.get('thinking'):
            thinking.append(b['thinking'])
        elif b.get('type') == 'tool_use' and str(b.get('name', '')).startswith(TOOL_PREFIX):
            tools.append((b['name'][len(TOOL_PREFIX):], b.get('input'), len(thinking)))
    return thinking, tools


def _message_fits(msg, rec):
    thinking, tools = _message_blocks(msg)
    calls = rec.get('tool_calls') or []
    return ('\n'.join(thinking) == (rec.get('thinking') or '')
            and [(n, i) for n, i, _ in tools] == [(c.get('name'), c.get('input')) for c in calls])


def split_thinking(thinking):
    """The thinking blocks of a record's joined thinking: split at three newlines, each block given back the blank line
    that ended it (so that '\\n'.join(blocks) == thinking)."""
    if not thinking:
        return []
    parts = thinking.split('\n\n\n')
    return [p + '\n\n' for p in parts[:-1]] + [parts[-1]]


def _split_place(att):
    """Place an attempt's calls from its record alone. Returns (how, note)."""
    rec = att.rec
    blocks = att.blocks = split_thinking(rec.get('thinking') or '')
    k = len(blocks)
    n = len(rec['requests'])  # every request the attempt made, the last cut one included
    if k == n:
        owner = list(range(n))
        how, note = 'split', ''
    elif k < n:
        # the first part before the first request's calls, the others before the last requests' calls
        owner = ([0] + list(range(n - k + 1, n))) if k else []
        missing = n - k
        how = 'uncertain'
        note = (f'the turn made {n} requests to the model and its record holds {k} thinking part'
                f'{"" if k == 1 else "s"}, so {missing} request{" " if missing == 1 else "s "}had no thinking, and the '
                'record does not say which. Shown here: the first part before the calls of the first request, the '
                'others before the calls of the last requests; a part may in fact stand elsewhere among the calls'
                if k else f'the record holds no thinking for any of the {n} requests')
    else:
        owner = [0] * (k - n + 1) + list(range(1, n))
        how = 'uncertain'
        note = (f'the record\'s thinking splits into {k} parts but the turn made only {n} requests to the model, so '
                'the split does not show where the requests began; the first parts are taken as the first request\'s')
    for c in att.calls:
        c.after = sum(1 for r in owner if r <= c.request)
    return how, note


def _place(g):
    msgs = _from_conversations(g)
    counts = {'conversation': 0, 'split': 0, 'uncertain': 0}
    for turn in g.turns:
        for att in turn.attempts:
            att.blocks = split_thinking(att.rec.get('thinking') or '')
            if not att.calls:
                continue
            msg = msgs.get(id(turn)) if att is turn.final else None
            if msg is not None:
                thinking, tools = _message_blocks(msg)
                att.blocks = thinking
                for c, (_, _, before) in zip(att.calls, tools):
                    c.after = before
                att.how, att.note = 'conversation', ''
            else:
                att.how, att.note = _split_place(att)
        if not turn.probe and turn.has_tools():
            how = next(a.how for a in [turn.final] + turn.discarded if a.calls)
            counts[how] = counts.get(how, 0) + 1
    g.stats['placement'] = counts


def _number(g):
    """All tool-log lines in one list, by time (seat order, then line, on equal times); [#n] is the n-th."""
    order = {p: i for i, p in enumerate(g.players)}
    allines = [ln for seat in g.seats for ln in g.lines[seat]]
    allines.sort(key=lambda ln: (ln.t, order.get(ln.seat, 99), ln.line))
    for n, ln in enumerate(allines, 1):
        ln.number = n
        if ln.day is None:
            ln.day = _day_at(g.events, ln.t)
    g.merged = allines


def _day_at(events, t):
    day = None
    for ev in events:
        if ev.get('time') is not None and ev['time'] > t:
            break
        day = ev.get('day', day)
    return day


def merged_tool_calls(g):
    """Every tool-log line of the game, in the order of time, as dicts: the player, the day, the line in the seat's own
    file and the call's status ('played', 'discarded attempt', 'belief probe', 'in no call record'), then the line's own
    fields."""
    return [{'player': ln.seat, 'day': ln.day, 'seat_line': ln.line, 'status': ln.status, **ln.rec} for ln in g.merged]


# ---- the one-line answer ---------------------------------------------------------------------------------------------
def _clip(text, limit=LINE):
    text = ' '.join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def _first_sentence(text):
    text = ' '.join(str(text).split())
    if text.startswith('Error: '):
        text = text[len('Error: '):]
    cut = text.find('. ')
    return text[:cut + 1] if 0 < cut < 300 else _clip(text, 300)


def _endings(o):
    return [k for k in o if k not in ('after', 'other_teams')]


def one_line(tool, text, error):
    """The answer in one line: the verdict, the combinations, the outcomes, or the claims entered."""
    if error:
        return 'refused: ' + _first_sentence(text)
    try:
        a = json.loads(text)
    except (TypeError, ValueError):
        return _clip(text)
    if not isinstance(a, dict):
        return _clip(json.dumps(a))
    bits = []
    if isinstance(a.get('verdict'), str):
        bits.append(a['verdict'])
    if isinstance(a.get('answers'), list) and 'combinations' in a:
        rows = [' + '.join(r.get('true') or []) or 'none of them' for r in a['answers'] if isinstance(r, dict)]
        n = a['combinations']
        head = f'{n} combination{"" if n == 1 else "s"}'
        if len(rows) < (n if isinstance(n, int) else 0):
            head += f' ({len(rows)} shown)'
        bits.append(head + ': ' + ' · '.join(rows))
    elif 'combinations' in a:
        bits.append(f'{a["combinations"]} combinations')
    if isinstance(a.get('outcomes'), list):
        for o in a['outcomes']:
            if isinstance(o, dict):
                bits.append(f'if {o.get("after")}: ' + '; '.join(_endings(o)))
    if isinstance(a.get('compare'), list):
        bits.append('compares ' + ' · '.join(str(x.get('option')) for x in a['compare'] if isinstance(x, dict)))
    if isinstance(a.get('case_split'), dict):
        cs = a['case_split']
        bits.append(f'split by {cs.get("result")}: {len(cs.get("groups") or [])} groups of values')
    if 'entered' in a or 'withdrawn' in a or 'claims' in a:
        bits.extend(f'{k}: {v if isinstance(v, str) else "; ".join(map(str, v))}' for k, v in a.items()
                    if k in ('entered', 'withdrawn', 'already_on_file', 'claims'))
    if not bits:
        keys = [k for k in a if k not in ('purpose', 'for_decision', 'asked', 'supposed', 'assuming_honest',
                                          'honest_if_good')]
        bits.append(_clip(json.dumps({k: a[k] for k in keys})))
    return _clip(' — '.join(bits))


def _read_as(a):
    """How the tool read a question: its `asked` and the what-ifs and supposed events it states."""
    if not isinstance(a, dict) or 'asked' not in a:
        return None
    out = [str(a['asked'])]
    for key, label in (('supposed', 'supposed'), ('assuming_honest', 'assuming honest'),
                       ('honest_if_good', 'honest if good')):
        v = a.get(key)
        if v not in (None, 'none', [], ''):
            out.append(f'{label}: {v if isinstance(v, str) else "; ".join(map(str, v))}')
    return _clip('; '.join(out), 600)


# ---- rendering -------------------------------------------------------------------------------------------------------
def pretty(obj, depth=0, width=110):
    """JSON over several lines, but a list or object that fits in the width on one line stays on one line."""
    flat = json.dumps(obj, ensure_ascii=False)
    pad = ' ' * depth
    if not isinstance(obj, (dict, list)) or len(pad) + len(flat) <= width or not obj:
        return flat
    inner = ' ' * (depth + 1)
    if isinstance(obj, dict):
        items = [f'{inner}{json.dumps(k, ensure_ascii=False)}: {pretty(v, depth + 1, width).lstrip()}'
                 for k, v in obj.items()]
        return '{\n' + ',\n'.join(items) + '\n' + pad + '}'
    items = [inner + pretty(v, depth + 1, width).lstrip() for v in obj]
    return '[\n' + ',\n'.join(items) + '\n' + pad + ']'


def _details(summary, text, error):
    try:
        body, lang = pretty(json.loads(text)), 'json'
    except (TypeError, ValueError):
        body, lang = str(text), 'text'
    fence = '```'
    while fence in body:
        fence += '`'
    return ['<details><summary>' + html.escape(summary) + '</summary>', '', fence + lang, *body.split('\n'), fence, '',
            '</details>', '']


def _ref(c):
    return f'[#{c.line.number}]' if c.line else '[no line in the tool log]'


def call_lines(player, c, prefix=Q, discarded=False):
    """The lines that show one tool call: the question or the claims, the answer in one line, and for a question (or a
    refusal) the full answer folded."""
    rec = c.line.rec if c.line else {}
    args = c.input if isinstance(c.input, dict) else {}
    text, error = rec.get('answer'), bool(rec.get('error'))
    where = (f' (solver/{player}/tool_calls.jsonl line {c.line.line}' + ('; discarded attempt' if discarded else '')
             + ')') if c.line else ''
    try:
        parsed = json.loads(text) if text is not None and not error else None
    except ValueError:
        parsed = None
    tail = []
    if text is None:
        lines = [f'{prefix}🔧 {player} calls {c.name} {_ref(c)}: {_clip(json.dumps(c.input), 300)}',
                 f'{prefix}   answer: not in the tool log']
    elif c.name == 'add_claims' and isinstance(parsed, dict):
        entered = parsed.get('entered') or []
        lines = [f'{prefix}🔧 {player} enters a claim {_ref(c)}: {x}' for x in entered]
        lines += [f'{prefix}🔧 {player} enters a claim {_ref(c)}: {x}' for x in parsed.get('already_on_file') or []]
        if not lines:
            lines = [f'{prefix}🔧 {player} enters claims {_ref(c)}: {one_line(c.name, text, error)}']
    elif c.name == 'withdraw_claim' and isinstance(parsed, dict):
        why = args.get('reason') or 'no reason given'
        if 'withdrawn' in parsed:
            lines = [f'{prefix}🔧 {player} withdraws claim #{args.get("id")} ({why}) {_ref(c)}: {parsed["withdrawn"]}']
        else:
            lines = [f'{prefix}🔧 {player} withdraws claim #{args.get("id")} ({why}) {_ref(c)}: entered '
                     f'{parsed.get("entered")}']
    elif c.name in CLAIM_TOOLS and not error:
        lines = [f'{prefix}🔧 {player} calls {c.name} {_ref(c)}: {one_line(c.name, text, error)}']
        if c.name == 'list_claims':
            tail = _details(f'The claims on file {_ref(c)}{where}', text, error)
    elif c.name in CLAIM_TOOLS:
        lines = [f'{prefix}🔧 {player} calls {c.name} {_ref(c)}: {_clip(json.dumps(c.input), 300)}',
                 f'{prefix}   answer: {one_line(c.name, text, error)}']
        tail = _details(f'The full answer {_ref(c)}{where}', text, error)
    else:
        purpose = args.get('purpose')
        tool = '' if c.name == 'ask' else f' ({c.name})'
        rest = {k: v for k, v in args.items() if k not in ('purpose', 'for_decision')} if args else c.input
        lines = [f'{prefix}🔧 {player} asks the tool{tool} {_ref(c)}: ' + (f'"{purpose}"' if purpose else
                                                                           '(no purpose given)')]
        if args.get('for_decision'):
            lines.append(f'{prefix}   for the decision: {args["for_decision"]}')
        lines.append(f'{prefix}   arguments: {json.dumps(rest, ensure_ascii=False)}')
        read = _read_as(parsed)
        if read:
            lines.append(f'{prefix}   the tool read it as: {read}')
        lines.append(f'{prefix}   answer: {one_line(c.name, text, error)}')
        tail = _details(f'The full answer {_ref(c)}{where}', text, error)
    return lines + (['', *tail] if tail else [])


def _thinking_lines(player, text, prefix):
    return [prefix + line for line in f'💭 {player}: {text}'.split('\n')]


def _bounds(blocks):
    """The line index at which each thinking block after the first begins (and the end of the last), in the rendered
    lines of '\\n'.join(blocks)."""
    out, at = [0], 0
    for b in blocks:
        at += b.count('\n') + 1
        out.append(at)
    return out


def _interleave(lines, att, player, prefix, discarded=False):
    """The rendered thinking lines of an attempt with its calls inserted after the thinking blocks before them, and an
    empty thinking line between a run of calls and the thinking that follows it."""
    bounds = _bounds(att.blocks)
    calls = sorted(att.calls, key=lambda c: c.after)  # stable: calls keep their order
    out, pos = [], 0
    for i, c in enumerate(calls):
        at = min(bounds[min(c.after, len(bounds) - 1)], len(lines))
        out += lines[pos:at]
        pos = max(pos, at)
        out += call_lines(player, c, prefix, discarded)
        last_here = i + 1 == len(calls) or calls[i + 1].after != c.after
        if last_here and pos < len(lines) and out[-1] != '':
            out.append(prefix)
    return out + lines[pos:]


def _stop_text(rec):
    """Why an attempt was not used: its stop and error (the text of Claude Code's message when it is one)."""
    why, err = rec.get('stop') or 'not used', rec.get('error')
    try:
        items = json.loads(err) if err else None
    except ValueError:
        items = None
    if isinstance(items, list) and items and all(isinstance(i, dict) and 'content' in i for i in items):
        err = ' '.join(str(i['content']) for i in items)
    return f'{why}: {_clip(err, 240)}' if err else why


def discarded_lines(turn, att):
    """A discarded attempt, shown before the turn's own thinking: its thinking and tool calls, every line marked."""
    k, total = turn.attempts.index(att) + 1, len(turn.attempts)
    rec = att.rec
    dropped = rec.get('claims_dropped')
    head = (f'{QX}Discarded attempt {k} of {total} of this turn (not used: {_stop_text(rec)}).')
    if not att.calls:
        return [head + ' It made no tool call; its thinking is in calls.jsonl.']
    out = [head + ' What it thought and asked follows; the game did not use it'
           + (f', and the {dropped} claim{"" if dropped == 1 else "s"} it entered were set aside.' if dropped else '.')]
    if att.how == 'uncertain':
        out.append(f'{QX}⚠ The place of the tool calls in this attempt\'s thinking is not certain: {att.note}.')
    text = shown_text(rec)
    lines = _thinking_lines(turn.player, text, QX) if text else []
    out += _interleave(lines, att, turn.player, QX, discarded=True)
    out.append(f'{QX}End of the discarded attempt.')
    return out


def turn_lines(g, turn):
    """The lines that replace a turn's thinking event: its discarded attempts, a note if the placement is not certain,
    and its thinking with the calls inside."""
    ev = turn.event
    base = render(ev, 'omniscient', set(ev.get('dead') or [])).split('\n')
    out = []
    for att in turn.discarded:
        out += discarded_lines(turn, att)
    att = turn.final
    if att.how == 'uncertain':
        out.append(f'{Q}⚠ The place of the tool calls in this turn\'s thinking is not certain: {att.note}.')
    # a folded answer at the end leaves an empty line, which ends its <details> block before the next event
    return out + (_interleave(base, att, turn.player, Q) if att.calls else base)


def orphan_lines(g, turn, anchor):
    """A turn with tool calls or discarded attempts but no thinking event: shown on its own, said to be approximate."""
    out = [f'{Q}⚠ {turn.player}\'s turn of calls.jsonl line {turn.final.index + 1} ({turn.final.rec.get("kind")}, '
           f'day {turn.final.rec.get("day")}) shows no thinking in the records, so its place here is approximate: '
           + (f'its call record comes after {anchor}\'s turn shown just above.' if anchor else
              'it comes before every turn with thinking.')]
    for att in turn.discarded:
        out += discarded_lines(turn, att)
    att = turn.final
    if att.calls:
        out.append(f'{Q}💭 {turn.player}: (no thinking recorded for this turn)')
        for c in att.calls:
            out += call_lines(turn.player, c, Q)
    return out


def header(g):
    st = g.stats
    pl = st['placement']
    tools = sum(1 for t in g.turns if not t.probe and t.has_tools())
    n_calls = sum(len(a.calls) for t in g.turns if not t.probe for a in t.attempts)
    played = sum(1 for ln in g.merged if ln.status == 'played')
    other = [ln for ln in g.merged if ln.status != 'played']
    kinds = {}
    for ln in other:
        kinds[ln.status] = kinds.get(ln.status, 0) + 1
    name = g.folder.name
    out = [f'# {name}: transcript with the tool calls', '',
           'This is transcript.md with the calls of the logic tool put where they were made. Every line of '
           'transcript.md is here, in the same order. The added lines are the tool calls, marked 🔧, inside the '
           'thinking of the turn that made them: for a question, the player\'s own words (purpose), the decision it '
           'was for, the arguments as sent, how the tool read them and the answer in one line, with the full answer '
           'folded below it; for claims, one line per claim entered or withdrawn. Lines marked ✗ show an attempt of '
           'a turn that was discarded and retried, which the game did not use; lines marked ⚠ say where the records '
           'do not settle the place of a call. [#n] is line n of tool_calls.jsonl, all players\' tool calls in one '
           'file in the order of time; the folded answer also names the line in solver/<player>/tool_calls.jsonl.', '']
    if not g.merged and not n_calls:
        out += ['No tool call was recorded in this game: this file is transcript.md with this header.', '']
    else:
        out.append(
            f'{tools} turn{"" if tools == 1 else "s"} of the game called the tool ({n_calls} call'
            f'{"" if n_calls == 1 else "s"}, discarded attempts included). In {pl.get("conversation", 0)} of them the '
            'place of every call is exact: conversations/<player>.json holds the turn\'s thinking blocks and tool calls '
            f'in the order the model wrote them. In {pl.get("split", 0)} it follows from the call record alone (one '
            f'thinking part per request to the model). In {pl.get("uncertain", 0)} it is not certain, and the turn '
            f'says so. Of the {len(g.merged)} lines of the tool logs, {played} belong to the turns as the game '
            'counted them' + ('.' if not other else
                             '; the others are ' + ', '.join(f'{v} {k}' for k, v in sorted(kinds.items()))
                             + ' (the discarded attempts are shown at their turns; the rest are listed at the end).'))
        out.append('')
    for w in g.warnings:
        out.append(f'Note: {w}.')
    if g.warnings:
        out.append('')
    return out


def appendix(g):
    """Tool-log lines of no turn of the game: belief probes (outside the game) and lines no call record claims."""
    rest = [ln for ln in g.merged if ln.status in ('belief probe', 'in no call record')]
    if not rest:
        return []
    out = ['', '— Tool calls outside the game as it counted —',
           'Belief probes are questions put to a seat beside the game (probes.jsonl); a line in no call record belongs '
           'to no turn the game kept, such as a turn that a resume from a checkpoint discarded and played again.']
    for ln in rest:
        c = Call(ln.rec.get('tool'), ln.rec.get('arguments'), None, ln)
        out.append(f'{Q}({ln.status}, day {ln.day}, {ln.rec.get("time")})')
        out += call_lines(ln.seat, c, Q)
    while out and out[-1] == '':
        out.pop()
    return out


def build(game_dir):
    """(text of transcript-with-tool.md, Game)."""
    g = load(game_dir)
    by_event = {id(t.event): t for t in g.turns if t.event is not None}
    base = [(render(ev, 'omniscient', set(ev.get('dead') or [])) or '') for ev in g.events]
    original = _read(g.folder, 'transcript.md')
    # turns with something to show but no thinking event: after the last turn with an event before them in calls.jsonl
    orphans = {}
    for turn in g.turns:
        if turn.probe or turn.event is not None or not (turn.has_tools() or turn.discarded):
            continue
        before = [t for t in g.turns if t.event is not None and not t.probe
                  and t.final.index < turn.final.index]
        anchor = max(before, key=lambda t: t.final.index) if before else None
        orphans.setdefault(id(anchor.event) if anchor else None, []).append((turn, anchor.player if anchor else None))
    body = []
    for t, a in orphans.get(None, []):
        body += orphan_lines(g, t, a)
    for ev, text in zip(g.events, base):
        turn = by_event.get(id(ev))
        if turn is not None and (turn.has_tools() or turn.discarded):
            body += turn_lines(g, turn)
        else:
            body += text.split('\n')
        for t, a in orphans.get(id(ev), []):
            body += orphan_lines(g, t, a)
    body += appendix(g)
    out = header(g) + body
    if original is not None and not _contains(out, original.split('\n')[:-1]):
        raise RuntimeError('a line of transcript.md is missing from the merged transcript')
    return ''.join(x + '\n' for x in out), g


def _contains(longer, shorter):
    """Whether `shorter` is a subsequence of `longer` (every line of transcript.md is kept, in order)."""
    it = iter(longer)
    return all(any(x == y for y in it) for x in shorter)


def _replace(path, text):
    """Write a file whole: a new file renamed over the old one, so a reader never sees half of it."""
    tmp = path.with_name(f'.{path.name}.{uuid.uuid4().hex[:8]}.tmp')
    tmp.write_text(text)
    os.replace(tmp, path)


def write(game_dir):
    """Write tool_calls.jsonl and transcript-with-tool.md into the game folder (replacing earlier ones, for a game
    that stopped and was resumed). Returns the Game."""
    text, g = build(game_dir)
    _replace(Path(game_dir) / 'tool_calls.jsonl', ''.join(json.dumps(x) + '\n' for x in merged_tool_calls(g)))
    _replace(Path(game_dir) / 'transcript-with-tool.md', text)
    return g


def after_game(game_dir):
    """cli.play_one, when a game in which a team had the tool ends or stops: write the two files. Nothing that goes
    wrong here reaches the game: its result and its other files are already written, and an error is only reported."""
    try:
        g = write(game_dir)
    except Exception as e:  # noqa: BLE001  never let the reader's copy affect the game
        print(f'{game_dir}: transcript-with-tool.md not written ({type(e).__name__}: {e})', file=sys.stderr, flush=True)
        return None
    return g


def main(argv=None):
    ap = argparse.ArgumentParser(description='Write a game\'s transcript with the tool calls put where they were made '
                                             '(transcript-with-tool.md) and all its tool calls in one file '
                                             '(tool_calls.jsonl), in the game folder.')
    ap.add_argument('game_dir')
    a = ap.parse_args(argv)
    try:
        g = write(a.game_dir)
    except (NoTool, FileNotFoundError) as e:
        print(f'merged_transcript: {e}', file=sys.stderr)
        return 2
    pl = g.stats['placement']
    print(f'{a.game_dir}: {sum(pl.values())} turns with tool calls (exact from the conversations: '
          f'{pl.get("conversation", 0)}, from the call records: {pl.get("split", 0)}, not certain: '
          f'{pl.get("uncertain", 0)}); {len(g.merged)} tool-log lines' + ''.join(f'; warning: {w}' for w in g.warnings))
    return 0


if __name__ == '__main__':
    sys.exit(main())
