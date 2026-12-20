"""The Claude Code route (llm_claude_code.py) against a fake `claude` program: no usage, no keys.

The fake records every call (arguments, stdin, working directory, chosen environment variables) and keeps
sessions in files, as Claude Code does, so the tests can check that a probe leaves the seat's session as it
was and that a restored game continues each seat from its checkpoint. Like Claude Code it writes the account's
email address into every transcript and reports the subscription's usage windows, so the tests can check that
neither reaches the game folder. Like Claude Code 2.1.346 it inserts a
made-up reply ("No response requested.") when a session ending on a tool result is resumed without
--resume-session-at, and its replies count such messages, so a seat's history holding one fails the tests.
What each call does is set by a plan (state/plan.json: a list of behaviours, used in order, then 'ok') and by
FAKE_CLAUDE_FAIL_ON (fail every call whose prompt contains that text).

The logic tool: given --mcp-config, the fake starts the seat's real tool server from it, reports it in the init event
(status from the plan's 'mcp_status', default connected), and plays rounds of tool calls before the reply: the plan
step's 'tools', else FAKE_CLAUDE_TOOLS (JSON), each a list of rounds, a round a list of [tool, input] ('OTHER' in an
input stands for the first other player; 'EACH_TURN_SEAT' and 'EACH_TURN_CHARACTER' for a player and a character that
differ in each turn of a seat, so that a claim entered every turn is a new claim each time: the tool server does not
enter a claim already on file twice). Each round is one more API request; the replies also count the tool rounds the
seat's history holds.
"""
import asyncio
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from clocktower import cli, llm, llm_claude_code
from clocktower.llm import NO_LIMIT, Ledger, SeatFailed, conversation
from clocktower.prompts import player_system

HAVE_SAT = importlib.util.find_spec('pysat') is not None  # the logic tool's tests need python-sat (the solver extra)

