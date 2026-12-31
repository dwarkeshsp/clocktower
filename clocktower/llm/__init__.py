"""Model conversations for players and the Storyteller (Claude, OpenAI, Gemini, OpenRouter).

Each seat is one append-only conversation: a frozen system prompt (shared by all
seats, so it caches across them), then alternating user turns (what happened since
the seat last acted, plus the current prompt) and the model's full replies,
including its reasoning. Nothing earlier is ever edited or re-sent in a different
form, so the model keeps its own reasoning across the whole game and every request
reads everything before the new turn from cache.

Every model gets the same per-turn output ceiling (`max_tokens`, thinking included).
A turn that hits the ceiling is retried once with the least thinking the model allows (none for adaptive
Claude models that allow it, else low effort; a 1K budget for older ones; low effort for OpenAI). A turn with no
usable reply after four attempts stops the game (SeatFailed), which then resumes from its last checkpoint.

models.py has every model and its price, base.py the turn all providers share, and one module each the providers.
"""
from __future__ import annotations
import asyncio  # reached as llm.asyncio by tests and experiments

from .base import (CREDIT_WAIT, HTTP_POOL, NO_LIMIT, TLS, BudgetExceeded, Conversation, Ledger, LoginError, NoLimit,
                   Reply, SeatFailed, limiter)
from .claude import ClaudeConversation, make_client
from .gemini import GeminiConversation, list_gemini_models
from .models import (CLAUDE_CODE_PREFIX, CLI_PREFIXES, CODEX_PREFIX, GEMINI_PREFIXES, MODEL, MODELS, OPENAI_PREFIXES,
                     PRICES, _price, base_model, cost, spec)
from .openai import OpenAIConversation
from .openrouter import OpenRouterConversation

__all__ = ['CLAUDE_CODE_PREFIX', 'CLI_PREFIXES', 'CODEX_PREFIX', 'CREDIT_WAIT', 'GEMINI_PREFIXES', 'HTTP_POOL',
           'MODEL', 'MODELS', 'NO_LIMIT', 'OPENAI_PREFIXES', 'PRICES', 'TLS', 'BudgetExceeded', 'ClaudeConversation',
           'Conversation', 'GeminiConversation', 'Ledger', 'LoginError', 'NoLimit', 'OpenAIConversation',
           'OpenRouterConversation', 'Reply', 'SeatFailed', '_price', 'asyncio', 'base_model', 'conversation', 'cost',
           'limiter', 'list_gemini_models', 'make_client', 'spec']


def conversation(client, system, schema, *, model, **kw):
    """The conversation for a model name. 'cc:MODEL' plays a Claude model through the Claude Code CLI, on a Claude
    subscription by default (claude_code.py), and 'codex:MODEL' an OpenAI model through the Codex CLI, on a ChatGPT
    subscription (codex.py)."""
    ttl, flex = kw.pop('ttl', None), kw.pop('flex', None)  # Claude's cache lifetime; OpenAI's half-price tier
    if model.startswith(CLAUDE_CODE_PREFIX):
        from .claude_code import ClaudeCodeConversation
        return ClaudeCodeConversation(system, schema, model=model, **kw)
    if model.startswith(CODEX_PREFIX):
        from .codex import CodexConversation
        return CodexConversation(system, schema, model=model, **kw)
    if model.startswith(GEMINI_PREFIXES):
        return GeminiConversation(system, schema, model=model, **kw)
    if model.startswith('openrouter:'):
        return OpenRouterConversation(system, schema, model=model, **kw)
    if model.startswith(OPENAI_PREFIXES):  # a client may carry a player's own OpenAI key (the play table)
        return OpenAIConversation(system, schema, model=model, flex=bool(flex),
                                  api_key=getattr(client, 'openai_api_key', None), **kw)
    return ClaudeConversation(client, system, schema, model=model, ttl=ttl or '5m', **kw)
