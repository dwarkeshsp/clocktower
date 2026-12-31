"""The Codex route: a player seat played through the Codex CLI, on a ChatGPT subscription.

A model name 'codex:MODEL' (e.g. 'codex:gpt-6.1-sol') selects this route (llm.conversation). Each seat is one Codex
thread driven by `codex exec --json`: the seat's first turn starts the thread, every later turn resumes it. Codex
keeps the thread (each turn's text, the model's encrypted reasoning, its reply) in a session file of its own and sends
it back whole, reasoning included, so a turn sends only the new text.

Billing. The CLI runs under the login Codex has saved. OPENAI_* and CODEX_* variables (but CODEX_HOME) are not passed
on, and `login()` (`codex login status`, run once before the first turn) lets a game start only on a ChatGPT login, so
an API key is never billed. A subscription call costs no money, so the ledger (which `--budget` caps) counts 0 and
keeps the price at API list prices as `list_price`; the logs' `cost` is that figure. When the plan's allowance runs
out the game stops at once (SeatFailed) and resumes from its checkpoint later. An account that holds bought credits
may have them used by Codex beyond the allowance: this route cannot see or prevent that.

The request is stripped of Codex's own context: the player system prompt replaces Codex's (`model_instructions_file`),
the user's config, rules, skills, apps, web search, project files and environment notes are left out, and a copy of
Codex's model catalog without the tool settings (`model_catalog_json`) removes its shell and code tools. Games run in
a Codex home of their own (`game_home`), which holds only links to the login: Codex always reads the AGENTS.md of its
home, and no setting stops it, so in the user's own home their personal instructions would reach every player. As a
check, `outside_text` reads what Codex recorded for each turn, and a message that is neither the player prompt nor the
turn's text stops the game. What Codex
0.180.0 still adds, seen by pointing it at a local server: one inert tool (`request_user_input`, about 400 tokens, on
the thread's first turn). Reasoning effort, all-turn reasoning context and the strict reply schema are sent as the API
class sends them; reasoning summaries are 'concise' or 'auto' as there, and verbosity is the API's default (medium).

Differences from the API class that no setting removes:
- Codex has no output limit to set, so `max_tokens` is not enforced; a turn whose output went past it is marked
  `over_ceiling` in calls.jsonl;
- Codex, not the game, would compact a thread that outgrows the model's context window; the automatic threshold is
  set out of reach, so such a turn fails instead.

A thread is only ever continued at a seat's last committed reply. Codex can resume or fork a thread only at its end, so
the reply records the session file's size there; when the file has grown since (a failed attempt, or a game restored
from an earlier checkpoint), the turn runs on a branch: a new thread whose file is a copy of the first part. Codex's
earlier files are never changed. A probe (`commit=False`) always runs on such a branch, which is deleted afterwards.

The game folder gets the same files as an API game. Codex's session files stay in the games' Codex home (its sessions/
folder); a stopped game resumes from them on the same machine. Codex's own messages are logged without email addresses or the
home directory.

Environment: CLOCKTOWER_CODEX_BIN (the CLI to run, default `codex`), CLOCKTOWER_CODEX_DIR (where the prompt, schema and
catalog files and the empty working directory go; default a folder in the system temp directory), CODEX_HOME (where
the login is; default ~/.codex), CLOCKTOWER_CODEX_HOME (the games' Codex home; default ~/.clocktower/codex).
"""
from __future__ import annotations
import asyncio
import contextlib
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from .base import NO_LIMIT, Conversation, LoginError, Reply, SeatFailed
from .models import PRICES, base_model, cost, spec
from .claude_code import private

