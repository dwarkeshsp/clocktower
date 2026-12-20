"""The Claude Code route: a player seat played through the Claude Code CLI, on a Claude subscription by default.

A model name 'cc:MODEL' (e.g. 'cc:claude-haiku-4-5') selects this route (llm.conversation). Each seat is one
Claude Code session driven by `claude -p` in non-interactive mode: the seat's first turn starts the session
(`--session-id`), every later turn resumes it at the transcript entry its last reply ended on (`--resume`
with `--resume-session-at`; a plain `--resume` makes Claude Code insert a synthetic "No response requested."
reply before the turn). Claude Code keeps the conversation (each turn's text, the model's thinking blocks with
their signatures, its reply) in its own transcript, so a turn sends only the new text.

Billing. The CLI runs under the login Claude Code has saved for the user (or CLAUDE_CODE_OAUTH_TOKEN). By default
the child process gets no ANTHROPIC_* variable, and `login()` (`claude auth status`, run once before the first turn,
reading no settings files, as the calls do not) lets a game start only if that login is a Claude subscription. With
`api_billing` (cli --claude-code-api-billing) ANTHROPIC_API_KEY is passed on if set, and the game starts only if
Claude Code reports API billing, so neither setting silently uses the other kind of account. Each start of a game
(a resume too) checks again under the option it is given. The billing is recorded in config.json (that start's) and
in every call record and ledger line.

The request is stripped of Claude Code's own context: the player system prompt replaces Claude Code's
(`--system-prompt`), no tools (`--tools ""`), no MCP servers, skills, commands or settings files, and the
process runs in an empty working directory. What Claude Code still adds: one line before the system prompt,
a first-turn block of reminders (environment, model name, date, account context with the account's email
address), on each later turn the tool result that closes the previous reply with a short reminder in it, and the
reply schema as a `StructuredOutput` tool the model must call.

Per-turn rules, as in the API classes:
- the output ceiling (`max_tokens`, thinking included) goes to Claude Code as CLAUDE_CODE_MAX_OUTPUT_TOKENS. On
  hitting it Claude Code would ask the model to carry on in further requests; instead the process is stopped
  there and the turn retried once at low effort (thinking off where the model allows), then the seat passes;
- a refusal is retried once, then the seat passes;
- any other failure (the process fails, an error result, no structured reply, Claude Code stepping in with a
  message of its own) is retried; four attempts without a usable reply raise SeatFailed;
- a probe (`commit=False`) runs on a fork of the session at the seat's last committed reply and is not saved
  (`--resume-session-at`, `--fork-session`, `--no-session-persistence`), so the seat's session is untouched;
- a retry after a failed attempt, and the first turn after a game resumes from its checkpoint, continue from
  the last committed reply on a fork too, so nothing from a failed attempt stays in the seat's history.

Usage is recorded from Claude Code's per-call report and priced at the API list price of the model
(llm.cost), so calls.jsonl, the ledger and the result totals read as for an API game. On a subscription that is an
API-equivalent figure, not money spent; on API billing it is roughly the bill.

Tools (the logic tool, cli --good-solver/--evil-solver formula). Such a seat's calls also get `mcp_flags` (a probe:
`probe_mcp_flags`, the read-only server), which attach the seat's tool server (solver/tool_server.py) as the MCP server
`tracker`. A turn may then hold rounds of tool calls before the reply: the model's calls of that server's tools and
Claude Code's results for them are a normal part of the turn, while a result for any other tool, or any other message
from Claude Code, is still Claude Code stepping in. A turn with k rounds is k + 1 API requests; Claude Code's report
adds them all up, and the call record lists the tool calls (`tool_calls`) and each request's tools and input tokens
(`requests`). The output ceiling stays per request, as Claude Code applies it. Such a call also gets
CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH, because by default the CLI cuts a long tool description before the model sees
it, and a process group of its own, so that stopping it stops its tool server too. Claims the model entered during a
committed attempt that is not used are set aside (`solver_dir`; seat_files.drop_claims_since), because the retried
turn does not remember them. Seats without these arguments run exactly as before.

What the game folder gets: the same files as an API game. Claude Code's own transcripts stay in Claude Code's
folder (~/.claude/projects/<working directory as a slug>/) and are not copied, because they hold the account's
email address; a stopped game resumes from them while Claude Code keeps them, on the same machine and account,
with the same working directory. Text that comes from Claude Code itself (its errors and messages, which end up
in calls.jsonl and result.json) is logged without an email address or the home directory (`private`).

Environment: CLOCKTOWER_CLAUDE_BIN (the CLI to run, default `claude`), CLOCKTOWER_CLAUDE_CWD (the working
directory; default an empty folder in the system temp directory; keep it the same for a game to resume, as
Claude Code tells the model when it changes), CLAUDE_CONFIG_DIR (read by Claude Code itself).
"""
from __future__ import annotations
import asyncio
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from .llm import NO_LIMIT, PRICES, Reply, SeatFailed, _Base, base_model, cost, spec

