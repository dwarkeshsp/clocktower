"""Every model the harness can call: its price, how it is driven, and which provider its name belongs to."""
from __future__ import annotations

MODEL = 'claude-opus-5-5'  # the default player


def _price(inp, out, read=None, write_5m=None, write_1h=None):
    """USD per million tokens. Claude cache writes are 1.25x (5 min) / 2x (1 hour) input, reads 0.1x."""
    return {'input': inp, 'read': read if read is not None else inp / 10, 'output': out,
            'write_5m': write_5m if write_5m is not None else inp * 1.25,
            'write_1h': write_1h if write_1h is not None else inp * 2}


def _openai(inp, out, explicit_cache=True):
    """OpenAI prices: cached input 10%; models with explicit cache breakpoints bill writes at 1.25x."""
    return _price(inp, out, read=inp / 10, write_5m=inp * 1.25 if explicit_cache else inp,
                  write_1h=inp * 1.25 if explicit_cache else inp)


PRICES = {  # USD per million tokens, list prices as of Sept 2026; Flex is half price
    'claude-opus-5-6': _price(4, 20, read=0.20),  # checked 2026-12-21
    'claude-opus-5-5': _price(4, 20, read=0.20),
    'claude-opus-5': _price(5, 25),
    'claude-fable-5-2': _price(8, 40, read=0.20),  # checked 2026-11-09
    'claude-fable-5-1': _price(10, 50, read=0.25),
    'claude-fable-5': _price(10, 50),
    'claude-opus-4-8': _price(5, 25),
    'claude-opus-4-7': _price(5, 25),
    'claude-opus-4-6': _price(5, 25),
    'claude-opus-4-5-20251101': _price(5, 25),
    'claude-sonnet-5-5': _price(2, 10),
    'claude-sonnet-5': _price(2, 10),
    'claude-sonnet-4-5-20250929': _price(3, 15),
    'claude-haiku-4-5': _price(1, 5),
    'gpt-6.3-astra': _price(8, 40, read=0.4, write_5m=10, write_1h=10),  # checked 2026-12-11 (OpenAI model page)
    'gpt-6.2-astra': _price(8, 40, read=0.4, write_5m=10, write_1h=10),  # checked 2026-11-17
    'gpt-6-astra': _price(10, 50, read=1, write_5m=12.5, write_1h=12.5),
    'gpt-6.1-sol': _price(2, 10, read=0.1, write_5m=2.5, write_1h=2.5),
    'gpt-6-sol': _price(2, 10, read=0.2, write_5m=2.5, write_1h=2.5),
    'gpt-5.6-sol': _price(4, 20, read=0.4, write_5m=5, write_1h=5),
    'gpt-5.5': _openai(5, 30, explicit_cache=False),
    'gpt-5.4': _openai(2.5, 15, explicit_cache=False),
    'gpt-5.2': _openai(1.75, 14, explicit_cache=False),
    'gpt-5.1': _openai(1.25, 10, explicit_cache=False),
    'gpt-5': _openai(1.25, 10, explicit_cache=False),
    'o1': _price(15, 60, read=7.5, write_5m=15, write_1h=15),
    'gpt-4o': _price(2.5, 10, read=1.25, write_5m=2.5, write_1h=2.5),
    # served only through OpenRouter (Amazon Bedrock); OpenRouter's reported cost is used when present
    'openrouter:anthropic/claude-opus-4.1': _price(15, 75),
    'openrouter:anthropic/claude-sonnet-4': _price(3, 15),
    'o3': _openai(2, 8, explicit_cache=False),
    # Gemini: implicit caching only (no write charge), thinking billed as output. Neon's $3/$15 is from Google's
    # Nov 18 2026 launch coverage; the cached rate there ($0.15) isn't on the pricing page yet, so 10% is used
    # here, which can only overstate spend. Check both against ai.google.dev/gemini-api/docs/pricing.
    'gemini-4-neon': _price(3, 15, read=0.30, write_5m=3, write_1h=3),
    'gemini-4-carbon': _price(4, 20, read=0.40, write_5m=4, write_1h=4),  # list price from Dec 1 ($2/$10 until Nov 30)
}