CALL_TIMEOUT = 900           # seconds for one CLI call, as the API client's timeout
RETRY_SECONDS = (5, 20, 60)  # pause before retrying a failed call (attempts 2, 3, 4)
STATUS_TIMEOUT = 30
NEEDED = ('--ignore-user-config', '--web-search', '--effort', '--reasoning-summary', '--verbosity', '--output-schema')
LINE_LIMIT = 64 * 2 ** 20
LONG_CONTEXT = 272_000       # input tokens past which OpenAI's list price is x2 in, x1.5 out (as OpenAIConversation)
USAGE_LIMIT = 'usage limit'  # in Codex's message when the plan's allowance is spent
OFF = ('shell_tool', 'unified_exec', 'multi_agent', 'multi_agent_v2', 'apps', 'plugins', 'goals', 'hooks',
       'image_generation', 'view_image', 'browser_use', 'computer_use', 'in_app_browser', 'tool_suggest', 'sleep_tool',
       'memories', 'skill_mcp_dependency_install', 'workspace_dependencies', 'model_catalog_in_context',
       'model_catalog_lookup', 'guardian_approval', 'shell_snapshot')
TOOL_SETTINGS = ('tool_mode', 'apply_patch_tool_type', 'multi_agent_version')  # catalog keys that give a model tools
SETTINGS = {'approval_policy': 'never', 'include_permissions_instructions': False, 'include_environment_context': False,
            'include_apps_instructions': False, 'include_collaboration_mode_instructions': False,
            'skills.include_instructions': False, 'skills.bundled.enabled': False, 'project_doc_max_bytes': 0,
            'model_auto_compact_token_limit': 100_000_000}
USAGE_KEYS = ('input_tokens', 'cached_input_tokens', 'cache_write_input_tokens', 'output_tokens',
              'reasoning_output_tokens')


def child_env():
    """The user's environment without anything that would bill the API or change the login, in the games' home."""
    return {**{k: v for k, v in os.environ.items() if not k.startswith(('OPENAI_', 'CODEX_'))},
            'CODEX_HOME': str(game_home())}


def codex_command(command=None):
    cmd = command or os.environ.get('CLOCKTOWER_CODEX_BIN') or 'codex'
    cmd = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
    if not shutil.which(cmd[0]):
        raise LoginError(f'Codex CLI not found: {cmd[0]} (install it, or set CLOCKTOWER_CODEX_BIN)')
    return cmd


def game_home():
    """The Codex home games run in, made if missing: links to the user's login (Codex refreshes it through the link, so
    both homes keep one login) and nothing else of theirs. A home holding instructions of its own is refused."""
    home = Path(os.environ.get('CLOCKTOWER_CODEX_HOME') or Path.home() / '.clocktower' / 'codex').absolute()
    user = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').absolute()
    if home == user:
        raise LoginError('CLOCKTOWER_CODEX_HOME must not be your own Codex home: its AGENTS.md would reach the players.')
    home.mkdir(parents=True, exist_ok=True)
    for name in ('auth.json', 'auth.lock'):
        link = home / name
        if link.is_symlink() and Path(os.readlink(link)) != user / name:
            link.unlink()
        if not link.is_symlink() and not link.exists():
            with contextlib.suppress(FileExistsError):  # another game made it meanwhile
                link.symlink_to(user / name)
    if found := [n for n in ('AGENTS.md', 'AGENTS.override.md') if (home / n).exists()]:
        raise LoginError(f'{home} holds {found[0]}, which Codex would show to every player; remove it.')
    return home