CALL_TIMEOUT = 900          # seconds for one CLI call, as the API client's timeout
RETRY_SECONDS = (5, 20, 60)  # pause before retrying a failed call (attempts 2, 3, 4)
LINE_LIMIT = 64 * 2 ** 20   # one stream-json line can hold a long reply
MAX_ARG = 100_000           # bytes; Linux refuses a single argument over 128 KiB
CEILING_NOTE = 'Output token limit hit'  # Claude Code's message asking the model to carry on past the ceiling
ENV_KEEP = ('CLAUDE_CODE_OAUTH_TOKEN',)  # a subscription login (`claude setup-token`) stays
AUTH_TIMEOUT = 20           # seconds for `claude auth status` (it takes about 0.1 s and calls no model)
SUBSCRIPTION_LOGINS = ('claude.ai', 'oauth_token')  # authMethod values that mean a Claude subscription
# The check reads no settings files, as the games' calls do not (--setting-sources ""): read, a key under "env" in
# settings.json shows as apiKeySource ANTHROPIC_API_KEY and an apiKeyHelper as authMethod api_key_helper (2.1.353),
# though the calls would run under another login. A second guard: API billing is taken only from these sources
API_KEY_SOURCES = ('ANTHROPIC_API_KEY', '/login managed key')
AUTH_STATUS = ['--setting-sources', '', 'auth', 'status']  # the flag before `auth` (seen to work in 2.1.353)
EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
USAGE_KEYS = ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens',
              'cache_creation', 'output_tokens_details', 'service_tier')
TRACKER_SERVER = 'tracker'  # the seat's tool server (solver.tool_server.SERVER_NAME; not imported: python-sat)
TRACKER_TOOL = f'mcp__{TRACKER_SERVER}__'  # Claude Code's prefix for that server's tools
# characters of one tool description the CLI passes on (CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH): by default it cuts an
# MCP tool's description (seen in 2.1.348: `ask`, 7,250 characters, reached the model as its first 4,109)
MAX_TOOL_DESCRIPTION = 20000


def default_workdir():
    return Path(tempfile.gettempdir()) / f'cc-empty-{os.getuid()}'


def child_env(max_tokens=None, api_billing=False):
    """The environment for the CLI: the user's, without API credentials (which would bill the API instead of
    the subscription; with api_billing ANTHROPIC_API_KEY stays) or the markers of a Claude Code session this process
    may itself run inside; plus the per-turn ceiling, and no context compaction or self-update during a game."""
    keep = ENV_KEEP + (('ANTHROPIC_API_KEY',) if api_billing else ())
    env = {k: v for k, v in os.environ.items()
           if k in keep or not (k.startswith(('ANTHROPIC_', 'CLAUDE_CODE_'))
                                or k in ('CLAUDECODE', 'CLAUDE_PID', 'CLAUDE_EFFORT', 'AI_AGENT'))}
    env.update({'DISABLE_AUTO_COMPACT': '1', 'DISABLE_COMPACT': '1', 'DISABLE_AUTOUPDATER': '1'})
    if max_tokens:
        env['CLAUDE_CODE_MAX_OUTPUT_TOKENS'] = str(max_tokens)
    return env