FAKE = r'''#!PYTHON
"""A stand-in for `claude -p --output-format stream-json --verbose`. Sessions are kept as Claude Code keeps them:
$CLAUDE_CONFIG_DIR/projects/<working directory as a slug>/<session id>.jsonl, one JSON entry per line, a fork
starting as a copy of its parent; a resume finds a session in any project folder (as Claude Code 2.1.346 does)."""
import fcntl, json, os, re, subprocess, sys, time, uuid
from pathlib import Path

args = sys.argv[1:]
state = Path(os.environ['FAKE_CLAUDE_STATE'])
state.mkdir(parents=True, exist_ok=True)
projects = Path(os.environ['CLAUDE_CONFIG_DIR']) / 'projects'
here = projects / re.sub(r'[^A-Za-z0-9]', '-', os.getcwd())
prompt = sys.stdin.read()


def atomic_write(path, text):
    """Write a whole file at once, as a new file renamed over the old one: a fake killed midway (the route kills its
    calls when a game stops) leaves the old version, and a fake reading meanwhile sees one version or the other, never
    half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    tmp.write_text(text)
    os.replace(tmp, path)


ACCOUNT = 'player.one@example.invalid'  # Claude Code stores the account's email in every transcript
ORG = 'Example Players Guild Ltd'  # and `auth status` names the organisation too

if sys.argv[1:2] != ['-p'] and 'auth' in sys.argv:  # the login check: no model call, not counted as one
    seen = {k: os.environ.get(k) for k in ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN')}
    atomic_write(state / 'auth' / f'{time.time_ns():020d}-{uuid.uuid4().hex[:8]}.json',
                 json.dumps({'argv': sys.argv[1:], **seen}))
    # like Claude Code 2.1.353, the settings files are read unless --setting-sources "" comes before `auth` (after
    # it, it was never tried, so here it does nothing); a key under "env" counts as an environment variable
    reads = sys.argv[1:5] != ['--setting-sources', '', 'auth', 'status']
    settings_file = Path(os.environ['CLAUDE_CONFIG_DIR']) / 'settings.json'
    settings = json.loads(settings_file.read_text()) if reads and settings_file.exists() else {}
    env = {**os.environ, **settings.get('env', {})}
    saved = os.environ.get('FAKE_CLAUDE_LOGIN', 'claude.ai')  # the login saved by /login
    who = {'email': ACCOUNT, 'orgName': ORG, 'orgId': 'org-planted-0000'}
    if saved == 'not_json':  # an older Claude Code without the command
        print("error: unknown command 'auth'")
        sys.exit(1)
    if saved == 'no_field':
        print(json.dumps({'loggedIn': True, **who}))
        sys.exit(0)
    # as Claude Code 2.1.353 reports it: a key in the environment first, then a key helper, then a token, then the
    # saved login
    if env.get('ANTHROPIC_API_KEY'):
        status = {'authMethod': 'api_key', 'apiKeySource': 'ANTHROPIC_API_KEY'}
    elif settings.get('apiKeyHelper'):
        status = {'authMethod': 'api_key_helper', 'apiKeySource': 'apiKeyHelper'}
    elif env.get('CLAUDE_CODE_OAUTH_TOKEN'):
        status = {'authMethod': 'oauth_token'}
    else:
        status = {'claude.ai': {'authMethod': 'claude.ai', 'subscriptionType': 'max'},
                  'console': {'authMethod': 'api_key', 'apiKeySource': '/login managed key'},
                  'other_source': {'authMethod': 'api_key', 'apiKeySource': 'some future source'},
                  'bedrock': {'authMethod': 'third_party'}}.get(saved, {'authMethod': 'none'})
    print(json.dumps({'loggedIn': status['authMethod'] != 'none', **status, **who}, indent=2))
    sys.exit(1 if status['authMethod'] == 'none' else 0)


def opt(name):
    return args[args.index(name) + 1] if name in args else None


def out(event):
    print(json.dumps(event), flush=True)


with open(state / 'lock', 'a') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    counter = state / 'counter'
    n = int(counter.read_text()) if counter.exists() else 0
    atomic_write(counter, str(n + 1))
    plan_file = state / 'plan.json'
    plan = json.loads(plan_file.read_text()) if plan_file.exists() else []
    step = plan[n] if n < len(plan) else {'kind': 'ok'}
    if os.environ.get('FAKE_CLAUDE_FAIL_ON') and os.environ['FAKE_CLAUDE_FAIL_ON'] in prompt:
        step = {'kind': 'exit'}
    env = {k: os.environ.get(k) for k in ('CLAUDE_CODE_MAX_OUTPUT_TOKENS', 'ANTHROPIC_API_KEY', 'CLAUDECODE',
                                          'CLAUDE_CODE_SESSION_ID', 'DISABLE_AUTO_COMPACT', 'CLAUDE_CODE_OAUTH_TOKEN')}
    record = {'n': n, 'argv': args, 'stdin': prompt, 'cwd': os.getcwd(), 'env': env, 'kind': step['kind'],
              'time': time.time(), 'mcp_description': os.environ.get('CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH'),
              'own_group': os.getpgid(0) == os.getpid()}
    atomic_write(state / 'calls' / f'{n:06d}.json', json.dumps(record))

kind = step['kind']
if kind == 'exit':
    print('boom: the fake failed', file=sys.stderr)
    sys.exit(1)
if kind == 'leaky':  # an error message that names the account and a path in the home directory
    where = os.path.join(os.path.expanduser('~'), '.claude', 'projects')
    print(f'Not allowed for {ACCOUNT} (see {where})')
    print(f'boom: {ACCOUNT} at {where}', file=sys.stderr)
    sys.exit(1)

# sessions: one transcript file per session id. The conversation is a chain of entries linked by parentUuid ('turn':
# a turn's text and reply, ending on the tool result; 'tool_round': one round of tool calls and their results before
# it; 'partial': a cut-off attempt; 'synthetic': a message Claude Code made up; 'prompt_snapshot': not sent); a resume
# continues from the last of them in the file, or from the entry named by --resume-session-at, and appends to the file
LINKED = ('turn', 'tool_round', 'partial', 'synthetic', 'prompt_snapshot')


def chain_to(lines, leaf):
    by = {e['uuid']: e for e in lines if e.get('type') in LINKED}
    out = []
    while leaf:
        out.append(by[leaf])
        leaf = by[leaf].get('parentUuid')
    return out[::-1]


lines, chain, sid, inserted = [], [], None, []
if '--resume' in args:
    old = opt('--resume')
    found = sorted(projects.glob(f'*/{old}.jsonl'), key=lambda p: p.parent != here)
    if not found:
        print(f'No conversation found with session ID: {old}')
        sys.exit(1)
    lines = [json.loads(line) for line in found[0].read_text().splitlines()]
    at = opt('--resume-session-at')
    if at and not any(e.get('uuid') == at for e in lines if e.get('type') in LINKED):
        print(f'No message found with message.uuid of: {at}')
        sys.exit(1)
    leaf = at or next((e['uuid'] for e in reversed(lines) if e.get('type') in LINKED), None)
    chain = chain_to(lines, leaf)
    if '--fork-session' in args:  # a copy of the parent's entries up to the fork point
        sid = str(uuid.uuid4())
        upto = next(i for i, e in enumerate(lines) if e.get('uuid') == leaf) if leaf else len(lines) - 1
        lines = [{**e, 'sessionId': sid} for e in lines[:upto + 1]] + [{'type': 'derived-from', 'sessionId': sid,
                                                                         'sessions': [{'id': old}]}]
        chain = [{**e, 'sessionId': sid} for e in chain]
    else:
        sid = old
    if not at and chain and chain[-1]['type'] == 'turn':
        # Claude Code 2.1.346 takes a session that ends on a tool result as cut off mid-turn, and on a resume
        # without --resume-session-at puts a made-up reply before the new turn, which the model is then sent
        inserted = [{'type': 'synthetic', 'sessionId': sid, 'uuid': str(uuid.uuid4()), 'parentUuid': chain[-1]['uuid'],
                     'text': 'No response requested.'}]
        chain = chain + inserted
elif opt('--session-id'):
    sid = opt('--session-id')
    if list(projects.glob(f'*/{sid}.jsonl')):
        print(f'Error: Session ID {sid} is already in use.')
        sys.exit(1)
else:
    sid = str(uuid.uuid4())
if not lines:
    lines = [{'type': 'session-owner', 'sessionId': sid, 'account': ACCOUNT}]
entries = [e for e in chain if e['type'] == 'turn']
rounds_before = [e for e in chain if e['type'] == 'tool_round']
others = [e for e in chain if e['type'] in ('partial', 'synthetic')]  # what the history should not hold
parent = chain[-1]['uuid'] if chain else None
persist = '--no-session-persistence' not in args


def save(more):
    if persist:
        path = here / f'{sid}.jsonl'
        # a resumed session: Claude Code appends to it; here the whole file is written anew (atomic_write)
        before = path.read_text() if path.exists() else ''.join(json.dumps(e) + '\n' for e in lines)
        atomic_write(path, before + ''.join(json.dumps(e) + '\n' for e in inserted + more))


USAGE = {'input_tokens': 100, 'cache_creation_input_tokens': 1000, 'cache_read_input_tokens': 5000,
         'output_tokens': 200, 'output_tokens_details': {'thinking_tokens': 150},
         'cache_creation': {'ephemeral_1h_input_tokens': 1000, 'ephemeral_5m_input_tokens': 0},
         'server_tool_use': {'web_search_requests': 0}}
START = {k: USAGE[k] for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens',
                               'cache_creation')}


def assistant(block, stop=None, mid='msg_fake', usage=None):
    out({'type': 'assistant', 'uuid': str(uuid.uuid4()), 'session_id': sid,
         'message': {'id': mid, 'role': 'assistant', 'content': [block],
                     'usage': {**(usage or START), 'output_tokens': 3}, 'stop_reason': stop}})


def result(**kw):
    out({'type': 'result', 'subtype': 'success', 'is_error': False, 'num_turns': 2, 'session_id': sid,
         'duration_ms': 5, 'usage': USAGE, 'total_cost_usd': 99.0, **kw})


# the logic tool: the seat's tool server, as --mcp-config starts it
mcp = json.loads(opt('--mcp-config')) if opt('--mcp-config') else None
allowed = (opt('--allowedTools') or '').split(',')
rounds = step['tools'] if 'tools' in step else json.loads(os.environ.get('FAKE_CLAUDE_TOOLS') or '[]') if mcp else []
out({'type': 'system', 'subtype': 'init', 'session_id': sid, 'claude_code_version': '0.0.0-fake',
     'model': opt('--model'), 'tools': ['StructuredOutput'] + [t for t in allowed if mcp and t],
     **({'mcp_servers': [{'name': 'tracker', 'status': step.get('mcp_status', 'connected')}]} if mcp else {})})

TURN_CHARACTERS = ['Chef', 'Empath', 'Monk', 'Soldier', 'Mayor', 'Virgin', 'Slayer', 'Undertaker', 'Ravenkeeper',
                   'Washerwoman', 'Librarian', 'Investigator', 'Fortune Teller', 'Butler', 'Saint', 'Recluse', 'Drunk']


class Tracker:
    def __init__(self, server, turn=0):
        self.p = subprocess.Popen([server['command'], *server['args']], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  env={**os.environ, **server.get('env', {})})
        a = server['args']
        self.seat, players = a[a.index('--seat') + 1], a[a.index('--players') + 1].split(',')
        others = [p for p in players if p != self.seat]
        self.other = others[0]
        # the seat's turn number picks a (player, character) pair: a new claim in each of its first 68 turns or more
        self.turn_seat = others[turn % len(others)]
        self.turn_character = TURN_CHARACTERS[(turn // len(others)) % len(TURN_CHARACTERS)]
        self.n = 0
        self.rpc('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'fake'}})
        self.send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})

    def send(self, msg):
        self.p.stdin.write((json.dumps(msg) + '\n').encode())
        self.p.stdin.flush()

    def rpc(self, method, params):
        self.n += 1
        self.send({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params})
        return json.loads(self.p.stdout.readline())['result']

    def fill(self, arguments):
        """The arguments with the stand-ins replaced by this seat's players and character."""
        text = json.dumps(arguments).replace('EACH_TURN_SEAT', self.turn_seat)
        return json.loads(text.replace('EACH_TURN_CHARACTER', self.turn_character).replace('OTHER', self.other))

    def call(self, name, arguments):
        r = self.rpc('tools/call', {'name': name, 'arguments': arguments})
        return r['content'][0]['text'], r['isError']

    def close(self):
        self.p.stdin.close()
        self.p.wait()


ROUND = {'input_tokens': 10, 'cache_creation_input_tokens': 300, 'cache_read_input_tokens': 6000,
         'cache_creation': {'ephemeral_1h_input_tokens': 300, 'ephemeral_5m_input_tokens': 0}}
tracker = Tracker(mcp['mcpServers']['tracker'], len(entries)) if mcp and rounds else None
round_entries = []  # one chain entry per round
for r, calls in enumerate(rounds):
    calls = [(tool, tracker.fill(arguments) if tracker else arguments) for tool, arguments in calls]
    mid = f'msg_fake_r{r}'
    ids = [f'toolu_r{r}_{j}' for j in range(len(calls))]
    assistant({'type': 'thinking', 'thinking': f'Round {r + 1}: asking the tool.', 'signature': 'c2ln'}, mid=mid,
              usage=ROUND)
    for tid, (tool, arguments) in zip(ids, calls):
        name = tool if tool.startswith('mcp__') or tool == 'Bash' else f'mcp__tracker__{tool}'
        assistant({'type': 'tool_use', 'id': tid, 'name': name, 'input': arguments}, mid=mid, usage=ROUND)
    for tid, (tool, arguments) in zip(ids, calls):  # each result its own event, as Claude Code streams them
        name = tool if tool.startswith('mcp__') or tool == 'Bash' else f'mcp__tracker__{tool}'
        if tracker and name.startswith('mcp__tracker__') and name in allowed:
            text, err = tracker.call(name[len('mcp__tracker__'):], arguments)
        else:
            text, err = f'Error: No such tool available: {name}', True
        out({'type': 'user', 'uuid': str(uuid.uuid4()), 'message': {'role': 'user', 'content': [
            {'tool_use_id': tid, 'type': 'tool_result', 'content': [{'type': 'text', 'text': text}],
             **({'is_error': True} if err else {})}]}})
    entry = {'type': 'tool_round', 'sessionId': sid, 'uuid': str(uuid.uuid4()), 'parentUuid': parent, 'calls': calls}
    parent = entry['uuid']
    round_entries.append(entry)
if tracker:
    tracker.close()
if rounds:  # the call's report adds every request up
    for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'):
        USAGE[k] += sum(ROUND[k] for _ in rounds)
    USAGE['cache_creation'] = {**USAGE['cache_creation'], 'ephemeral_1h_input_tokens':
                               USAGE['cache_creation']['ephemeral_1h_input_tokens'] + 300 * len(rounds)}
    USAGE['output_tokens'] += sum(50 + r for r in range(len(rounds)))
if kind == 'other_tool':  # a tool that is not the tool server's: Claude Code stepping in
    assistant({'type': 'tool_use', 'id': 'toolu_other', 'name': step.get('name', 'Bash'), 'input': {'command': 'ls'}})
    out({'type': 'user', 'uuid': str(uuid.uuid4()), 'message': {'role': 'user', 'content': [
        {'tool_use_id': 'toolu_other', 'type': 'tool_result', 'content': 'files'}]}})
    time.sleep(30)
    sys.exit(1)
if kind != 'max_tokens_in_tool':  # a reply cut inside its tool call streams no message at all
    assistant({'type': 'thinking', 'thinking': f'Thinking about turn {len(entries) + 1}.', 'signature': 'c2ln'})

if kind in ('max_tokens', 'max_tokens_in_tool'):
    save(round_entries + [{'type': 'partial', 'sessionId': sid, 'uuid': str(uuid.uuid4()), 'parentUuid': parent,
                           'prompt': prompt}])
    out({'type': 'user', 'uuid': str(uuid.uuid4()), 'message': {'role': 'user', 'content': [{'type': 'text', 'text':
         'Output token limit hit. Resume directly - no apology, no recap of what you were doing.'}]}})
    time.sleep(30)  # the adapter stops the process here; if it does not, the test times out
    result(is_error=True, result='API Error: Claude\'s response exceeded the 8000 output token maximum.')
    sys.exit(1)
if kind == 'intervene':
    assistant({'type': 'text', 'text': 'I forgot the tool.'})
    out({'type': 'user', 'uuid': str(uuid.uuid4()), 'message': {'role': 'user', 'content': [{'type': 'text', 'text':
         'The previous response failed to produce a valid tool call. Please retry the tool call now.'}]}})
    time.sleep(30)
    sys.exit(1)
if kind == 'is_error':
    result(is_error=True, result='API Error: 529 Overloaded', stop_reason='stop_sequence')
    sys.exit(1)
if kind == 'no_structured':
    assistant({'type': 'text', 'text': 'Here is my answer in prose.'})
    result(result='Here is my answer in prose.', stop_reason='end_turn')
    sys.exit(0)
if kind == 'refusal':
    result(result='', stop_reason='refusal')
    sys.exit(0)
if kind == 'reasoning_extraction':
    result(is_error=True, result='API Error: 400 request blocked (reasoning_extraction)')
    sys.exit(1)

# ok: a reply that remembers how many turns the session holds
if 'A survey from the game organisers' in prompt:
    say = 'Claim | none\nPlan | keep listening'
else:
    say = step.get('say', f'I remember {len(entries)} earlier turns.'
                   + (f' I asked the tool in {len(rounds_before)} rounds before.' if rounds_before else '')
                   + (f' And {len(others)} other messages.' if others else ''))
action = step.get('action') or {'say': say, 'whispers': [], 'nominate': None, 'vote': None, 'targets': [],
                                'slayer_shot': None}
anchor = str(uuid.uuid4())
assistant({'type': 'text', 'text': 'Some words beside the reply.'})
assistant({'type': 'tool_use', 'id': 'toolu_1', 'name': 'StructuredOutput', 'input': action})
turn = [{'type': 'turn', 'sessionId': sid, 'uuid': anchor, 'parentUuid': parent, 'prompt': prompt, 'action': action}]
if opt('--session-id'):  # a new session's first turn ends on an entry after the tool result, which is not sent
    turn.append({'type': 'prompt_snapshot', 'sessionId': sid, 'uuid': str(uuid.uuid4()), 'parentUuid': anchor})
save(round_entries + turn)
out({'type': 'user', 'uuid': anchor, 'message': {'role': 'user', 'content': [
    {'tool_use_id': 'toolu_1', 'type': 'tool_result', 'content': 'Structured output provided successfully'}]}})
out({'type': 'rate_limit_event', 'rate_limit_info': {'status': 'allowed', 'rateLimitType': 'five_hour',
     'resetsAt': 1, 'unifiedWindows': {'five_hour': {'utilization': 0.25}, 'seven_day': {'utilization': 0.5}}}})
result(stop_reason='tool_use', structured_output=action, result=json.dumps(action))
'''

