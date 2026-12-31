"""What a table offers and may cost: models, sizes, timers, a hosted server's limits, and API keys."""
from __future__ import annotations
import math
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from ..llm import OPENAI_PREFIXES, TLS

HOME = 'https://clocktowerbench.com'

# What the lobby offers, strongest first: the 2026 rating (results/ratings.json) and the fitted
# cost of one AI seat for one game (v16-v17 results), so a host can see roughly what a game costs.
MODELS = [
    ('gpt-6.3-astra', 'GPT-6.3 Astra', 2021, 0.92),
    ('gpt-6.2-astra', 'GPT-6.2 Astra', 1977, 1.51),
    ('claude-opus-5-6', 'Claude Opus 5.6', 1946, 1.14),
    ('gpt-6-astra', 'GPT-6 Astra', 1896, 1.85),
    ('claude-fable-5-2', 'Claude Fable 5.2', 1786, 3.88),
    ('gpt-6.1-sol', 'GPT-6.1 Sol', 1759, 0.11),
    ('claude-fable-5-1', 'Claude Fable 5.1', 1572, 2.66),
    ('gpt-5.6-sol', 'GPT-5.6 Sol', 1570, 0.74),
    ('claude-fable-5', 'Claude Fable 5', 1542, 10.43),
    ('claude-opus-5-5', 'Claude Opus 5.5', 1533, 0.85),
    ('gpt-5.5', 'GPT-5.5', 1501, 1.91),
    ('claude-opus-4-6', 'Claude Opus 4.6', 1430, 3.30),
    ('gpt-5.4', 'GPT-5.4', 1269, 3.87),
    ('claude-opus-4-7', 'Claude Opus 4.7', 1232, 2.77),
    ('claude-opus-4-8', 'Claude Opus 4.8', 1196, 8.44),
    ('random', 'Practice bots (random moves, free)', None, 0.0),
]
TEAMS = ('good', 'evil', 'any')
SIZES = (10, 11, 12)          # the eval's table sizes (two Minions)
MAX_PEOPLE = 12
TIMERS = (0, 60, 120, 300, 600)  # seconds per turn; 0 = wait as long as it takes
# How hard the AI seats think at a table (the labs' reasoning effort). The benchmark plays at 'high'; a table
# with people at it defaults to 'low' (Settings.effort), because a day is some 75 waits in a row (27 groups of
# turns, then nominations and one vote at a time), each as long as its slowest AI seat.
EFFORTS = ('low', 'medium', 'high')
# Turns whose progress (how many seats the table is waiting on) a seat may see: everything the town does in
# the open. Never the night: how many players are woken would tell which characters are in play.
OPEN_KINDS = ('beat', 'comment', 'nominate', 'defense', 'vote')
AWAY = 120  # a player whose page hasn't checked in for this long passes their turns
NAME_LEN, TEXT_LEN, KEY_LEN, BODY_LEN = 24, 2000, 300, 32_000


def provider(model):
    if model == 'random':
        return None
    if model.startswith('openrouter:'):
        return 'openrouter'
    return 'openai' if model.startswith(OPENAI_PREFIXES) else 'anthropic'


def server_key(prov):
    """Whether this server holds an API key for the provider (the house's free models need one)."""
    return bool({'anthropic': os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('MY_ANTHROPIC_API_KEY'),
                 'openai': os.environ.get('OPENAI_API_KEY'),
                 'openrouter': os.environ.get('OPENROUTER_API_KEY')}.get(prov))


def available(model):
    """Whether this server could play the model on its own keys."""
    return model == 'random' or server_key(provider(model))


def env_num(env, name, default, cast=float):
    try:
        return cast(env.get(name, default))
    except (TypeError, ValueError):
        return default