def claude_command(command=None):
    """The CLI to run, as a list: `command`, else $CLOCKTOWER_CLAUDE_BIN, else `claude`."""
    cmd = command or os.environ.get('CLOCKTOWER_CLAUDE_BIN') or 'claude'
    cmd = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
    if not shutil.which(cmd[0]):
        raise LoginError(f'Claude Code CLI not found: {cmd[0]} (install it, or set CLOCKTOWER_CLAUDE_BIN)')
    return cmd


class LoginError(RuntimeError):
    """Claude Code's login does not bill as asked, or cannot be read: no game starts."""


LOGINS = {}  # (command, api_billing) -> login(): checked once per process


def login(api_billing=False, command=None):
    """{'billing': 'subscription' or 'api', 'login': Claude Code's authMethod} of the login the players' processes
    will run under, from `claude --setting-sources "" auth status` with their environment and, like their calls, no
    settings files; LoginError unless it bills as asked (a subscription; with api_billing the API). The status
    output also holds the account's email address and organisation: only authMethod and apiKeySource are read, and
    nothing else of it is kept, printed or logged.
    The command does not validate the credential (a revoked key or a made-up token counts as logged in): such a
    game fails at its first call. An API-billing login has been tried only as a key in the environment and a
    simulated saved key, not with a real Console account."""
    cmd = claude_command(command)
    key = (tuple(cmd), bool(api_billing))
    if key in LOGINS:
        return LOGINS[key]
    retry = ('start the game again with --claude-code-api-billing to pay through the API' if not api_billing else
             'leave out --claude-code-api-billing to play on the subscription')
    unknown = 'so Claude Code\'s login is unknown; no game started'
    try:
        done = subprocess.run([*cmd, *AUTH_STATUS], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              env=child_env(api_billing=api_billing), timeout=AUTH_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise LoginError(f'`{cmd[0]} auth status` could not be run ({type(e).__name__}), {unknown}.') from None
    try:
        status = json.loads(done.stdout)
    except ValueError:
        status = None
    if not isinstance(status, dict):
        raise LoginError(f'`{cmd[0]} auth status` did not report a login (exit code {done.returncode}, output not '
                         f'JSON), {unknown}. Claude Code may be too old for this check: update it (claude update) and '
                         'try again.')
    method, source = status.get('authMethod'), status.get('apiKeySource')
    found = f'authMethod {private(str(method))[:40]}' + (f', apiKeySource {private(str(source))[:40]}'
                                                          if source else '')
    if not isinstance(method, str):
        raise LoginError(f'`{cmd[0]} auth status` gave no authMethod, {unknown}. Update Claude Code (claude update) '
                         'and try again.')
    if method == 'none':
        unused = (' ANTHROPIC_API_KEY is set, but it is passed on only with --claude-code-api-billing.'
                  if os.environ.get('ANTHROPIC_API_KEY') and not api_billing else '')
        raise LoginError(f'Claude Code is not logged in ({found}); no game started. Run `claude` and log in with '
                         f'/login, then start the game again.{unused}')
    if method in SUBSCRIPTION_LOGINS and not api_billing:
        billing = 'subscription'
    elif method == 'api_key' and api_billing and source in API_KEY_SOURCES:
        billing = 'api'
    elif method == 'api_key' and not api_billing:
        raise LoginError(f'Claude Code would bill the API ({found}), and cc: models play on a Claude subscription '
                         'unless asked otherwise; no game started. Log in with the subscription (`claude`, then '
                         f'/login), or {retry}.')
    elif method in SUBSCRIPTION_LOGINS:
        raise LoginError(f'Claude Code is logged in with a Claude subscription ({found}), but '
                         '--claude-code-api-billing asks for API billing; no game started. Set ANTHROPIC_API_KEY or '
                         f'log in with a Console account (`claude`, then /login), or {retry}.')
    elif method == 'api_key':
        raise LoginError(f'Claude Code reports API billing from a source this route does not take it from ({found}); '
                         'no game started. Set ANTHROPIC_API_KEY or log in with a Console account (`claude`, then '
                         '/login).')
    else:
        raise LoginError(f'Claude Code reports a login this route does not know ({found}); no game started. Log in '
                         'again (`claude`, then /login) with a Claude subscription, or with a Console account and '
                         '--claude-code-api-billing.')
    LOGINS[key] = {'billing': billing, 'login': method}
    return LOGINS[key]


def private(text):
    """Text from Claude Code as the logs keep it: without an email address (Claude Code knows the account's) or the
    home directory, since calls.jsonl and result.json are the files a game's logs are published with."""
    home = str(Path.home())
    if len(home) > 1:
        text = text.replace(home, '~')
    return EMAIL.sub('<email>', text)


def _result_text(content):
    """The text of a tool result's content (a string, or a list of content blocks)."""
    if isinstance(content, list):
        return ''.join(b.get('text') or '' for b in content if isinstance(b, dict))
    return content if isinstance(content, str) else ''


class Run:
    """What one CLI call streamed (`--output-format stream-json --verbose`). `tracker`: the seat's tool server is
    attached, so rounds of its tool calls are part of the turn."""

    def __init__(self, tracker=False):
        self.version = self.session = self.anchor = self.result = None
        self.blocks = []        # the model's content blocks, in order
        self.tool_ids = set()   # ids of its StructuredOutput calls
        self.first_usage = None
        self.refused = False
        self.stop = None        # why the call was cut short: 'max_tokens' or 'intervened'
        self.note = ''          # Claude Code's own message, when it stepped in
        self.noise = []         # lines that were not JSON
        self.error = None
        self.returncode = None
        self.stderr = ''
        self.tracker = tracker
        self.tracker_ids = set()  # ids of its tool server calls
        self.tool_calls = {}      # tool call id -> name, input, request number, result size, error
        self.requests = {}        # API message id -> the request's input usage and tool calls, in order

    def feed(self, raw) -> bool:
        """Take one line; True when the call should be stopped (Claude Code went past one request and reply, not
        counting rounds of the tool server's calls)."""
        line = raw.decode(errors='replace').strip()
        if not line:
            return False
        try:
            e = json.loads(line)
        except ValueError:
            self.noise.append(line[:500])
            return False
        if not isinstance(e, dict):
            return False
        kind = e.get('type')
        if kind == 'system' and e.get('subtype') == 'init':
            self.version, self.session = e.get('claude_code_version'), e.get('session_id')
            if self.tracker:  # never play a tool seat's turn silently without its tool
                status = next((s.get('status') for s in e.get('mcp_servers') or []
                               if isinstance(s, dict) and s.get('name') == TRACKER_SERVER), None)
                if status != 'connected':
                    self.error = f'the tool server is not connected (status: {status or "not listed"})'
                    return True
        elif kind == 'assistant':
            m = e.get('message') or {}
            if self.anchor:  # the turn had closed: Claude Code carried on
                self.stop, self.note = 'intervened', 'a further model message after the reply'
                return True
            self.first_usage = self.first_usage or m.get('usage')
            # one event per content block; the blocks of one request share its message id and its usage at the
            # start of the request (input and cache tokens final, output not yet counted)
            request = self.requests.setdefault(m.get('id'), {'usage': m.get('usage'), 'tools': []})
            self.refused |= m.get('stop_reason') == 'refusal'
            for b in m.get('content') or []:
                if isinstance(b, dict):
                    self.blocks.append(b)
                    if b.get('type') == 'tool_use' and b.get('name') == 'StructuredOutput':
                        self.tool_ids.add(b.get('id'))
                        request['tools'].append('StructuredOutput')
                    elif b.get('type') == 'tool_use' and self.tracker and str(b.get('name')).startswith(TRACKER_TOOL):
                        name = b['name'][len(TRACKER_TOOL):]
                        self.tracker_ids.add(b.get('id'))
                        self.tool_calls[b.get('id')] = {'name': name, 'input': b.get('input'),
                                                        'request': len(self.requests) - 1}
                        request['tools'].append(name)
        elif kind == 'user':
            content = (e.get('message') or {}).get('content')
            items = content if isinstance(content, list) else [{'type': 'text', 'text': str(content)}]
            if (self.tracker_ids and not self.anchor and items
                    and all(isinstance(i, dict) and i.get('type') == 'tool_result'
                            and i.get('tool_use_id') in self.tracker_ids for i in items)):
                # the answers to the tool server's calls (errors included): the turn goes on with a further request
                for i in items:
                    self.tool_calls[i['tool_use_id']].update(result_chars=len(_result_text(i.get('content'))),
                                                             error=bool(i.get('is_error')))
                return False
            closes = bool(items) and all(isinstance(i, dict) and i.get('type') == 'tool_result'
                                         and not i.get('is_error') and i.get('tool_use_id') in self.tool_ids
                                         for i in items)
            if closes and not self.anchor:
                self.anchor = e.get('uuid')  # the turn's last transcript entry: where a fork continues from
                return False
            text = json.dumps(content)
            self.stop = 'max_tokens' if CEILING_NOTE in text else 'intervened'
            self.note = text[:500]
            return True
        elif kind == 'result':
            self.result = e
            self.session = self.session or e.get('session_id')
        return False

    def action(self):
        out = (self.result or {}).get('structured_output')
        return out if isinstance(out, dict) else None

    def thinking(self):
        return '\n'.join(b['thinking'] for b in self.blocks if b.get('type') == 'thinking' and b.get('thinking'))

    def text(self):
        """Text the model wrote outside its reply (seen by no player)."""
        return '\n'.join(b.get('text') or '' for b in self.blocks if b.get('type') == 'text' and b.get('text'))

    def message(self):
        """What went wrong, from everything the call left behind."""
        r = self.result or {}
        missing = None
        if self.result and not r.get('is_error'):
            missing = ('no structured reply' if self.action() is None else
                       'no tool result closing the reply' if not self.anchor else None)
        return private(' | '.join(str(x) for x in (self.error, r.get('result') if r.get('is_error') else None, missing,
                                                   r.get('errors'), self.note, self.stderr[-500:],
                                                   ' '.join(self.noise)[-500:]) if x))

    def outcome(self):
        """'end_turn' (a usable reply), 'max_tokens', 'refusal' or 'error'."""
        r = self.result or {}
        said = self.message()
        if self.stop == 'max_tokens' or 'output token maximum' in said:
            return 'max_tokens'
        if self.refused or r.get('stop_reason') == 'refusal' or r.get('safety_stops') or 'reasoning_extraction' in said:
            return 'refusal'
        if (self.result and not r.get('is_error') and r.get('subtype') == 'success' and self.action() is not None
                and self.anchor and self.session and not self.stop and not self.error):
            return 'end_turn'
        return 'error'

    def usage(self, ceiling):
        """Claude Code's report for the whole call (every request of it), or, for a call stopped early, the input
        of the requests streamed so far (one, unless the turn had rounds of tool calls; a reply cut inside its
        tool call streams none) with the ceiling as the output when that is what stopped it (the output of
        earlier requests of such a call is not in the stream). Returns (usage, estimated)."""
        u = (self.result or {}).get('usage')
        if isinstance(u, dict):
            return {k: u[k] for k in USAGE_KEYS if k in u}, False
        if isinstance(self.first_usage, dict) or self.stop == 'max_tokens':
            starts = [r['usage'] for r in self.requests.values() if isinstance(r['usage'], dict)]
            u = {}
            for start in starts or [self.first_usage or {}]:
                for k, v in start.items():
                    if k not in USAGE_KEYS or k == 'output_tokens_details':
                        continue
                    if isinstance(v, dict):
                        u[k] = {**u.get(k, {}), **{kk: u.get(k, {}).get(kk, 0) + vv for kk, vv in v.items()
                                                   if isinstance(vv, (int, float))}}
                    elif isinstance(v, (int, float)) and not isinstance(v, bool):
                        u[k] = u.get(k, 0) + v
                    else:
                        u.setdefault(k, v)
            u['output_tokens'] = ceiling if self.stop == 'max_tokens' else 0
            return u, True
        return {}, False

    def calls(self):
        """The tool server's calls, in order: tool name, input, which request made it (0 = the first), the size of
        the answer in characters and whether it was an error (None for a call left without an answer)."""
        return [{'name': c['name'], 'input': c['input'], 'request': c['request'],
                 'result_chars': c.get('result_chars'), 'error': c.get('error')} for c in self.tool_calls.values()]

    def request_log(self):
        """Each API request of the call (a turn with k rounds of tool calls makes k + 1), in order: its input, cache
        read and cache write tokens, which the stream carries at the start of each request, and the tools it called.
        Its output tokens are in the call's total only: the stream does not carry each request's final count."""
        out = []
        for request in self.requests.values():
            u = request['usage'] if isinstance(request['usage'], dict) else {}
            out.append({**{k: u.get(k) for k in ('input_tokens', 'cache_creation_input_tokens',
                                                  'cache_read_input_tokens')}, 'tools': request['tools']})
        return out


class ClaudeCodeConversation(_Base):
    """A seat played through the Claude Code CLI (see the module docstring). Same `send` as the API classes.
    `messages` keeps each turn's text and reply for the logs; a reply also carries the session and transcript
    entry it ended on, so a game restored from its checkpoint continues each seat from the right point."""

    def __init__(self, system, schema, *, command=None, workdir=None, api_billing=False, mcp_flags=None,
                 probe_mcp_flags=None, solver_dir=None, **kw):
        """`mcp_flags`, `probe_mcp_flags`, `solver_dir`: the logic tool (see the module docstring). mcp_flags are added
        to the seat's own turns; probe_mcp_flags (the read-only server) to its probes, either a list or a function of
        the probe's `solver_cut` (meta), which bounds what the probe's tool reads to what the seat knew when the probe
        was asked; solver_dir is the seat's tool directory, whose claims from an attempt that is not used are set
        aside."""
        super().__init__(system, schema, **kw)
        self.mcp_flags, self.probe_mcp_flags = list(mcp_flags or []), probe_mcp_flags
        self.solver_dir = Path(solver_dir) if solver_dir else None
        self.cli_model = base_model(self.model)
        if self.cli_model not in PRICES:
            raise ValueError(f'{self.model}: no API price for {self.cli_model} (llm.PRICES), so its cost cannot be '
                             'logged')
        if len(system.encode()) > MAX_ARG:
            raise ValueError(f'system prompt of {len(system.encode())} bytes is too long for a command-line argument')
        self.command = claude_command(command)
        self.api_billing = bool(api_billing)
        self.billing = login(self.api_billing, self.command)['billing']  # checked once per process (cli: before
        # the game starts); 'subscription' or 'api', recorded with every call
        self.workdir = Path(workdir or os.environ.get('CLOCKTOWER_CLAUDE_CWD') or default_workdir())
        self.at_tip = False  # True while the session's newest entry is this seat's last committed reply

    def point(self):
        """(session, entry) of the last committed reply, or None before the first."""
        for m in reversed(self.messages):
            if m.get('role') == 'assistant':
                return m['session'], m['anchor']
        return None

    def pending(self):
        """The turn texts since the last committed reply (more than one after a turn the seat passed: the API
        classes keep such a turn's text in the conversation, so it is sent again with the next one)."""
        out = []
        for m in reversed(self.messages):
            if m.get('role') == 'assistant':
                break
            out.append(m['content'])
        return out[::-1]

    def _thinking(self, low=False):
        """Effort and thinking flags, as ClaudeConversation._thinking sets them for the API."""
        sp = spec(self.model)
        flags = ['--effort', self.turn_effort(low)] if sp['effort'] else []
        if sp['thinking'] == 'budget':
            flags += ['--max-thinking-tokens', str(1024 if low else self.max_tokens * 3 // 4)]
        elif low and sp['can_disable_thinking']:
            flags += ['--thinking', 'disabled']
        return flags

    def probe_flags(self, meta):
        """The read-only tool flags for a probe (none for a seat without the tool)."""
        flags = self.probe_mcp_flags
        if callable(flags):
            return list(flags((meta or {}).get('solver_cut')))
        return list(flags or [])

    def args(self, commit, low, point, mcp=None):
        # mcp: the tool server's flags (logic tool). --mcp-config and --allowedTools take several values, so a further
        # flag must follow them: the session flags always do (the prompt goes on stdin)
        args = ['-p', '--system-prompt', self.system, '--tools', '', '--strict-mcp-config', '--disable-slash-commands',
                '--setting-sources', '', '--output-format', 'stream-json', '--verbose',
                '--json-schema', json.dumps(self.schema), '--model', self.cli_model,
                '--thinking-display', 'summarized', *self._thinking(low), *(mcp or [])]
        if point is None:
            args += ['--session-id', str(uuid.uuid4())] if commit else ['--no-session-persistence']
        elif commit and self.at_tip:
            # the same session, resumed at the last reply's entry: without --resume-session-at, Claude Code takes a
            # session whose last entry is a tool result (the StructuredOutput call's) as cut off mid-turn and puts
            # a synthetic assistant message "No response requested." before the new turn (seen in 2.1.346 from a
            # seat's third turn on; its second turn followed an unsent prompt_snapshot entry). New entries are
            # appended to the same transcript, so the session id and the cache prefix stay as they were
            args += ['--resume', point[0], '--resume-session-at', point[1]]
        else:
            args += ['--resume', point[0], '--resume-session-at', point[1], '--fork-session']
            if not commit:
                args.append('--no-session-persistence')
        return args

    async def call(self, args, prompt) -> Run:
        """One CLI call: the prompt on stdin, replies read as they stream, the process stopped early when
        Claude Code goes past one request and reply."""
        run = Run(tracker='--mcp-config' in args)
        self.workdir.mkdir(parents=True, exist_ok=True)
        env = child_env(self.max_tokens, self.api_billing)
        # with the tool, the CLI gets a process group of its own, so that stopping it also stops its tool server at
        # once: otherwise a server in the middle of a call could still enter a claim after the attempt's claims were
        # set aside; and the tool descriptions reach the model whole
        group = {'start_new_session': True} if run.tracker else {}
        if run.tracker:
            env['CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH'] = str(MAX_TOOL_DESCRIPTION)
        try:
            proc = await asyncio.create_subprocess_exec(
                *self.command, *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, cwd=self.workdir, env=env, limit=LINE_LIMIT, **group)
        except OSError as e:
            run.error = f'could not start {self.command[0]}: {e}'
            return run
        errors = asyncio.ensure_future(proc.stderr.read())

        def stop():
            if run.tracker:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)  # the CLI and its tool server
                except (ProcessLookupError, PermissionError):
                    pass
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass

        try:
            try:
                proc.stdin.write(prompt.encode())
                await proc.stdin.drain()
                proc.stdin.close()
            except (BrokenPipeError, ConnectionResetError):
                pass  # it exited first; its output says why
            try:
                async with asyncio.timeout(CALL_TIMEOUT):
                    while line := await proc.stdout.readline():
                        if run.feed(line):
                            break
            except TimeoutError:
                run.error = f'no result within {CALL_TIMEOUT} s'
            except ValueError as e:  # a line longer than LINE_LIMIT
                run.error = f'unreadable output: {e}'
        except BaseException:  # cancelled (the game stopped): leave no process behind
            stop()
            await proc.wait()  # killed: returns at once, and closes the pipes
            raise
        if run.stop or run.error:
            stop()
        run.returncode = await proc.wait()
        run.stderr = (await errors).decode(errors='replace').strip()
        if run.result is None and not (run.stop or run.error):
            run.error = f'exit {run.returncode} without a result'
        return run

    async def send(self, text, meta=None, commit=True) -> Reply:
        """One turn. With commit=False (a probe) the turn runs on an unsaved fork of the seat's session."""
        low = False  # True for the one retry of a turn that hit the ceiling (local: probes run alongside)
        if commit:
            self.messages.append({'role': 'user', 'content': text})
            prompt = '\n\n'.join(self.pending())
        else:
            prompt = '\n\n'.join([*self.pending(), text])
        refusals = truncations = 0
        mcp = self.mcp_flags if commit else self.probe_flags(meta)  # the logic tool, if any
        for attempt in range(4):
            self.ledger.check()
            argv = self.args(commit, low, self.point(), mcp)
            start = time.monotonic()
            wall = time.time()  # claims the tool server records from here on belong to this attempt
            async with (self.semaphore if commit else NO_LIMIT):
                run = await self.call(argv, prompt)
            usage, estimated = run.usage(self.max_tokens)
            spent = cost(self.cli_model, usage)
            # on a subscription an API-equivalent figure, not money spent; on API billing roughly the bill
            self.ledger.add(spent, label=self.label, route='claude-code', billing=self.billing)
            stop, action, r = run.outcome(), run.action(), run.result or {}
            extra = {'route': 'claude-code', 'billing': self.billing, 'claude_code': run.version,
                     'session': run.session, 'forked': '--fork-session' in argv, 'text': run.text(),
                     'usage_estimated': estimated, 'error': run.message() if stop != 'end_turn' else ''}
            if run.tracker:  # the logic tool: what the turn asked it, and what each API request of it used
                extra.update(tool_calls=run.calls(), requests=run.request_log())
                if commit and stop != 'end_turn' and self.solver_dir:
                    from .solver.seat_files import drop_claims_since  # the solver needs python-sat: imported here
                    extra['claims_dropped'] = drop_claims_since(self.solver_dir, wall,
                                                                f'attempt {attempt + 1} not used ({stop})')
            self.record(meta, attempt, stop, start, spent, usage, run.thinking(),
                        json.dumps(action) if action is not None else private(r.get('result') or ''),
                        {k: v for k, v in extra.items() if v not in (None, '', False)}, low)
            # the audit log gets the thinking and any text the model wrote beside its reply
            thinking = '\n\n'.join(filter(None, (run.thinking(), run.text())))
            if stop != 'end_turn':
                if commit:
                    self.at_tip = False  # the session may hold part of this attempt: continue on a fork
                if stop == 'refusal':
                    refusals += 1
                    if refusals >= 2:
                        return Reply({}, thinking)
                elif stop == 'max_tokens':
                    truncations += 1
                    low = True  # retry once at low effort, then the seat passes
                    if truncations >= 2:
                        return Reply({}, thinking)
                elif attempt < 3:
                    await asyncio.sleep(RETRY_SECONDS[min(attempt, len(RETRY_SECONDS) - 1)])
                continue
            if commit:
                blocks = [{k: v for k, v in b.items() if k != 'signature'} for b in run.blocks]
                self.messages.append({'role': 'assistant', 'content': blocks, 'session': run.session,
                                      'anchor': run.anchor})
                self.at_tip = True
            return Reply(action, thinking)
        raise SeatFailed(f'{self.label} ({self.model}): no usable reply in 4 attempts; last: {run.message()[:300]}')