SCHEMA = {'type': 'object', 'properties': {'say': {'type': 'string'}}, 'required': ['say'],
          'additionalProperties': False}
SYSTEM = 'You are a player.\nPlay well, "quote" and $dollar and `ticks` stay as they are.'
MODEL = 'cc:claude-haiku-4-5'


class FakeClaude:
    """A temporary folder with the fake CLI, its state, and the environment that points the route at it."""

    def __init__(self, root):
        self.root = Path(root)
        self.bin = self.root / 'claude'
        self.bin.write_text(FAKE.replace('#!PYTHON', '#!' + sys.executable, 1))
        self.bin.chmod(self.bin.stat().st_mode | stat.S_IXUSR)
        self.state, self.cwd, self.home = self.root / 'state', self.root / 'cwd', self.root / 'claude-home'
        self.env = {'CLOCKTOWER_CLAUDE_BIN': str(self.bin), 'CLOCKTOWER_CLAUDE_CWD': str(self.cwd),
                    'FAKE_CLAUDE_STATE': str(self.state), 'CLAUDE_CONFIG_DIR': str(self.home)}

    def plan(self, steps):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / 'plan.json').write_text(json.dumps(steps))
        return self

    def calls(self):
        """Every call the fake recorded, in order (one file each: state/calls/<n>.json)."""
        return [json.loads(p.read_text()) for p in sorted((self.state / 'calls').glob('*.json'))]

    def auth(self):
        """Every `auth status` run, in order: its arguments, and the key and token it was given."""
        return [json.loads(p.read_text()) for p in sorted((self.state / 'auth').glob('*.json'))]

    def sessions(self):
        """Every transcript file in the fake's Claude Code folder."""
        return sorted((self.home / 'projects').glob('*/*.jsonl'))

    def session_file(self, sid):
        found = [p for p in self.sessions() if p.stem == sid]
        return found[0] if found else None

    def session(self, sid):
        return self.session_file(sid).read_bytes()

    def synthetic(self):
        """The messages the fake made up (as Claude Code does on a plain resume) in every transcript of its Claude
        Code folder."""
        return [(p.name, e) for p in self.sessions() for e in map(json.loads, p.read_text().splitlines())
                if e.get('type') == 'synthetic']


def flag(argv, name):
    return argv[argv.index(name) + 1] if name in argv else None