def _run(cmd, *args):
    try:
        return subprocess.run([*cmd, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=child_env(),
                              timeout=STATUS_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise LoginError(f'`{cmd[0]} {" ".join(args)}` could not be run ({type(e).__name__}); no game started.') from None


LOGINS = {}  # command -> login(): checked once per process


def login(command=None):
    """{'billing': 'subscription', 'login': 'chatgpt', 'version': ..., 'catalog': Codex's models}; LoginError unless
    Codex is logged in with ChatGPT. Its status text is never repeated: for an API key it shows part of the key."""
    cmd = codex_command(command)
    key = tuple(cmd)
    if key in LOGINS:
        return LOGINS[key]
    flags = _run(cmd, 'exec', '--help').stdout
    if missing := [f for f in NEEDED if f not in flags]:
        raise LoginError(f'This Codex is too old for codex: models (`codex exec` has no {", ".join(missing)}); no game '
                         'started. Update it, or point CLOCKTOWER_CODEX_BIN at a newer one (0.180.0 is known to work).')
    done = _run(cmd, 'login', 'status')
    said = (done.stdout + done.stderr).lower()
    if 'logged in using chatgpt' not in said:
        found = 'is not logged in' if 'not logged in' in said else 'is logged in with something other than ChatGPT'
        raise LoginError(f'Codex {found}, and codex: models play only on a ChatGPT subscription; no game started. Run '
                         '`codex login` and sign in with ChatGPT, then start the game again.')
    try:
        catalog = json.loads(_run(cmd, 'debug', 'models').stdout)
        models = {m['slug']: m for m in catalog['models']}
    except (ValueError, KeyError, TypeError):
        raise LoginError('`codex debug models` gave no model list; no game started. Update Codex and try again.') from None
    version = _run(cmd, '--version').stdout.strip().split(' ')[-1]
    LOGINS[key] = {'billing': 'subscription', 'login': 'chatgpt', 'version': version, 'catalog': catalog,
                   'models': models}
    return LOGINS[key]


def plain_catalog(catalog):
    """Codex's model catalog with nothing that gives a model tools."""
    models = [{**{k: v for k, v in m.items() if k not in TOOL_SETTINGS}, 'experimental_supported_tools': [],
               'supports_search_tool': False} for m in catalog['models']]
    return {**catalog, 'models': models}


def toml(value):
    return json.dumps(value)  # strings, booleans and integers read the same in TOML


class Run:
    """What one `codex exec --json` call printed."""

    def __init__(self):
        self.thread = self.totals = self.error = None
        self.thoughts, self.messages, self.other = [], [], []
        self.stderr = ''

    def feed(self, raw):
        try:
            e = json.loads(raw)
        except ValueError:
            return
        if not isinstance(e, dict):
            return
        kind, item = e.get('type'), e.get('item') or {}
        if kind == 'thread.started':
            self.thread = e.get('thread_id')
        elif kind == 'item.completed':
            if item.get('type') == 'reasoning':
                self.thoughts.append(item.get('text') or '')
            elif item.get('type') == 'agent_message':
                self.messages.append(item.get('text') or '')
            else:
                self.other.append(item.get('type'))
        elif kind == 'turn.completed':
            self.totals = {k: (e.get('usage') or {}).get(k, 0) for k in USAGE_KEYS}
        elif kind in ('turn.failed', 'error'):
            self.error = str((e.get('error') or {}).get('message') or e.get('message') or 'failed')

    def action(self):
        try:
            out = json.loads(self.messages[-1])
        except (IndexError, ValueError):
            return None
        return out if isinstance(out, dict) else None

    def message(self):
        if self.totals is None and not self.error:
            return private(f'no result: {self.stderr[-500:]}')
        return private(self.error or ('' if self.action() is not None else 'the reply was not JSON'))

    def ok(self):
        return bool(self.totals is not None and not self.error and self.thread and self.action() is not None)


class CodexConversation(Conversation):
    """A seat played through the Codex CLI (see the module docstring). Same `send` as the API classes. A reply in
    `messages` carries its thread, the size of the thread's file and its token totals there, so a game restored from
    a checkpoint continues each seat from the right point."""

    def __init__(self, system, schema, *, command=None, workdir=None, **kw):
        super().__init__(system, schema, **kw)
        self.cli_model = base_model(self.model)
        if self.cli_model not in PRICES:
            raise ValueError(f'{self.model}: no API price for {self.cli_model} (llm.PRICES), so its cost cannot be logged')
        self.command = codex_command(command)
        checked = login(self.command)
        self.billing, self.version = checked['billing'], checked['version']
        entry = checked['models'].get(self.cli_model)
        if not entry:
            raise ValueError(f'{self.model}: Codex {self.version} does not offer {self.cli_model}; it has '
                             + ', '.join(checked['models']))
        efforts = [x.get('effort') for x in entry.get('supported_reasoning_levels') or []]
        if efforts and self.effort not in efforts:
            raise ValueError(f'{self.model}: Codex offers effort {", ".join(map(str, efforts))}, not {self.effort}')
        self.dir = Path(workdir or os.environ.get('CLOCKTOWER_CODEX_DIR')
                        or Path(tempfile.gettempdir()) / f'clocktower-codex-{os.getuid()}')
        self.files = {'prompt.md': system, 'schema.json': json.dumps(schema),
                      'catalog.json': json.dumps(plain_catalog(checked['catalog']))}

    def file(self, name):
        """The path of one of this seat's input files, written if missing (seats with the same text share it)."""
        text = self.files[name]
        path = self.dir / f'{hashlib.sha256(text.encode()).hexdigest()[:16]}-{name}'
        if not path.exists():
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f'.{uuid.uuid4().hex}')
            tmp.write_text(text)
            os.replace(tmp, path)
        return str(path)

    def point(self):
        """The last committed reply ({'thread', 'size', 'totals', ...}), or None before the first."""
        return next((m for m in reversed(self.messages) if m.get('role') == 'assistant'), None)

    def pending(self):
        """The turn texts since the last committed reply."""
        out = []
        for m in reversed(self.messages):
            if m.get('role') == 'assistant':
                break
            out.append(m['content'])
        return out[::-1]

    @staticmethod
    def session_file(thread):
        return next((game_home() / 'sessions').rglob(f'rollout-*{thread}.jsonl'), None)

    def outside_text(self, path, start, prompt):
        """What Codex recorded from byte `start` of a session file as input to the model, besides the player prompt and
        this turn's text: '' when clean."""
        with path.open('rb') as f:
            f.seek(start)
            lines = f.read().splitlines()
        for line in lines:
            e = json.loads(line)
            item = e.get('payload') or {}
            if e.get('type') != 'response_item' or item.get('type') != 'message' or item.get('role') == 'assistant':
                continue
            for part in item.get('content') or []:
                text = (part.get('text') or '').strip()
                if text not in (self.system.strip(), prompt.strip()):
                    return f'{item.get("role")} message of {len(text)} characters'
        return ''

    def branch(self, point):
        """A new thread holding `point`'s thread up to that reply; returns its id."""
        source = self.session_file(point['thread'])
        new = str(uuid.uuid4())
        with source.open('rb') as f:
            head = f.read(point['size'])
        target = source.with_name(source.name.replace(point['thread'], new))
        target.write_bytes(head.replace(point['thread'].encode(), new.encode()))
        return new

    def args(self, thread=None):
        settings = {**SETTINGS, 'model_instructions_file': self.file('prompt.md'),
                    'model_catalog_json': self.file('catalog.json')}
        args = ['exec', '--json', '--ignore-user-config', '--ignore-rules', '--skip-git-repo-check',
                '--sandbox', 'read-only', '--web-search', 'disabled', '--model', self.cli_model,
                '--effort', self.effort, '--reasoning-summary', spec(self.model)['summary'], '--verbosity', 'medium',
                '--output-schema', self.file('schema.json')]
        for f in OFF:
            args += ['--disable', f]
        for k, v in settings.items():
            args += ['--config', f'{k}={toml(v)}']
        return args + (['resume', thread, '-'] if thread else ['-'])

    async def call(self, args, prompt) -> Run:
        run = Run()
        cwd = self.dir / 'empty'
        cwd.mkdir(parents=True, exist_ok=True)
        try:
            proc = await asyncio.create_subprocess_exec(
                *self.command, *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, cwd=cwd, env=child_env(), limit=LINE_LIMIT)
        except OSError as e:
            run.error = f'could not start {self.command[0]}: {e}'
            return run
        try:
            async with asyncio.timeout(CALL_TIMEOUT):
                out, err = await proc.communicate(prompt.encode())
            run.stderr = err.decode(errors='replace').strip()
            for line in out.splitlines():
                run.feed(line)
        except TimeoutError:
            run.error = f'no result within {CALL_TIMEOUT} s'
        finally:
            if proc.returncode is None:  # timed out, or cancelled because the game stopped: leave no process behind
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                await proc.wait()
        return run

    def usage(self, run, point):
        """This turn's tokens in the shape every conversation records (Codex reports the thread's running total)."""
        if run.totals is None:
            return {}
        before = (point or {}).get('totals') or {}
        u = {k: run.totals[k] - before.get(k, 0) for k in USAGE_KEYS}
        read, write = u['cached_input_tokens'], u['cache_write_input_tokens']
        return {'input_tokens': u['input_tokens'] - read - write, 'cache_read_input_tokens': read,
                'cache_creation_input_tokens': write, 'output_tokens': u['output_tokens'],
                'output_tokens_details': {'thinking_tokens': u['reasoning_output_tokens']}}

    def price(self, usage):
        if sum(v for k, v in usage.items() if k.endswith('input_tokens')) > LONG_CONTEXT:
            usage = {**{k: v * 2 for k, v in usage.items() if k.endswith('input_tokens')},
                     'output_tokens': usage['output_tokens'] * 1.5}
        return cost(self.cli_model, usage)

    async def send(self, text, meta=None, commit=True) -> Reply:
        """One turn. With commit=False (a probe) the turn runs on a branch that is then deleted."""
        prompt = '\n\n'.join([*self.pending(), text])
        point = self.point()
        if commit:
            self.messages.append({'role': 'user', 'content': text})
        run = None
        for attempt in range(4):
            self.ledger.check()
            thread = None
            if point:
                source = self.session_file(point['thread'])
                if source is None:
                    raise SeatFailed(f'{self.label} ({self.model}): Codex no longer has this seat\'s thread '
                                     f'{point["thread"]} under {private(str(game_home()))}/sessions')
                at_tip = source.stat().st_size == point['size']
                thread = point['thread'] if commit and at_tip else self.branch(point)
            start = time.monotonic()
            async with (self.semaphore if commit else NO_LIMIT):
                run = await self.call(self.args(thread), prompt)
            usage = self.usage(run, point)
            spent = self.price(usage)
            self.ledger.add(0.0, label=self.label, route='codex', billing=self.billing, list_price=spent)
            ok = run.ok()
            saved = self.session_file(run.thread) if run.thread else None
            if ok and commit and saved is None:
                ok, run.error = False, 'Codex kept no session file for the turn'
            outside = self.outside_text(saved, point['size'] if point else 0, prompt) if ok and saved else ''
            extra = {'route': 'codex', 'billing': self.billing, 'codex': self.version, 'session': run.thread,
                     'forked': bool(thread and thread != point['thread']), 'text': '\n'.join(run.messages[:-1]),
                     'items': run.other, 'over_ceiling': usage.get('output_tokens', 0) > self.max_tokens,
                     'outside_text': outside, 'error': '' if ok else run.message()}
            thinking = '\n\n'.join(filter(None, run.thoughts))
            self.record(meta, attempt, 'end_turn' if ok else 'error', start, spent, usage, thinking,
                        run.messages[-1] if run.messages else '', {k: v for k, v in extra.items() if v})
            if saved is not None and not commit:
                saved.unlink()
            if outside:
                raise SeatFailed(f'{self.label} ({self.model}): Codex {self.version} put text of its own before the '
                                 f'player ({outside}); the game stops rather than play with it')
            if ok:
                if commit:
                    self.messages.append({'role': 'assistant', 'content': run.messages[-1], 'thinking': thinking,
                                          'thread': run.thread, 'size': saved.stat().st_size, 'totals': run.totals})
                return Reply(run.action(), thinking)
            if USAGE_LIMIT in run.message().lower():
                break  # waiting seconds will not help: stop, and resume the game when the allowance is back
            if attempt < 3:
                await asyncio.sleep(RETRY_SECONDS[attempt])
        raise SeatFailed(f'{self.label} ({self.model}): no usable reply; last: {run.message()[:300]}')
