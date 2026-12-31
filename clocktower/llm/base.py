"""What every conversation shares: spend, limits, errors, and one turn from question to usable reply."""
from __future__ import annotations
import asyncio
import http.client
import json
import random
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .models import MODEL, spec


class NoLimit:
    """Stands in for a semaphore when requests are not limited (the default)."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


NO_LIMIT = NoLimit()
CREDIT_WAIT = 1800  # seconds a call waits for the account's credit to be topped up


def limiter(n):
    """A request limit: n in flight at once, or none for n <= 0."""
    return asyncio.Semaphore(n) if n and n > 0 else NoLimit()


# The HTTP calls are blocking urllib requests on threads. asyncio's default pool has only min(32, cpus + 4)
# threads (8 on a 4-CPU machine), which silently capped a whole batch at 8 requests in flight, so they get
# their own large pool.
HTTP_POOL = ThreadPoolExecutor(max_workers=1024, thread_name_prefix='llm-http')
TLS = ssl.create_default_context()  # one context for every request: loading the CA bundle per request was 60% of CPU


class BudgetExceeded(RuntimeError):
    pass


class LoginError(RuntimeError):
    """A command-line program's login does not bill as asked, or cannot be read: no game starts."""


class SeatFailed(RuntimeError):
    """A seat's API call failed after all retries (e.g. no credit, auth, a bad request): the game
    stops rather than letting the seat silently pass, which would corrupt the result."""


class Ledger:
    """Append-only record of API spend, shared by every game that points at it."""

    def __init__(self, path, cap=None):
        self.path, self.cap = Path(path), cap
        self.spent = 0.0
        if self.path.exists():
            self.spent = sum(json.loads(line)['cost'] for line in self.path.read_text().splitlines() if line.strip())

    def check(self):
        if self.cap is not None and self.spent >= self.cap:
            raise BudgetExceeded(f'spend ${self.spent:.2f} has reached the cap ${self.cap:.2f}')

    def add(self, amount, **meta):
        self.spent += amount
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('a') as f:
            f.write(json.dumps({'time': time.time(), 'cost': amount, **meta}) + '\n')


@dataclass
class Reply:
    action: dict
    thinking: str = ''


@dataclass
class Turn:
    """One attempt at a reply, as a provider's `read` reports it."""
    stop: str               # 'max_tokens', 'refusal', or the provider's own word for a normal end
    text: str               # what the model answered (JSON, if all went well)
    thinking: str
    usage: dict             # Anthropic's field names, whoever the provider is
    cost: float
    keep: list              # what joins the conversation if the reply is used
    usable: bool = True     # False: retry without looking at the text
    log: dict = field(default_factory=dict)     # extra fields for the call's record
    ledger: dict = field(default_factory=dict)  # extra fields for the ledger