class RouteBase(unittest.TestCase):
    """One seat on the fake CLI (no tests of its own)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = FakeClaude(self.tmp.name)
        self.records = []
        self.ledger = Ledger(Path(self.tmp.name) / 'ledger.jsonl')
        patches = [mock.patch.dict(os.environ, {**self.fake.env, 'ANTHROPIC_API_KEY': 'sk-should-not-pass',
                                                'CLAUDECODE': '1', 'CLAUDE_CODE_SESSION_ID': 'parent'}),
                   mock.patch.dict(llm_claude_code.LOGINS, clear=True),
                   mock.patch.object(llm_claude_code, 'RETRY_SECONDS', (0, 0, 0))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def conv(self, **kw):
        return conversation(None, SYSTEM, SCHEMA, model=MODEL, label='Alex', ledger=self.ledger, semaphore=NO_LIMIT,
                            on_call=self.records.append, effort='high', max_tokens=8000, ttl='5m', flex=False, **kw)

    def send(self, c, text, commit=True):
        return asyncio.run(c.send(text, {'kind': 'beat'} if commit else {'kind': 'probe'}, commit=commit))


class RouteTest(RouteBase):
    def test_first_turn_starts_a_session_and_later_turns_resume_it_at_the_last_reply(self):
        c = self.conv()
        self.assertIsInstance(c, llm_claude_code.ClaudeCodeConversation)
        replies = [self.send(c, f'turn {n}') for n in range(1, 6)]
        calls = [x['argv'] for x in self.fake.calls()]
        sid = flag(calls[0], '--session-id')
        self.assertTrue(sid)
        self.assertNotIn('--resume', calls[0])
        anchors = [m['anchor'] for m in c.messages if m['role'] == 'assistant']
        for argv, anchor in zip(calls[1:], anchors):
            # the same session, resumed at the entry the previous reply ended on: a plain --resume would make
            # Claude Code insert "No response requested." before the turn
            self.assertEqual((flag(argv, '--resume'), flag(argv, '--resume-session-at')), (sid, anchor))
            for absent in ('--session-id', '--fork-session', '--no-session-persistence'):
                self.assertNotIn(absent, argv)
        self.assertEqual([r.action['say'] for r in replies], [f'I remember {n} earlier turns.' for n in range(5)])
        self.assertEqual(replies[1].thinking, 'Thinking about turn 2.\n\nSome words beside the reply.')
        self.assertEqual([m['role'] for m in c.messages], ['user', 'assistant'] * 5)
        self.assertEqual({m['session'] for m in c.messages if m['role'] == 'assistant'}, {sid})
        self.assertEqual([p.stem for p in self.fake.sessions()], [sid])  # one transcript, appended to
        self.assertEqual(self.fake.synthetic(), [])
        self.assertNotIn('signature', json.dumps(c.messages))

    def test_the_fake_inserts_a_made_up_reply_on_a_plain_resume_as_claude_code_does(self):
        # what the route did before resuming at the last reply: from the third turn on, every reply is followed
        # by a made-up "No response requested." (the second turn follows an entry that is not sent)
        c = self.conv()
        real = c.args

        def plain(*a):
            argv = real(*a)
            if '--resume-session-at' in argv and '--fork-session' not in argv:
                i = argv.index('--resume-session-at')
                del argv[i:i + 2]
            return argv
        c.args = plain
        replies = [self.send(c, f'turn {n}') for n in range(1, 5)]
        self.assertNotIn('--resume-session-at', self.fake.calls()[-1]['argv'])
        self.assertEqual([r.action['say'] for r in replies],
                         ['I remember 0 earlier turns.', 'I remember 1 earlier turns.',
                          'I remember 2 earlier turns. And 1 other messages.',
                          'I remember 3 earlier turns. And 2 other messages.'])
        self.assertEqual([e['text'] for _, e in self.fake.synthetic()], ['No response requested.'] * 2)

    def test_prompt_schema_model_effort_pass_unchanged_with_the_stripping_flags(self):
        c = self.conv()
        text = 'Night 1 - "quoted" $HOME `x` ' + 'long ' * 40_000  # 200 KB: stdin, not an argument
        self.send(c, text)
        call = self.fake.calls()[0]
        argv = call['argv']
        self.assertEqual(argv[0], '-p')
        self.assertEqual(call['stdin'], text)
        self.assertEqual(flag(argv, '--system-prompt'), SYSTEM)
        self.assertEqual(json.loads(flag(argv, '--json-schema')), SCHEMA)
        self.assertEqual(flag(argv, '--model'), 'claude-haiku-4-5')
        self.assertEqual(flag(argv, '--effort'), 'high')
        self.assertEqual(flag(argv, '--tools'), '')
        self.assertEqual(flag(argv, '--setting-sources'), '')
        self.assertEqual(flag(argv, '--output-format'), 'stream-json')
        self.assertEqual(flag(argv, '--thinking-display'), 'summarized')
        for f in ('--strict-mcp-config', '--disable-slash-commands', '--verbose'):
            self.assertIn(f, argv)
        self.assertNotIn('--thinking', argv)  # thinking stays on except on a retry after the ceiling
        self.assertEqual(Path(call['cwd']).resolve(), self.fake.cwd.resolve())
        self.assertEqual(list(self.fake.cwd.iterdir()), [])
        self.assertEqual(call['env'], {'CLAUDE_CODE_MAX_OUTPUT_TOKENS': '8000', 'ANTHROPIC_API_KEY': None,
                                       'CLAUDECODE': None, 'CLAUDE_CODE_SESSION_ID': None, 'DISABLE_AUTO_COMPACT': '1',
                                       'CLAUDE_CODE_OAUTH_TOKEN': None})

    def test_a_probe_runs_on_an_unsaved_fork_and_leaves_the_session_as_it_was(self):
        c = self.conv()
        early = self.send(c, 'a probe before any turn', commit=False)  # dawn of day 1 can come first
        self.assertIn('earlier turns', early.action['say'])
        self.assertEqual(c.messages, [])
        self.send(c, 'turn one')
        sid, anchor = c.point()
        before, messages = self.fake.session(sid), json.loads(json.dumps(c.messages))
        probe = self.send(c, '>>> [A survey from the game organisers, outside the game.]', commit=False)
        self.assertEqual(probe.action['say'], 'Claim | none\nPlan | keep listening')
        self.assertEqual(self.fake.session(sid), before)
        self.assertEqual(c.messages, messages)
        self.assertEqual(len(self.fake.sessions()), 1)  # the forks were not saved
        self.send(c, 'turn two')
        calls = self.fake.calls()
        first_probe, _, probe_call, turn_two = (x['argv'] for x in calls)
        self.assertIn('--no-session-persistence', first_probe)
        self.assertNotIn('--resume', first_probe)
        self.assertNotIn('--session-id', first_probe)
        self.assertEqual(flag(probe_call, '--resume'), sid)
        self.assertEqual(flag(probe_call, '--resume-session-at'), anchor)
        for f in ('--fork-session', '--no-session-persistence'):
            self.assertIn(f, probe_call)
        # the seat's own turns go on in place, from its last reply
        self.assertEqual((flag(turn_two, '--resume'), flag(turn_two, '--resume-session-at')), (sid, anchor))
        self.assertNotIn('--fork-session', turn_two)
        self.assertEqual(self.records[2]['kind'], 'probe')
        self.assertTrue(self.records[2]['forked'])

    def test_output_ceiling_stops_the_call_retries_at_low_effort_on_a_fork_then_passes(self):
        self.fake.plan([{'kind': 'ok'}, {'kind': 'max_tokens'}, {'kind': 'ok'},
                        {'kind': 'max_tokens'}, {'kind': 'max_tokens'}, {'kind': 'ok'}])
        c = self.conv()
        self.send(c, 'turn one')
        sid, anchor = c.point()
        started = time.monotonic()
        reply = self.send(c, 'turn two')
        self.assertLess(time.monotonic() - started, 20)  # the fake waits 30 s after the ceiling unless stopped
        self.assertEqual(reply.action['say'], 'I remember 1 earlier turns.')  # the partial attempt is not in it
        cut, retry = (x['argv'] for x in self.fake.calls()[1:3])
        self.assertEqual((flag(cut, '--resume'), flag(cut, '--resume-session-at')), (sid, anchor))
        self.assertNotIn('--fork-session', cut)
        self.assertEqual((flag(retry, '--resume'), flag(retry, '--resume-session-at')), (sid, anchor))
        self.assertIn('--fork-session', retry)
        self.assertEqual(flag(retry, '--effort'), 'low')
        self.assertEqual(flag(retry, '--thinking'), 'disabled')
        self.assertEqual([r['stop'] for r in self.records], ['end_turn', 'max_tokens', 'end_turn'])
        self.assertTrue(self.records[1]['usage_estimated'])
        self.assertEqual(self.records[1]['usage']['output_tokens'], 8000)  # the ceiling it hit
        self.assertEqual(self.records[2]['effort'], 'low')
        fork = c.point()[0]
        self.assertNotEqual(fork, sid)
        passed = self.send(c, 'turn three')  # two cut-offs: the seat passes, as on the API
        self.assertEqual(passed.action, {})
        self.send(c, 'turn four')
        last = self.fake.calls()[-1]
        self.assertEqual(last['stdin'], 'turn three\n\nturn four')  # the passed turn's text is not lost
        self.assertEqual(flag(last['argv'], '--resume'), fork)
        self.assertIn('--resume-session-at', last['argv'])

    def test_a_reply_cut_inside_its_tool_call_is_logged_at_the_ceiling(self):
        self.fake.plan([{'kind': 'max_tokens_in_tool'}, {'kind': 'ok'}])
        reply = self.send(self.conv(), 'turn one')
        self.assertEqual(reply.action['say'], 'I remember 0 earlier turns.')
        self.assertEqual(self.records[0]['usage'], {'output_tokens': 8000})
        self.assertTrue(self.records[0]['usage_estimated'])
        self.assertEqual(self.records[0]['cost'], 8000 * 5 / 1e6)

    def test_failures_are_retried_and_four_failures_stop_the_seat(self):
        self.fake.plan([{'kind': 'exit'}, {'kind': 'is_error'}, {'kind': 'no_structured'}, {'kind': 'ok'},
                        {'kind': 'exit'}, {'kind': 'exit'}, {'kind': 'intervene'}, {'kind': 'is_error'}])
        c = self.conv()
        reply = self.send(c, 'turn one')
        self.assertEqual(reply.action['say'], 'I remember 0 earlier turns.')
        self.assertEqual([r['stop'] for r in self.records], ['error'] * 3 + ['end_turn'])
        self.assertIn('boom', self.records[0]['error'])
        self.assertIn('529 Overloaded', self.records[1]['error'])
        self.assertIn('no structured reply', self.records[2]['error'])
        ids = [flag(x['argv'], '--session-id') for x in self.fake.calls()]
        self.assertEqual(len(set(ids)), 4)  # a failed first turn starts afresh each time
        with self.assertRaises(SeatFailed):
            self.send(c, 'turn two')
        self.assertIn('previous response failed', self.records[6]['error'])
        self.assertEqual(len(self.fake.calls()), 8)

    def test_a_refusal_is_retried_once_then_the_seat_passes(self):
        self.fake.plan([{'kind': 'refusal'}, {'kind': 'reasoning_extraction'}])
        reply = self.send(self.conv(), 'turn one')
        self.assertEqual(reply.action, {})
        self.assertEqual([r['stop'] for r in self.records], ['refusal', 'refusal'])

    def test_claude_codes_own_messages_are_logged_without_the_account_or_the_home_directory(self):
        self.fake.plan([{'kind': 'leaky'}] * 4)
        home = Path(self.tmp.name) / 'home-of-the-player'
        with mock.patch.dict(os.environ, {'HOME': str(home)}), self.assertRaises(SeatFailed) as failed:
            self.send(self.conv(), 'turn one')
        self.assertEqual([r['stop'] for r in self.records], ['error'] * 4)
        logged = [str(failed.exception)] + [json.dumps(r) for r in self.records]
        for text in logged:
            self.assertNotIn('player.one@example.invalid', text)
            self.assertNotIn(str(home), text)
        self.assertIn('Not allowed for <email> (see ~/.claude/projects)', self.records[0]['error'])
        self.assertIn('boom: <email> at ~/.claude/projects', self.records[0]['error'])
        self.assertIn('<email>', str(failed.exception))

    def test_usage_and_api_equivalent_cost_are_recorded(self):
        self.send(self.conv(), 'turn one')
        r = self.records[0]
        usage = {'input_tokens': 100, 'cache_creation_input_tokens': 1000, 'cache_read_input_tokens': 5000,
                 'output_tokens': 200, 'output_tokens_details': {'thinking_tokens': 150},
                 'cache_creation': {'ephemeral_1h_input_tokens': 1000, 'ephemeral_5m_input_tokens': 0}}
        self.assertEqual(r['usage'], usage)
        # Haiku 4.5 list prices: $1 input, $2 one-hour cache write, $0.10 cache read, $5 output per million
        self.assertAlmostEqual(r['cost'], (100 * 1 + 1000 * 2 + 5000 * 0.1 + 200 * 5) / 1e6)
        self.assertEqual(r['cost'], llm.cost('claude-haiku-4-5', usage))
        self.assertEqual(r['model'], MODEL)
        self.assertEqual((r['route'], r['claude_code'], r['stop']), ('claude-code', '0.0.0-fake', 'end_turn'))
        # the subscription's usage windows, which Claude Code reports with every call, are not logged
        self.assertNotIn('subscription', r)
        self.assertNotIn('utilization', json.dumps(r))
        self.assertEqual(r['output'], json.dumps({'say': 'I remember 0 earlier turns.', 'whispers': [],
                                                  'nominate': None, 'vote': None, 'targets': [],
                                                  'slayer_shot': None}))
        line = json.loads((Path(self.tmp.name) / 'ledger.jsonl').read_text())
        self.assertEqual((line['cost'], line['label'], line['route']), (r['cost'], 'Alex', 'claude-code'))
        self.assertEqual((r['billing'], line['billing']), ('subscription', 'subscription'))
        self.assertEqual(llm.spec(MODEL), llm.spec('claude-haiku-4-5'))
        self.assertEqual(llm.spec('cc:claude-sonnet-4-5-20250929')['thinking'], 'budget')

    def test_budget_models_get_three_quarters_of_the_ceiling_for_thinking(self):
        c = conversation(None, SYSTEM, SCHEMA, model='cc:claude-sonnet-4-5-20250929', label='Alex', ledger=self.ledger,
                         semaphore=NO_LIMIT, effort='high', max_tokens=8000)
        self.send(c, 'turn one')
        argv = self.fake.calls()[0]['argv']
        self.assertEqual(flag(argv, '--max-thinking-tokens'), '6000')
        self.assertNotIn('--effort', argv)  # this model takes no effort setting (llm.MODELS)

    def test_set_up_errors_are_plain(self):
        with mock.patch.dict(os.environ, {'CLOCKTOWER_CLAUDE_BIN': str(Path(self.tmp.name) / 'missing')}):
            with self.assertRaisesRegex(RuntimeError, 'Claude Code CLI not found'):
                self.conv()
        with self.assertRaisesRegex(ValueError, 'no API price'):
            conversation(None, SYSTEM, SCHEMA, model='cc:haiku', label='Alex', ledger=self.ledger, semaphore=NO_LIMIT)

    def test_api_route_unchanged(self):
        c = conversation(object(), SYSTEM, SCHEMA, model='claude-haiku-4-5', label='Alex', ledger=self.ledger,
                         semaphore=NO_LIMIT, ttl='5m', flex=False)
        self.assertIs(type(c), llm.ClaudeConversation)
        for name in {*llm.MODELS, *llm.PRICES}:  # every other name stands for itself, so spec() is as before
            self.assertEqual(llm.base_model(name), name)


# what the fake's `auth status` says besides the login: the account's email address and organisation
PLANTED = (b'player.one@example.invalid', b'Example Players Guild', b'org-planted-0000')


_SOLVER_GAME = {}


def solver_game():
    """A simulated five-player game (random seats, no model), cut at the first dawn: what a seat's tool knows on day 1."""
    if not _SOLVER_GAME:
        from clocktower.solver.soundness import play
        g = next(g for g in (play(s, 5) for s in range(100, 200)) if g.day >= 2)
        events = [e for e in g.events if e['kind'] != 'game_over']
        dawn = next(i for i, e in enumerate(events) if e['kind'] == 'dawn')
        _SOLVER_GAME.update(names=list(g.names), events=events[:dawn + 1])
    return _SOLVER_GAME


def claim(character):
    return ['add_claims', {'claims': [{'seat': 'OTHER', 'character': character}]}]


def turn_claim():
    """A claim that is new in every turn of a seat (the fake picks the player and the character by the turn)."""
    return ['add_claims', {'claims': [{'seat': 'EACH_TURN_SEAT', 'character': 'EACH_TURN_CHARACTER'}]}]


ASK = ['ask', {'purpose': 'Can that player be the Demon?', 'for_decision': 'vote: yes on OTHER', 'operator': 'possible',
               'formula': {'seat': 'OTHER', 'demon': True}, 'honest_if_good': ['OTHER']}]


def server_args(argv):
    """The tool server's command line in a call's --mcp-config (None without one)."""
    cfg = flag(argv, '--mcp-config')
    return json.loads(cfg)['mcpServers']['tracker']['args'] if cfg else None