# How each model is driven, where it differs from the current default (adaptive thinking with an
# effort level for Claude; for OpenAI, reasoning carried across all turns, concise summaries and
# explicit cache breakpoints). `memory` is what the model sees of its own past turns: 'reasoning'
# (its earlier thinking too) or 'replies' (only what it said). Measured with a two-turn check
# (pick a secret in your thinking, reveal it next turn), Sept 28 2026; see docs/protocol-history.md.
# `can_disable_thinking`: False for models that reject `thinking: disabled` (a retry after the per-turn
# ceiling then runs at low effort instead; a model found to reject it at run time is marked here too).
MODELS = {
    'claude-opus-5-6': {'can_disable_thinking': False},
    'claude-opus-5-5': {'can_disable_thinking': False},
    'claude-fable-5-2': {'can_disable_thinking': False},
    'claude-fable-5-1': {'can_disable_thinking': False},
    'claude-fable-5': {'can_disable_thinking': False},
    'claude-sonnet-5-5': {'can_disable_thinking': False},
    'claude-sonnet-4-5-20250929': {'thinking': 'budget', 'effort': False, 'memory': 'replies', 'window': 200_000},
    'claude-opus-4-5-20251101': {'thinking': 'budget', 'window': 200_000},
    'gpt-5.5': {'explicit_cache': False},
    'gpt-5.4': {'context': False, 'explicit_cache': False, 'memory': 'replies', 'window': 400_000},
    'gpt-5.2': {'context': False, 'explicit_cache': False, 'memory': 'replies', 'window': 400_000},
    'gpt-5.1': {'context': False, 'explicit_cache': False, 'memory': 'replies', 'window': 400_000},
    'o3': {'context': False, 'explicit_cache': False, 'summary': 'auto', 'memory': 'replies', 'window': 200_000},
    'o1': {'context': False, 'explicit_cache': False, 'summary': 'auto', 'memory': 'replies', 'window': 200_000},
    'gpt-5': {'context': False, 'explicit_cache': False, 'memory': 'replies', 'window': 400_000},  # checked Oct 1: replies only
    'openrouter:anthropic/claude-opus-4.1': {'thinking': 'budget', 'memory': 'replies', 'window': 200_000},
    'openrouter:anthropic/claude-sonnet-4': {'thinking': 'budget', 'memory': 'replies', 'window': 200_000},
    'gemini-4-neon': {'memory': 'replies', 'window': 1_000_000},  # memory check Nov 28: NO ACCESS 3/3 even when carried
    'gemini-4-carbon': {'window': 1_000_000},
    'gpt-4o': {'reasoning': False, 'context': False, 'explicit_cache': False, 'memory': 'replies',
               'window': 128_000, 'max_output': 16_384},  # no reasoning; its output limit is 16K
}

# A model name with this prefix (e.g. 'cc:claude-haiku-4-5') is played by driving the Claude Code CLI, on a Claude
# subscription unless API billing is asked for (claude_code.py). It takes the settings and the API list price of
# the model it names, so its logs read as for an API game (on a subscription the cost is an API-equivalent figure).
CLAUDE_CODE_PREFIX = 'cc:'
CODEX_PREFIX = 'codex:'  # likewise an OpenAI model through the Codex CLI, on a ChatGPT subscription (codex.py)
CLI_PREFIXES = (CLAUDE_CODE_PREFIX, CODEX_PREFIX)
OPENAI_PREFIXES = ('gpt-', 'o1', 'o3', 'o4')
GEMINI_PREFIXES = ('gemini-',)


def base_model(model):
    """The model a name stands for: 'cc:claude-haiku-4-5' -> 'claude-haiku-4-5'; other names unchanged."""
    return model.partition(':')[2] if model.startswith(CLI_PREFIXES) else model


def spec(model):
    return {'thinking': 'adaptive', 'effort': True, 'context': True, 'explicit_cache': True, 'summary': 'concise',
            'memory': 'reasoning', 'reasoning': True, 'window': None, 'max_output': None, 'can_disable_thinking': True,
            **MODELS.get(base_model(model), {})}


def cost(model, usage, factor=1.0):
    """`usage` is the normalised dict every conversation records (Anthropic field names)."""
    p = PRICES[model]
    w1h = usage.get('cache_creation', {}).get('ephemeral_1h_input_tokens', 0)
    w5m = usage.get('cache_creation_input_tokens', 0) - w1h
    return factor * (p['input'] * usage.get('input_tokens', 0) + p['write_5m'] * w5m + p['write_1h'] * w1h
                     + p['read'] * usage.get('cache_read_input_tokens', 0)
                     + p['output'] * usage.get('output_tokens', 0)) / 1e6
