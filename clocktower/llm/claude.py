"""Claude through Anthropic's API."""
from __future__ import annotations
import asyncio
import os

import anthropic

from .base import CREDIT_WAIT, Conversation, Turn
from .models import MODELS, cost, spec


def make_client():
    headers = {}
    workspace = os.environ.get('ANTHROPIC_WORKSPACE_ID')
    if workspace:
        headers['anthropic-workspace-id'] = workspace
    # Claude Code on the web keeps ANTHROPIC_API_KEY for itself, so the key can live under another name
    key = os.environ.get('ANTHROPIC_API_KEY') or os.environ.get('MY_ANTHROPIC_API_KEY')
    http = anthropic.DefaultAsyncHttpxClient(limits=anthropic.DEFAULT_CONNECTION_LIMITS.__class__(
        max_connections=4000, max_keepalive_connections=1000, keepalive_expiry=30))
    return anthropic.AsyncAnthropic(api_key=key, default_headers=headers, max_retries=8, timeout=900, http_client=http)


class ClaudeConversation(Conversation):
    def __init__(self, client, system, schema, *, ttl='5m', **kw):
        super().__init__(system, schema, **kw)
        self.client = client
        self.cache = {'type': 'ephemeral', 'ttl': ttl}

    def _thinking(self, low=False):
        """Thinking and effort, by model: adaptive thinking with an effort level, or (older models) a thinking
        budget of three quarters of the per-turn ceiling, the rest left for the answer."""
        sp = spec(self.model)
        out = {'format': {'type': 'json_schema', 'schema': self.schema}}
        if sp['effort']:
            out['effort'] = self.turn_effort(low)
        if sp['thinking'] == 'budget':  # older models: a budget of 3/4 of the ceiling (the minimum when retrying)
            thinking = {'type': 'enabled', 'budget_tokens': 1024 if low else self.max_tokens * 3 // 4}
        elif low and sp['can_disable_thinking']:  # low effort doesn't bound adaptive models (v16 Opus 4.8): none
            thinking = {'type': 'disabled'}
        else:
            thinking = {'type': 'adaptive', 'display': 'summarized'}
        return {'thinking': thinking, 'output_config': out}

    async def request(self, messages, low=False):
        """One streamed request. When the account is out of credit (as happens while auto-reload
        catches up with a large batch), wait and retry for up to CREDIT_WAIT seconds, so the game
        pauses instead of failing."""
        waited = 0
        while True:
            try:
                async with self.client.messages.stream(
                        model=self.model, max_tokens=self.max_tokens,
                        system=[{'type': 'text', 'text': self.system, 'cache_control': self.cache}],
                        messages=messages, cache_control=self.cache,
                        **self._thinking(low)) as stream:
                    return await stream.get_final_message()
            except anthropic.APIStatusError as e:
                if low and 'thinking.type.disabled' in str(e) and spec(self.model)['can_disable_thinking']:
                    MODELS.setdefault(self.model, {})['can_disable_thinking'] = False  # retry at low effort
                    continue
                # out of credit (auto-reload lagging) or overloaded after the client's own retries: wait
                transient = 'credit balance' in str(e) or 'Overloaded' in str(e) or getattr(e, 'status_code', 0) >= 500
                if not transient or waited >= CREDIT_WAIT:
                    raise
                await asyncio.sleep(30)
                waited += 30

    def read(self, r):
        usage = r.usage.model_dump(exclude_none=True)
        refusal = r.stop_details.model_dump() if getattr(r, 'stop_details', None) else None
        return Turn(stop=r.stop_reason, text=''.join(b.text for b in r.content if b.type == 'text'),
                    thinking='\n'.join(b.thinking for b in r.content if b.type == 'thinking' and b.thinking),
                    usage=usage, cost=cost(self.model, usage), log={'refusal': refusal},
                    keep=[{'role': 'assistant', 'content': [b.model_dump(exclude_none=True) for b in r.content]}])