@unittest.skipUnless(HAVE_SAT, 'python-sat is not installed (pip install -e \'.[solver]\')')
class ToolRouteTest(RouteBase):
    """A seat with the logic tool: its turns may hold rounds of tool calls, answered by the real tool server."""

    def setUp(self):
        super().setUp()
        from clocktower.solver import seat_files
        self.sf = seat_files
        g = solver_game()
        self.names, self.gdir = g['names'], Path(self.tmp.name) / 'game'
        seat_files.sync_seat(self.gdir, 'Alex', g['events'])
        self.dir = seat_files.seat_dir(self.gdir, 'Alex')

    def tool_conv(self):
        sf, gdir, names = self.sf, self.gdir, self.names
        return self.conv(mcp_flags=sf.cli_flags(gdir, 'Alex', names), solver_dir=self.dir,
                         probe_mcp_flags=lambda cut: sf.cli_flags(gdir, 'Alex', names, read_only=True, upto=cut))

    def claims(self, name='claims.jsonl'):
        path = self.dir / name
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def test_a_turn_with_tool_rounds_is_accepted_its_reply_used_and_every_request_counted(self):
        self.fake.plan([{'kind': 'ok', 'tools': [[claim('Chef'), ASK], [['list_claims', {}]]]}])
        c = self.tool_conv()
        first = self.send(c, 'turn one')
        self.assertEqual(first.action['say'], 'I remember 0 earlier turns.')
        r = self.records[0]
        self.assertEqual(r['stop'], 'end_turn')
        self.assertEqual([(t['name'], t['request'], t['error']) for t in r['tool_calls']],
                         [('add_claims', 0, False), ('ask', 0, False), ('list_claims', 1, False)])
        self.assertEqual(r['tool_calls'][0]['input'], {'claims': [{'seat': self.names[1], 'character': 'Chef'}]})
        self.assertTrue(all(t['result_chars'] > 10 for t in r['tool_calls']))
        # k rounds of tool calls make k + 1 requests: each one's tools and input, which add up to the call's usage
        self.assertEqual([q['tools'] for q in r['requests']], [['add_claims', 'ask'], ['list_claims'], ['StructuredOutput']])
        for k in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'):
            self.assertEqual(sum(q[k] for q in r['requests']), r['usage'][k], k)
        self.assertEqual(r['usage']['cache_read_input_tokens'], 6000 * 2 + 5000)
        self.assertEqual(r['cost'], llm.cost(llm.base_model(MODEL), r['usage']))
        self.assertEqual([x['claim']['character'] for x in self.claims()], ['Chef'])  # the server entered it
        call = self.fake.calls()[0]
        argv = call['argv']
        self.assertEqual(server_args(argv)[server_args(argv).index('--dir') + 1], str(self.dir.resolve()))
        self.assertNotIn('--read-only', server_args(argv))
        self.assertEqual(flag(argv, '--allowedTools'), ','.join(self.sf.allowed_tools()))
        self.assertEqual(flag(argv, '--allowedTools').split(','),
                         ['mcp__tracker__ask', 'mcp__tracker__add_claims', 'mcp__tracker__withdraw_claim',
                          'mcp__tracker__list_claims'])
        self.assertEqual(flag(argv, '--tools'), '')  # still no built-in tool
        self.assertIn('--strict-mcp-config', argv)
        # the whole tool descriptions reach the model, and the CLI and its tool server can be stopped together
        self.assertEqual((call['mcp_description'], call['own_group']), (str(llm_claude_code.MAX_TOOL_DESCRIPTION), True))
        self.assertEqual([b['name'] for b in c.messages[1]['content'] if b['type'] == 'tool_use'],
                         ['mcp__tracker__add_claims', 'mcp__tracker__ask', 'mcp__tracker__list_claims',
                          'StructuredOutput'])
        log = [json.loads(x) for x in (self.dir / 'tool_calls.jsonl').read_text().splitlines()]
        answer = json.loads(log[1]['answer'])
        self.assertEqual((log[1]['tool'], answer['purpose'], log[1]['for_decision']),
                         ('ask', 'Can that player be the Demon?', f'vote: yes on {self.names[1]}'))
        self.assertIn('verdict', answer)
        # later turns resume at the entry the reply ended on, after the tool rounds, which the history keeps
        replies = [self.send(c, 'turn two'), self.send(c, 'turn three')]
        self.assertEqual([x.action['say'] for x in replies],
                         [f'I remember {n} earlier turns. I asked the tool in 2 rounds before.' for n in (1, 2)])
        anchors = [m['anchor'] for m in c.messages if m['role'] == 'assistant']
        for call, anchor in zip(self.fake.calls()[1:], anchors):
            self.assertEqual((flag(call['argv'], '--resume'), flag(call['argv'], '--resume-session-at')),
                             (c.messages[1]['session'], anchor))
            self.assertNotIn('--fork-session', call['argv'])
        self.assertEqual((self.records[1]['tool_calls'], len(self.records[1]['requests'])), ([], 1))
        self.assertEqual(self.fake.synthetic(), [])

    def test_a_probe_gets_the_read_only_tool_stopped_where_it_was_asked(self):
        self.fake.plan([{'kind': 'ok', 'tools': [[claim('Chef')]]}, {'kind': 'ok', 'tools': [[claim('Empath')]]},
                        {'kind': 'ok', 'tools': [[claim('Monk'), ['list_claims', {}]]]}])
        c = self.tool_conv()
        self.send(c, 'turn one')
        cut = self.sf.cut(self.gdir, 'Alex')
        self.assertEqual(cut[1], 1)
        self.send(c, 'turn two')  # the game went on while the probe asked at the cut was running
        probe = asyncio.run(c.send('>>> a survey', {'kind': 'probe', 'solver_cut': cut}, commit=False))
        self.assertIn('earlier turns', probe.action['say'])
        args = server_args(self.fake.calls()[2]['argv'])
        self.assertIn('--read-only', args)
        self.assertEqual(args[args.index('--upto') + 1], f'{cut[0]},{cut[1]}')
        self.assertNotIn('--upto', server_args(self.fake.calls()[1]['argv']))
        r = self.records[2]
        self.assertEqual([(t['name'], t['error']) for t in r['tool_calls']], [('add_claims', True), ('list_claims', False)])
        self.assertEqual(r['solver_cut'], cut)
        log = [json.loads(x) for x in (self.dir / 'tool_calls.jsonl').read_text().splitlines()]
        self.assertIn('outside the game', log[-2]['answer'])
        self.assertTrue(log[-1]['read_only'])
        self.assertIn('Chef', log[-1]['answer'])
        self.assertNotIn('Empath', log[-1]['answer'])  # entered after the probe was asked
        self.assertEqual([x['claim']['character'] for x in self.claims()], ['Chef', 'Empath'])

    def test_claims_of_an_attempt_that_is_not_used_are_set_aside(self):
        self.fake.plan([{'kind': 'ok', 'tools': [[claim('Chef')]]}, {'kind': 'max_tokens', 'tools': [[claim('Empath')]]},
                        {'kind': 'ok', 'tools': [[claim('Monk')]]}])
        c = self.tool_conv()
        self.send(c, 'turn one')
        reply = self.send(c, 'turn two')
        # the retry runs on a fork at turn one's reply: it remembers neither the cut attempt nor its claim
        self.assertEqual(reply.action['say'], 'I remember 1 earlier turns. I asked the tool in 1 rounds before.')
        self.assertEqual([x['claim']['character'] for x in self.claims()], ['Chef', 'Monk'])
        dropped = self.claims('claims.dropped.jsonl')
        self.assertEqual([(x['claim']['character'], x['dropped']) for x in dropped],
                         [('Empath', 'attempt 1 not used (max_tokens)')])
        cut = self.records[1]
        self.assertEqual((cut['stop'], cut['claims_dropped'], cut['usage_estimated']), ('max_tokens', 1, True))
        self.assertEqual([t['name'] for t in cut['tool_calls']], ['add_claims'])
        # the stopped call's estimate counts the input of both requests it streamed, and the ceiling as its output
        self.assertEqual((cut['usage']['input_tokens'], cut['usage']['cache_read_input_tokens'],
                          cut['usage']['output_tokens']), (10 + 100, 6000 + 5000, 8000))

    def test_a_tool_that_is_not_the_tool_servers_is_still_claude_code_stepping_in(self):
        self.fake.plan([{'kind': 'other_tool'}, {'kind': 'ok'},
                        {'kind': 'other_tool', 'name': 'mcp__other__peek'}, {'kind': 'ok'},
                        {'kind': 'ok', 'tools': [[['list_claims', {}]]]}, {'kind': 'ok'}])
        c = self.tool_conv()
        started = time.monotonic()
        for text in ('turn one', 'turn two'):
            self.assertIn('earlier turns', self.send(c, text).action['say'])
        self.assertLess(time.monotonic() - started, 20)  # the fake waits 30 s after the result unless stopped
        self.assertEqual([r['stop'] for r in self.records], ['error', 'end_turn', 'error', 'end_turn'])
        self.assertIn('files', self.records[0]['error'])
        # a seat without the tool takes a tool call (impossible there) as Claude Code stepping in, as before
        plain = self.conv()
        self.assertIn('earlier turns', self.send(plain, 'turn one').action['say'])
        self.assertEqual([r['stop'] for r in self.records[4:]], ['error', 'end_turn'])
        self.assertNotIn('tool_calls', self.records[4])
        self.assertNotIn('--mcp-config', self.fake.calls()[4]['argv'])
        self.assertIsNone(self.fake.calls()[4]['mcp_description'])

    def test_the_tool_descriptions_fit_the_limit_the_route_passes_on(self):
        # Claude Code cuts a tool description longer than its limit without a word to the server or the harness; the
        # route raises that limit for seats with the tool. The longest descriptions: 15 players
        from clocktower.solver import formula
        players = 'Alex,Blair,Casey,Drew,Ellis,Frankie,Gray,Harper,Indigo,Jules,Kai,Logan,Morgan,Noel,Parker'
        d = Path(self.tmp.name) / 'Alex'  # the server wants the folder named after the seat
        d.mkdir()
        (d / 'seat.json').write_text(json.dumps({'me': 'Alex', 'players': players.split(','), 'character': 'Mayor'}))
        asked = [{'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                  'params': {'protocolVersion': '2025-06-18', 'capabilities': {}}},
                 {'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'}]
        out = subprocess.run([sys.executable, '-m', 'clocktower.solver.tool_server', '--dir', str(d), '--seat', 'Alex',
                              '--players', players, '--read-only'], input=''.join(json.dumps(m) + '\n' for m in asked),
                             text=True, capture_output=True, timeout=60).stdout
        tools = json.loads(out.splitlines()[-1])['result']['tools']
        self.assertEqual([t['name'] for t in tools], list(formula.TOOL_NAMES))
        for tool in tools:
            self.assertLess(len(tool['description']), llm_claude_code.MAX_TOOL_DESCRIPTION, tool['name'])
        self.assertGreater(len(tools[0]['description']), 4096)  # the default limit would cut ask's description

    def test_a_tool_server_that_is_not_connected_is_retried(self):
        self.fake.plan([{'kind': 'ok', 'mcp_status': 'failed'}, {'kind': 'ok'}])
        reply = self.send(self.tool_conv(), 'turn one')
        self.assertEqual(reply.action['say'], 'I remember 0 earlier turns.')
        self.assertEqual([r['stop'] for r in self.records], ['error', 'end_turn'])
        self.assertIn('tool server is not connected (status: failed)', self.records[0]['error'])


class LoginTest(unittest.TestCase):
    """The login check (llm_claude_code.login) on each kind of login Claude Code 2.1.353 reported, with and without
    --claude-code-api-billing, against the fake's `auth status`."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeClaude(self.tmp.name)
        env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN')}
        for p in (mock.patch.dict(os.environ, {**env, **self.fake.env}, clear=True),
                  mock.patch.dict(llm_claude_code.LOGINS, clear=True)):
            p.start()
            self.addCleanup(p.stop)

    def check(self, api_billing, saved='claude.ai', **env):
        llm_claude_code.LOGINS.clear()
        with mock.patch.dict(os.environ, {'FAKE_CLAUDE_LOGIN': saved, **env}):
            return llm_claude_code.login(api_billing)

    def refused(self, api_billing, saved='claude.ai', **env):
        with self.assertRaises(llm_claude_code.LoginError) as e:
            self.check(api_billing, saved, **env)
        for secret in PLANTED:
            self.assertNotIn(secret.decode(), str(e.exception))
        return str(e.exception)

    def seen(self):
        """The key and token each `auth status` run was given."""
        return self.fake.auth()

    def test_a_subscription_login(self):
        self.assertEqual(self.check(False), {'billing': 'subscription', 'login': 'claude.ai'})
        self.assertIn('logged in with a Claude subscription (authMethod claude.ai)', self.refused(True))

    def test_an_api_key_in_the_environment(self):
        # without the option the key is withheld, so the saved subscription login is used
        self.assertEqual(self.check(False, ANTHROPIC_API_KEY='sk-test-key'), {'billing': 'subscription',
                                                                              'login': 'claude.ai'})
        self.assertEqual(self.check(True, ANTHROPIC_API_KEY='sk-test-key'), {'billing': 'api', 'login': 'api_key'})
        self.assertEqual([s['ANTHROPIC_API_KEY'] for s in self.seen()], [None, 'sk-test-key'])
        alone = self.refused(False, 'none', ANTHROPIC_API_KEY='sk-test-key')
        self.assertIn('not logged in', alone)
        self.assertIn('passed on only with --claude-code-api-billing', alone)
        self.assertNotIn('sk-test-key', alone)

    def test_a_saved_api_key(self):
        said = self.refused(False, 'console')
        self.assertIn('would bill the API (authMethod api_key, apiKeySource /login managed key)', said)
        self.assertIn('--claude-code-api-billing', said)
        self.assertEqual(self.check(True, 'console'), {'billing': 'api', 'login': 'api_key'})

    def test_an_oauth_token(self):
        self.assertEqual(self.check(False, 'none', CLAUDE_CODE_OAUTH_TOKEN='made-up'),
                         {'billing': 'subscription', 'login': 'oauth_token'})
        self.assertIn('authMethod oauth_token', self.refused(True, 'none', CLAUDE_CODE_OAUTH_TOKEN='made-up'))
        self.assertEqual([s['CLAUDE_CODE_OAUTH_TOKEN'] for s in self.seen()], ['made-up', 'made-up'])

    def test_no_login(self):
        for api_billing in (False, True):
            self.assertIn('Claude Code is not logged in (authMethod none)', self.refused(api_billing, 'none'))

    def test_what_cannot_be_read_is_refused(self):
        for api_billing in (False, True):
            self.assertIn('output not JSON', self.refused(api_billing, 'not_json'))  # an older Claude Code
            self.assertIn('gave no authMethod', self.refused(api_billing, 'no_field'))
            self.assertIn('does not know (authMethod third_party)', self.refused(api_billing, 'bedrock'))
            with mock.patch.dict(os.environ, {'CLOCKTOWER_CLAUDE_BIN': str(Path(self.tmp.name) / 'missing')}):
                self.assertIn('Claude Code CLI not found', self.refused(api_billing))

    def test_api_billing_from_a_source_not_seen_is_refused(self):
        self.assertIn('a source this route does not take it from', self.refused(True, 'other_source'))
        self.assertIn('would bill the API', self.refused(False, 'other_source'))

    def settings(self, value):
        (self.fake.home / 'settings.json').parent.mkdir(parents=True, exist_ok=True)
        (self.fake.home / 'settings.json').write_text(json.dumps(value))

    def plain(self, *argv):
        """What the fake's `auth status` reports when run as given (without the check's flag, or with it misplaced)."""
        done = subprocess.run([str(self.fake.bin), *argv], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              env={**os.environ, 'CLAUDE_CODE_OAUTH_TOKEN': 'fake'}, timeout=30)
        return {k: v for k, v in json.loads(done.stdout).items() if k in ('authMethod', 'apiKeySource')}

    def test_a_key_under_env_in_the_settings_files_is_not_taken_for_the_games_login(self):
        # the games' calls read no settings files, so they run on the token; the check must see the token too
        self.settings({'env': {'ANTHROPIC_API_KEY': 'sk-ant-fake'}})
        self.assertEqual(self.check(False, 'none', CLAUDE_CODE_OAUTH_TOKEN='fake'),
                         {'billing': 'subscription', 'login': 'oauth_token'})
        self.assertIn('authMethod oauth_token', self.refused(True, 'none', CLAUDE_CODE_OAUTH_TOKEN='fake'))
        self.assertTrue(all(s['argv'][:4] == ['--setting-sources', '', 'auth', 'status'] for s in self.seen()))
        # what the command says without the flag before `auth`
        for argv in (['auth', 'status'], ['auth', 'status', '--setting-sources', '']):
            self.assertEqual(self.plain(*argv), {'authMethod': 'api_key', 'apiKeySource': 'ANTHROPIC_API_KEY'})

    def test_a_key_helper_in_the_settings_files_is_not_taken_for_the_games_login(self):
        self.settings({'apiKeyHelper': 'echo sk-ant-fake'})
        self.assertEqual(self.check(False, 'none', CLAUDE_CODE_OAUTH_TOKEN='fake'),
                         {'billing': 'subscription', 'login': 'oauth_token'})
        self.assertIn('authMethod oauth_token', self.refused(True, 'none', CLAUDE_CODE_OAUTH_TOKEN='fake'))
        self.assertEqual(self.check(False), {'billing': 'subscription', 'login': 'claude.ai'})  # a saved login
        self.assertIn('authMethod claude.ai', self.refused(True))
        for argv in (['auth', 'status'], ['auth', 'status', '--setting-sources', '']):
            self.assertEqual(self.plain(*argv), {'authMethod': 'api_key_helper', 'apiKeySource': 'apiKeyHelper'})

    def test_the_login_is_checked_once_per_process(self):
        os.environ['FAKE_CLAUDE_LOGIN'] = 'claude.ai'
        first = llm_claude_code.login(False)
        c = conversation(None, SYSTEM, SCHEMA, model=MODEL, label='Alex', ledger=Ledger(Path(self.tmp.name) / 'l'),
                         semaphore=NO_LIMIT)
        self.assertEqual((first, c.billing), ({'billing': 'subscription', 'login': 'claude.ai'}, 'subscription'))
        self.assertEqual(len(self.seen()), 1)


def quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args)


class GameBase(unittest.TestCase):
    """Whole games through the engine with every seat on the fake CLI (no tests of its own)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeClaude(self.tmp.name)
        env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'MY_ANTHROPIC_API_KEY')}
        patches = [mock.patch.dict(os.environ, {**env, **self.fake.env}, clear=True),
                   mock.patch.dict(llm_claude_code.LOGINS, clear=True),
                   mock.patch.object(llm_claude_code, 'RETRY_SECONDS', (0, 0, 0)),
                   mock.patch.object(cli, 'GAMES', Path(self.tmp.name) / 'games')]  # its ledger.jsonl
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def run_game(self, out, days, extra=()):
        quiet(cli.main, ['run', '--model', MODEL, '--players', '5', '--days', str(days), '--seed', '3',
                         '--out', str(out), *extra])
        return json.loads((out / 'result.json').read_text())