class Conversation:
    """One seat's conversation. A provider says how a user turn looks (`user`), sends one request (`request`) and
    reads the answer (`read`); `send` does the rest, the same for every provider."""
    REFUSALS_PASS = True  # a turn refused twice passes (else refusals are retried like any unusable reply)

    def __init__(self, system, schema, *, label, ledger, semaphore, on_call=None, model=MODEL, effort='high',
                 max_tokens=8000):
        self.system, self.schema = system, schema
        self.label, self.ledger, self.semaphore, self.on_call = label, ledger, semaphore, on_call
        self.model, self.effort = model, effort
        if getattr(ledger, 'hard_budget', False) and model != 'gpt-6.1-sol':
            raise BudgetExceeded('House budget reservations currently support only GPT-6.1 Sol.')
        self.max_tokens = min(max_tokens, spec(model)['max_output'] or max_tokens)  # a model's own hard limit
        self.messages = []
        self.last_input = 0   # input tokens of the last call
        self.trimmed = 0      # turns dropped to fit the context window

    def turn_effort(self, low=False):
        """The effort for an attempt: the game's, or low when retrying a turn that hit the ceiling."""
        return 'low' if low else self.effort

    def fit(self, text):
        """When the game outgrows the model's context window, drop its oldest turns (never the first,
        which holds the seat's character and setup), so it sees as much of the recent game as fits."""
        window = spec(self.model)['window']
        if not window or not self.last_input:
            return
        over = self.last_input + len(text) // 3 + self.max_tokens - int(window * 0.95)
        while over > 0:
            users = [i for i, m in enumerate(self.messages) if isinstance(m, dict) and m.get('role') == 'user']
            if len(users) < 3:
                return
            dropped = self.messages[users[1]:users[2]]
            del self.messages[users[1]:users[2]]
            over -= len(json.dumps(dropped, default=str)) // 4
            self.trimmed += 1

    def record(self, meta, attempt, stop, start, spent, usage, thinking, out, extra=None, low=False):
        if self.on_call:
            self.on_call({'label': self.label, **(meta or {}), 'model': self.model, 'attempt': attempt, 'stop': stop,
                          'latency': round(time.monotonic() - start, 2), 'cost': spent, 'usage': usage,
                          'thinking': thinking, 'output': out, 'effort': self.turn_effort(low),
                          **({'trimmed': self.trimmed} if self.trimmed else {}),
                          **(extra or {})})
        total = sum(usage.get(k, 0) for k in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'))
        if total:
            self.last_input = total

    async def request(self, messages, low):
        """The provider's raw answer to these messages; `low` asks for the least thinking the model allows."""
        raise NotImplementedError

    def read(self, raw) -> Turn:
        raise NotImplementedError

    def user(self, text):
        return {'role': 'user', 'content': text}

    def parse(self, text):
        return json.loads(text)

    async def send(self, text, meta=None, commit=True) -> Reply:
        """One turn. With commit=False (a probe) the turn is a fork: neither the question nor the reply is added to
        the conversation, and it never waits behind game turns."""
        low = False  # True for the one retry of a turn that hit the ceiling (local: probes run alongside)
        user = self.user(text)
        if commit:
            self.fit(text)
            self.messages.append(user)
        messages = self.messages if commit else [*self.messages, user]
        refusals = truncations = 0
        for attempt in range(4):
            self.ledger.check()
            start = time.monotonic()
            async with (self.semaphore if commit else NO_LIMIT):
                turn = self.read(await self.request(messages, low))
            self.ledger.add(turn.cost, label=self.label, **turn.ledger)
            self.record(meta, attempt, turn.stop, start, turn.cost, turn.usage, turn.thinking, turn.text, turn.log, low)
            if turn.stop == 'max_tokens':
                truncations += 1
                low = True  # retry once with the least thinking, then the seat passes
                if truncations >= 2:
                    return Reply({}, turn.thinking)
                continue
            if turn.stop == 'refusal' and self.REFUSALS_PASS:
                refusals += 1
                if refusals >= 2:
                    return Reply({}, turn.thinking)
                continue
            if not turn.usable:
                continue
            try:
                action = self.parse(turn.text)
            except json.JSONDecodeError:
                continue
            if commit:
                self.messages.extend(turn.keep)
            return Reply(action, turn.thinking)
        raise SeatFailed(f'{self.label} ({self.model}): no usable reply in 4 attempts')


def bare_json(text):
    """The JSON object in a reply that was only asked for in words, so it may come with a code fence or a remark."""
    return json.loads(text[text.find('{'):text.rfind('}') + 1])


def in_words(schema):
    """The reply schema as an instruction, for models whose API takes none."""
    return ('\n\nReply with one JSON object and nothing else (no code fence), matching this JSON schema:\n'
            + json.dumps(schema))


class HttpConversation(Conversation):
    """A provider called over plain HTTP (the standard library), on threads, with retries."""
    NAME = ''
    WAITS_FOR_CREDIT = True

    def _post(self, body):
        """One blocking request with this JSON body: the provider's reply."""
        raise NotImplementedError

    def exchange(self, body):
        """One network attempt (a provider can check its cost first)."""
        return self._post(body)

    def adapt(self, code, detail, body):
        """Change `body` after an error this provider can work around. True to send it again at once."""
        return False

    def http(self, url, body, headers, timeout=900):
        """An open response. The timeout is per read: streams keep bytes flowing while a model thinks."""
        return urllib.request.urlopen(urllib.request.Request(
            url, data=json.dumps(body).encode(), method='POST',
            headers={**headers, 'Content-Type': 'application/json'}), timeout=timeout, context=TLS)

    @staticmethod
    def events(resp):
        """The JSON events of a stream of server-sent events."""
        for raw in resp:
            line = raw.decode(errors='replace').strip()
            if line.startswith('data: '):
                yield json.loads(line[6:])

    async def call(self, body):
        waited = attempt = 0  # `waited`: seconds spent waiting for credit (auto-reload catching up), as for Claude
        while attempt < 10:
            try:
                return await asyncio.get_running_loop().run_in_executor(HTTP_POOL, self.exchange, body)
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors='replace')[:2000]
                if self.adapt(e.code, detail, body):
                    continue
                credit = self.WAITS_FOR_CREDIT and (e.code == 402 or 'insufficient_quota' in detail or 'credit' in detail.lower())
                if credit and waited < CREDIT_WAIT:
                    await asyncio.sleep(30)
                    waited += 30
                    continue
                retryable = e.code in (408, 409, 429) or e.code >= 500  # incl. Cloudflare 52x
                if not retryable or attempt == 9 or credit or 'spend limit' in detail:
                    raise RuntimeError(f'{self.NAME} HTTP {e.code}: {detail}') from e
            except (TimeoutError, urllib.error.URLError, ConnectionError, http.client.HTTPException) as e:
                if attempt == 9:  # dropped connections (RemoteDisconnected) and timeouts are retried
                    raise RuntimeError(f'{self.NAME} transport error: {e}') from e
            await asyncio.sleep(min(2 ** attempt, 60) + random.random())
            attempt += 1