@dataclass
class Settings:
    """Limits for a hosted server, from PLAY_* environment variables (docs/hosting.md)."""
    data_dir: Path | None = None              # SQLite file and game logs; None = memory only (tests)
    daily_cap: float = 30.0                   # USD per UTC day the house pays for free games
    budget_timezone: str = 'UTC'              # midnight in this timezone resets the daily cap
    budget_period: str = 'day'                # 'day' or 'month': how often daily_cap resets (the 1st, for a month)
    game_cap: float = 5.0                     # USD one free game may spend
    byo_game_cap: float = 50.0                # USD one game on a player's own key may spend
    free_models: tuple = ('gpt-6.1-sol',)     # models the house pays for; ('all',) = every model with a key
    max_games: int = 20                       # games running at once
    tables_per_hour: int = 6                  # new tables per IP per hour
    idle_minutes: float = 30.0                # a lobby or game nobody has looked at for this long closes
    keep_days: float = 14.0                   # finished tables (and their logs) are kept this long; 0 = forever
    proxy_hops: int = 0                       # trusted proxies in front (Render: 1) for client IPs
    ip_header: str | None = None              # header the proxy sets to the client IP (Fly: Fly-Client-IP); wins over hops
    public_url: str | None = None             # e.g. https://play.clocktowerbench.com (links, allowed origin)
    allowed_origins: tuple = ()               # extra origins allowed to POST
    probes: bool = False                      # ask AI seats the eval's belief survey (shown at the reveal): extra calls
    effort: str = 'low'                       # AI seats' reasoning effort unless the host picks another (EFFORTS)

    def __post_init__(self):
        ZoneInfo(self.budget_timezone)
        if self.budget_period not in ('day', 'month'):
            raise ValueError("budget_period must be 'day' or 'month'")
        for name in ('daily_cap', 'game_cap', 'byo_game_cap'):
            if not math.isfinite(getattr(self, name)) or getattr(self, name) < 0:
                raise ValueError(f'{name} must be a finite nonnegative amount')

    @classmethod
    def from_env(cls, env=None, data_dir=None):
        env = os.environ if env is None else env
        d = env.get('PLAY_DATA_DIR') or data_dir
        url = (env.get('PLAY_PUBLIC_URL') or '').rstrip('/') or None
        return cls(data_dir=Path(d) if d else None,
                   daily_cap=env_num(env, 'PLAY_DAILY_BUDGET', 30.0), game_cap=env_num(env, 'PLAY_GAME_BUDGET', 5.0),
                   budget_timezone=env.get('PLAY_BUDGET_TIMEZONE', 'UTC'),
                   budget_period=env.get('PLAY_BUDGET_PERIOD', 'day').strip().lower(),
                   byo_game_cap=env_num(env, 'PLAY_BYO_GAME_BUDGET', 50.0),
                   free_models=tuple(m.strip() for m in env.get('PLAY_FREE_MODELS', 'gpt-6.1-sol').split(',') if m.strip()),
                   max_games=env_num(env, 'PLAY_MAX_GAMES', 20, int),
                   tables_per_hour=env_num(env, 'PLAY_TABLES_PER_HOUR', 6, int),
                   idle_minutes=env_num(env, 'PLAY_IDLE_MINUTES', 30.0), keep_days=env_num(env, 'PLAY_KEEP_DAYS', 14.0),
                   proxy_hops=env_num(env, 'PLAY_PROXY_HOPS', 0, int), public_url=url,
                   ip_header=(env.get('PLAY_IP_HEADER') or '').strip() or None,
                   allowed_origins=tuple(o.strip().rstrip('/') for o in env.get('PLAY_ALLOWED_ORIGINS', '').split(',') if o.strip()),
                   probes=env.get('PLAY_PROBES', '0').strip().lower() in ('1', 'true', 'yes'),
                   effort=e if (e := (env.get('PLAY_EFFORT') or '').strip().lower()) in (*EFFORTS, 'max') else 'low')

    def free(self, model):
        """Whether the house pays for this model (it must also hold the key)."""
        return model == 'gpt-6.1-sol' and ('all' in self.free_models or model in self.free_models) and available(model)


# ---- keys --------------------------------------------------------------------------------------------
KEY_SHAPE = re.compile(r'^[A-Za-z0-9_\-]{20,%d}$' % KEY_LEN)
SECRET = re.compile(r'(sk-[A-Za-z0-9_\-*.]{6,}|sk_[A-Za-z0-9_\-*.]{6,})')


def redact(text, keys=()):
    """Text with API keys (whole or in the masked form providers echo in errors) taken out."""
    text = str(text or '')
    for k in keys:
        if k:
            text = text.replace(k, '[key]')
    return SECRET.sub('[key]', text)


def check_key(prov, key):
    """Ask the provider whether a key works (listing models is free). Raises ValueError if it is refused;
    a network problem lets the key through (the game will fail clearly if it really is bad)."""
    url, headers = ({'anthropic': ('https://api.anthropic.com/v1/models', {'x-api-key': key, 'anthropic-version': '2023-06-01'}),
                     'openai': ('https://api.openai.com/v1/models', {'Authorization': f'Bearer {key}'})}[prov])
    try:
        urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10, context=TLS).close()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ValueError(f'{"Anthropic" if prov == "anthropic" else "OpenAI"} refused that key.') from None
    except (urllib.error.URLError, OSError):
        pass