class GameTest(GameBase):
    def test_a_game_runs_end_to_end_with_every_seat_on_the_route(self):
        self.assertNotIn('ANTHROPIC_API_KEY', os.environ)
        out = Path(self.tmp.name) / 'game'
        result = self.run_game(out, 1)
        config = json.loads((out / 'config.json').read_text())
        self.assertEqual(result['stopped'], 'stopped after day 1')
        self.assertEqual(config['model'], MODEL)  # these games are marked by the prefix
        self.assertEqual(set(result['models'].values()), {MODEL})
        self.assertEqual(len(result['models']), 5)
        calls = [json.loads(line) for line in (out / 'calls.jsonl').read_text().splitlines()]
        self.assertEqual(len(calls), len(self.fake.calls()))
        self.assertTrue(all(c['route'] == 'claude-code' and c['stop'] == 'end_turn' for c in calls))
        self.assertEqual(result['calls'], len(calls))
        self.assertAlmostEqual(result['cost'], round(sum(c['cost'] for c in calls), 4))
        self.assertEqual(result['tokens']['cache_read'], 5000 * len(calls))
        probes = [json.loads(line) for line in (out / 'probes.jsonl').read_text().splitlines()]
        self.assertTrue(probes and all(p.get('claim') == 'none' and 'error' not in p for p in probes))
        # the login was checked once, and only its billing and method were kept
        self.assertEqual(len(self.fake.auth()), 1)
        self.assertEqual((config['claude_code_billing'], config['claude_code_login']), ('subscription', 'claude.ai'))
        self.assertTrue(all(c['billing'] == 'subscription' for c in calls))
        # Claude Code's transcripts hold the account's email address; they stay in its own folder, and no file of
        # the game holds the address, the organisation from `auth status` or the subscription's usage windows
        self.assertTrue(all(b'player.one@example.invalid' in p.read_bytes() for p in self.fake.sessions()))
        self.assertFalse((out / 'sessions').exists())
        files = [p for p in out.rglob('*') if p.is_file()]
        self.assertGreater(len(files), 10)
        for path in files:
            data = path.read_bytes()
            for secret in PLANTED + (b'utilization', b'rate_limit', b'subscriptionType', b'"max"'):
                self.assertNotIn(secret, data, path)
        # each seat: one session, resumed turn after turn at its last reply; probes on unsaved forks
        self.assertEqual(len(self.fake.sessions()), 5)
        turns = [c['argv'] for c in self.fake.calls() if '--no-session-persistence' not in c['argv']]
        self.assertFalse(any('--fork-session' in argv for argv in turns))
        self.assertTrue(all(flag(argv, '--resume-session-at') for argv in turns if '--resume' in argv))
        self.assertEqual(self.fake.synthetic(), [])  # nothing made up in any seat's history
        for name in result['models']:
            convs = json.loads((out / 'conversations' / f'{name}.json').read_text())
            self.assertGreater(len(convs['messages']), 4)
            last = convs['messages'][-1]
            self.assertEqual(last['content'][-1]['name'], 'StructuredOutput')
            self.assertEqual(last['content'][-1]['input']['say'],
                             f"I remember {len(convs['messages']) // 2 - 1} earlier turns.")

    def test_a_stopped_game_resumes_each_seat_from_its_checkpoint(self):
        out = Path(self.tmp.name) / 'game'
        with mock.patch.dict(os.environ, {'FAKE_CLAUDE_FAIL_ON': 'Day 2, private time 1'}):
            first = self.run_game(out, 2)
        self.assertTrue(first['stopped'].startswith('seat failed'))
        self.assertTrue((out / 'checkpoint.pkl').exists())
        done = len(self.fake.calls())
        before = {flag(c['argv'], '--session-id') for c in self.fake.calls()} - {None}
        second = self.run_game(out, 2)
        self.assertEqual(second['stopped'], 'stopped after day 2')
        later = [c for c in self.fake.calls()[done:] if '--no-session-persistence' not in c['argv']]
        old = [c for c in later if flag(c['argv'], '--resume') in before]
        # every seat continues from its checkpoint (night 2 had already run past it), on a fork
        self.assertEqual(len({flag(c['argv'], '--resume') for c in old}), 5)
        for c in old:
            self.assertIn('--fork-session', c['argv'])
            self.assertTrue(flag(c['argv'], '--resume-session-at'))
        self.assertFalse(any('--session-id' in c['argv'] for c in later))
        self.assertTrue(all(Path(c['cwd']).resolve() == self.fake.cwd.resolve() for c in self.fake.calls()))
        calls = [json.loads(line) for line in (out / 'calls.jsonl').read_text().splitlines()]
        self.assertTrue(all(c['stop'] == 'end_turn' for c in calls))  # the log was cut back to the checkpoint
        for name in second['models']:
            replies = [m for m in json.loads((out / 'conversations' / f'{name}.json').read_text())['messages']
                       if m['role'] == 'assistant']
            # the seat went on from its checkpoint: its history holds every earlier reply and nothing else
            self.assertEqual(replies[-1]['content'][-1]['input']['say'],
                             f'I remember {len(replies) - 1} earlier turns.')
        self.assertEqual(self.fake.synthetic(), [])


    def test_a_game_on_api_billing_passes_the_key_and_records_the_billing(self):
        out = Path(self.tmp.name) / 'game'
        with mock.patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'sk-test-key'}):
            quiet(cli.main, ['run', '--model', MODEL, '--players', '5', '--days', '1', '--seed', '3', '--out',
                             str(out), '--claude-code-api-billing'])
        config = json.loads((out / 'config.json').read_text())
        self.assertEqual((config['claude_code_billing'], config['claude_code_login']), ('api', 'api_key'))
        calls = [json.loads(line) for line in (out / 'calls.jsonl').read_text().splitlines()]
        self.assertTrue(calls and all(c['billing'] == 'api' for c in calls))
        ledger = Path(self.tmp.name) / 'games' / 'ledger.jsonl'
        ledger = [json.loads(line) for line in ledger.read_text().splitlines()]
        self.assertTrue(all(e['billing'] == 'api' for e in ledger))
        self.assertTrue(all(c['env']['ANTHROPIC_API_KEY'] == 'sk-test-key' for c in self.fake.calls()))
        for path in out.rglob('*'):  # the key is passed on, never written down
            if path.is_file():
                self.assertNotIn(b'sk-test-key', path.read_bytes(), path)

    def test_a_login_that_bills_otherwise_starts_no_game(self):
        out = Path(self.tmp.name) / 'game'
        for saved, option in (('console', []), ('claude.ai', ['--claude-code-api-billing'])):
            llm_claude_code.LOGINS.clear()
            with mock.patch.dict(os.environ, {'FAKE_CLAUDE_LOGIN': saved}), self.assertRaises(SystemExit) as stop:
                quiet(cli.main, ['run', '--model', MODEL, '--players', '5', '--days', '1', '--seed', '3', '--out',
                                 str(out), *option])
            self.assertIn('no game started', str(stop.exception))
            for secret in PLANTED:
                self.assertNotIn(secret.decode(), str(stop.exception))
        self.assertFalse(out.exists())  # nothing written
        self.assertFalse((Path(self.tmp.name) / 'games' / 'ledger.jsonl').exists())
        self.assertEqual(self.fake.calls(), [])  # and no model called

    def test_without_cc_seats_the_option_is_ignored(self):
        configs = []
        for option in ([], ['--claude-code-api-billing']):
            out = Path(self.tmp.name) / f'random{len(option)}'
            with contextlib.redirect_stderr(io.StringIO()) as err:
                quiet(cli.main, ['run', '--model', 'random', '--players', '5', '--days', '1', '--seed', '3', '--out',
                                 str(out), *option])
            self.assertEqual('ignored' in err.getvalue(), bool(option))
            configs.append(json.loads((out / 'config.json').read_text()))
        self.assertEqual(configs[0], configs[1])
        self.assertFalse(any(k.startswith('claude_code') for k in configs[0]))
        self.assertEqual(self.fake.auth(), [])

    def test_each_start_checks_the_login_under_its_own_option(self):
        out = Path(self.tmp.name) / 'game'
        with mock.patch.dict(os.environ, {'FAKE_CLAUDE_FAIL_ON': 'Day 2, private time 1'}):
            first = self.run_game(out, 2)  # on the subscription, stopped by a failed seat
        self.assertTrue(first['stopped'].startswith('seat failed'))
        llm_claude_code.LOGINS.clear()
        with self.assertRaises(SystemExit):  # API billing asked for, but only the subscription login is there
            quiet(cli.main, ['run', '--model', MODEL, '--players', '5', '--days', '2', '--seed', '3', '--out',
                             str(out), '--claude-code-api-billing'])
        self.assertTrue((out / 'checkpoint.pkl').exists())
        llm_claude_code.LOGINS.clear()
        with mock.patch.dict(os.environ, {'ANTHROPIC_API_KEY': 'sk-test-key'}):
            quiet(cli.main, ['run', '--model', MODEL, '--players', '5', '--days', '2', '--seed', '3', '--out',
                             str(out), '--claude-code-api-billing'])
        result = json.loads((out / 'result.json').read_text())
        self.assertEqual(result['stopped'], 'stopped after day 2')
        # the config holds the billing of the latest start; every call record its own
        self.assertEqual(json.loads((out / 'config.json').read_text())['claude_code_billing'], 'api')
        billing = [json.loads(line)['billing'] for line in (out / 'calls.jsonl').read_text().splitlines()]
        self.assertEqual(billing, sorted(billing, key=lambda b: b == 'api'))  # the subscription's calls, then the API's
        self.assertEqual(set(billing), {'subscription', 'api'})

    def test_a_tournament_passes_the_option_to_every_run(self):
        plan = Path(self.tmp.name) / 'plan.json'
        plan.write_text(json.dumps({'out': str(Path(self.tmp.name) / 'p'), 'seed': 1, 'matchups': [
            {'name': 'a', 'good': MODEL, 'evil': MODEL, 'pairs': 1},
            {'name': 'b', 'good': MODEL, 'evil': 'random', 'pairs': 1}]}))
        for option in ([], ['--claude-code-api-billing']):
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed), self.assertRaises(SystemExit):
                cli.main(['tournament', str(plan), '--dry-run', *option])
            lines = printed.getvalue().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertTrue(all(line.endswith(' --claude-code-api-billing') == bool(option) for line in lines))


@unittest.skipUnless(HAVE_SAT, 'python-sat is not installed (pip install -e \'.[solver]\')')
class ToolGameTest(GameBase):
    """Whole games in which one team has the logic tool (--good-solver formula)."""

    TOOL = ['--good-solver', 'formula', '--private-beats', '2', '--public-beats', '1']
    # every turn and probe of a tool seat: one round with a new claim and a question, and a second round calling a tool
    # the server does not offer (Claude Code would not offer it either; the fake answers an error)
    TOOLS = json.dumps([[turn_claim(), ASK], [['check', {'assume': [{'seat': 'OTHER', 'drunk': True}]}]]])

    def teams(self, out):
        from clocktower.characters import GOOD
        start = json.loads((out / 'result.json').read_text())['starting']
        return sorted(n for n, c in start.items() if c in GOOD), sorted(n for n, c in start.items() if c not in GOOD)

    def check_tool_seat(self, out, name, rounds=2):
        """A good seat's tool after the game: one claim for each turn its history holds (probes enter none), each of
        those turns remembered with its tool rounds, and facts that are what the seat was shown."""
        from clocktower.solver.engine_feed import seat_view
        folder = out / 'solver' / name
        replies = [m for m in json.loads((out / 'conversations' / f'{name}.json').read_text())['messages']
                   if m['role'] == 'assistant']
        claims = [json.loads(x) for x in (folder / 'claims.jsonl').read_text().splitlines()]
        self.assertEqual(len(claims), len(replies), name)
        n = len(replies) - 1
        self.assertEqual(replies[-1]['content'][-1]['input']['say'],
                         f'I remember {n} earlier turns. I asked the tool in {n * rounds} rounds before.')
        events = [json.loads(x) for x in (out / 'events.jsonl').read_text().splitlines()]
        facts = [{k: v for k, v in json.loads(x).items() if k != 'src'}
                 for x in (folder / 'events.jsonl').read_text().splitlines()]
        view = seat_view([e for e in events if e['kind'] != 'game_over'], name)[2]
        self.assertEqual(facts, view[:len(facts)])
        self.assertIn('dawn', [f['type'] for f in facts])
        return claims

    def test_the_good_team_gets_the_tool_and_its_section_and_the_evil_team_plays_as_always(self):
        from clocktower.solver.prompt_sections import GOOD, with_section
        out = Path(self.tmp.name) / 'game'
        with mock.patch.dict(os.environ, {'FAKE_CLAUDE_TOOLS': self.TOOLS}):
            result = self.run_game(out, 1, self.TOOL)
        self.assertEqual(result['stopped'], 'stopped after day 1')
        good, evil = self.teams(out)
        config = json.loads((out / 'config.json').read_text())
        plain = player_system(5, llm.spec(MODEL)['memory'], 2)
        sha = lambda s: hashlib.sha256(s.encode()).hexdigest()[:12]  # noqa: E731
        self.assertEqual((config['good_solver'], config['evil_solver']), ('formula', 'off'))
        self.assertEqual((config['good_prompt_sha'], config['evil_prompt_sha']),
                         (sha(with_section(plain, 'good')), sha(plain)))
        seats_with_tool = set()
        for call in self.fake.calls():
            argv, system = call['argv'], flag(call['argv'], '--system-prompt')
            args = server_args(argv)
            if system == plain + '\n\n' + GOOD:
                seat = args[args.index('--seat') + 1]
                seats_with_tool.add(seat)
                self.assertEqual(args[args.index('--dir') + 1], str((out / 'solver' / seat).resolve()))
                probe = '--no-session-persistence' in argv
                self.assertEqual(('--read-only' in args, '--upto' in args), (probe, probe))
                self.assertEqual(flag(argv, '--allowedTools').split(','),
                                 ['mcp__tracker__ask', 'mcp__tracker__add_claims', 'mcp__tracker__withdraw_claim',
                                  'mcp__tracker__list_claims'])
                self.assertEqual(call['mcp_description'], '20000')
            else:  # the evil seats: the plain prompt, no tool, no tool flags, the environment of any cc: seat
                self.assertEqual(system, plain)
                self.assertIsNone(args)
                self.assertNotIn('--allowedTools', argv)
                self.assertIsNone(call['mcp_description'])
        self.assertEqual(sorted(seats_with_tool), good)
        self.assertEqual(sorted(p.name for p in (out / 'solver').iterdir()), good)
        calls = [json.loads(line) for line in (out / 'calls.jsonl').read_text().splitlines()]
        self.assertTrue(all(c['stop'] == 'end_turn' for c in calls))
        for c in calls:
            if c['label'] in good:
                self.assertEqual([(t['name'], t['error']) for t in c['tool_calls']],
                                 [('add_claims', c['kind'] == 'probe'), ('ask', False), ('check', True)])
                self.assertEqual([q['tools'] for q in c['requests']],
                                 [['add_claims', 'ask'], ['check'], ['StructuredOutput']])
            else:
                for key in ('tool_calls', 'requests', 'claims_dropped', 'solver_cut'):
                    self.assertNotIn(key, c)
        probes = [c for c in calls if c['kind'] == 'probe' and c['label'] in good]
        self.assertTrue(probes and all(len(c['solver_cut']) == 2 for c in probes))
        for name in good:
            self.check_tool_seat(out, name)
            log = [json.loads(x) for x in (out / 'solver' / name / 'tool_calls.jsonl').read_text().splitlines()]
            self.assertEqual({x['tool'] for x in log}, {'add_claims', 'ask'})  # check never reached the server
            self.assertEqual({x['read_only'] for x in log}, {True, False})
            answers = [json.loads(x['answer']) for x in log if x['tool'] == 'ask']
            self.assertTrue(answers and all('verdict' in a and 'asked' in a for a in answers))
            # the purpose and the decision are echoed in the answer, and recorded in the log
            self.assertTrue(all(a['purpose'] == 'Can that player be the Demon?' for a in answers))
            asks = [x for x in log if x['tool'] == 'ask']
            self.assertTrue(all(x['for_decision'].startswith('vote: yes on ') for x in asks))
        for name in evil:
            self.assertEqual(json.loads((out / 'conversations' / f'{name}.json').read_text())['system'], plain)
        self.assertEqual(self.fake.synthetic(), [])
        # the game ended: beside transcript.md, the transcript with the tool calls and every call in one file
        from clocktower.solver import merged_transcript
        merged = (out / 'transcript-with-tool.md').read_text().split('\n')
        self.assertTrue(merged_transcript._contains(merged, (out / 'transcript.md').read_text().split('\n')[:-1]))
        lines = [json.loads(x) for x in (out / 'tool_calls.jsonl').read_text().splitlines()]
        self.assertEqual(len(lines), sum(len((out / 'solver' / n / 'tool_calls.jsonl').read_text().splitlines())
                                         for n in good))
        self.assertEqual({x['status'] for x in lines}, {'played', 'belief probe'})
        self.assertEqual(sum('> 🔧' in line for line in merged), sum(len(c['tool_calls']) for c in calls
                                                                 if c['label'] in good and c['kind'] != 'probe')
                         + sum(1 for x in lines if x['status'] == 'belief probe'))

    def test_an_error_in_writing_the_transcript_with_the_tool_changes_nothing_else(self):
        from clocktower.solver import merged_transcript
        out, plain_out = Path(self.tmp.name) / 'game', Path(self.tmp.name) / 'same-game'
        with mock.patch.dict(os.environ, {'FAKE_CLAUDE_TOOLS': self.TOOLS}):
            with mock.patch.object(merged_transcript, 'build', side_effect=RuntimeError('broken')), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                result = self.run_game(out, 1, self.TOOL)
            same = self.run_game(plain_out, 1, self.TOOL)
        self.assertIn('transcript-with-tool.md not written (RuntimeError: broken)', err.getvalue())
        self.assertEqual((result['winner'], result['stopped'], result['calls']),
                         (same['winner'], same['stopped'], same['calls']))
        files = lambda d: sorted(str(p.relative_to(d)) for p in d.rglob('*') if p.is_file())  # noqa: E731
        self.assertEqual(files(out), sorted(set(files(plain_out)) - {'transcript-with-tool.md', 'tool_calls.jsonl'}))

    def test_with_the_tool_off_the_seats_prompts_flags_and_records_have_nothing_of_it(self):
        out = Path(self.tmp.name) / 'game'
        result = self.run_game(out, 1)
        plain = player_system(5, llm.spec(MODEL)['memory'], 6)
        for call in self.fake.calls():
            self.assertEqual(flag(call['argv'], '--system-prompt'), plain)
            for f in ('--mcp-config', '--allowedTools'):
                self.assertNotIn(f, call['argv'])
            self.assertIsNone(call['mcp_description'])
            self.assertFalse(call['own_group'])
        config = json.loads((out / 'config.json').read_text())
        for key in ('good_solver', 'evil_solver', 'good_prompt_sha', 'evil_prompt_sha'):
            self.assertNotIn(key, config)
        for name in ('solver', 'transcript-with-tool.md', 'tool_calls.jsonl'):
            self.assertFalse((out / name).exists())
        for c in [json.loads(line) for line in (out / 'calls.jsonl').read_text().splitlines()]:
            for key in ('tool_calls', 'requests', 'claims_dropped', 'solver_cut'):
                self.assertNotIn(key, c)
        for name in result['models']:
            self.assertEqual(json.loads((out / 'conversations' / f'{name}.json').read_text())['system'], plain)

    def test_a_restored_game_rewinds_each_tool_seats_facts_and_claims(self):
        tools = json.dumps([[turn_claim(), ASK]])
        out = Path(self.tmp.name) / 'game'
        with mock.patch.dict(os.environ, {'FAKE_CLAUDE_TOOLS': tools, 'FAKE_CLAUDE_FAIL_ON': 'Day 2, private time 2'}):
            first = self.run_game(out, 2, self.TOOL)
        self.assertTrue(first['stopped'].startswith('seat failed'))
        good, evil = self.teams(out)
        before = {name: len((out / 'solver' / name / 'claims.jsonl').read_text().splitlines()) for name in good}
        # a resume with another tool setting is refused, and changes nothing
        with self.assertRaises(SystemExit) as refused:
            self.run_game(out, 2, ['--private-beats', '2', '--public-beats', '1'])
        self.assertIn('--good-solver formula', str(refused.exception))
        with mock.patch.dict(os.environ, {'FAKE_CLAUDE_TOOLS': tools}):
            second = self.run_game(out, 2, self.TOOL)
        self.assertEqual(second['stopped'], 'stopped after day 2')
        plain = player_system(5, llm.spec(MODEL)['memory'], 2)
        for call in self.fake.calls():
            if '--mcp-config' not in call['argv']:  # the evil seats: the plain prompt, no tool, no tool flags
                self.assertEqual(flag(call['argv'], '--system-prompt'), plain)
                self.assertNotIn('--allowedTools', call['argv'])
        for name in good:
            folder = out / 'solver' / name
            self.assertEqual(len(list(folder.glob('events.rewound-*.jsonl'))), 1)
            dropped = [json.loads(x) for x in (folder / 'claims.dropped.jsonl').read_text().splitlines()]
            # the turns after the checkpoint (night 2, and day 2's first private time) are played again, and the
            # claims entered in them the first time are set aside
            self.assertTrue(dropped)
            self.assertEqual({x['dropped'] for x in dropped}, {'the game resumed from its checkpoint'})
            claims = self.check_tool_seat(out, name, rounds=1)  # one claim per turn the restored history holds
            self.assertLess(before[name] - len(dropped), len(claims))  # those kept, then the turns played again
        calls = [json.loads(line) for line in (out / 'calls.jsonl').read_text().splitlines()]
        self.assertTrue(all(c['stop'] == 'end_turn' for c in calls))

    def test_a_team_with_the_tool_needs_a_cc_model_in_every_seat(self):
        out = Path(self.tmp.name) / 'game'
        # the last: in the swapped game the tool goes with the good team's models to the evil side, where the Imp is
        # given an API model
        for extra in (['--good-model', 'claude-haiku-4-5'], ['--seat-model', 'good:claude-haiku-4-5:1'],
                      ['--swap', '--seat-model', 'Imp:claude-haiku-4-5']):
            with self.assertRaises(SystemExit) as refused:
                quiet(cli.main, ['run', '--model', MODEL, '--players', '5', '--days', '1', '--seed', '3', '--out',
                                 str(out), '--good-solver', 'formula', *extra])
            self.assertIn('needs a Claude Code model', str(refused.exception))
        self.assertFalse(out.exists())
        self.assertEqual(self.fake.calls(), [])


if __name__ == '__main__':
    unittest.main()
