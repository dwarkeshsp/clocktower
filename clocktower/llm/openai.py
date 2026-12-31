"""GPT and o-series models through OpenAI's Responses API."""
from __future__ import annotations
import json
import math
import os
import urllib.error

from .base import BudgetExceeded, HttpConversation, Turn
from .models import cost, spec


class OpenAIConversation(HttpConversation):
    """OpenAI Responses API with stateless (store=false) reasoning continuity: every output
    item, including encrypted reasoning, is appended to the input for the next turn."""
    URL = 'https://api.openai.com/v1/responses'
    NAME = 'OpenAI'
    REFUSALS_PASS = False

    def __init__(self, system, schema, *, flex=False, api_key=None, **kw):
        super().__init__(system, schema, **kw)
        self.flex = flex
        self.key = api_key or os.environ.get('OPENAI_API_KEY')  # api_key: a player's own key (the play table)
        if not self.key:
            raise RuntimeError('OPENAI_API_KEY is not set')
        self.messages = [{'role': 'developer', 'content': [self._block(system)]}]

    def _headers(self):
        return {'Authorization': f'Bearer {self.key}'}

    def user(self, text):
        return {'role': 'user', 'content': [self._block(text)]}

    def _block(self, text):
        block = {'type': 'input_text', 'text': text}
        if spec(self.model)['explicit_cache']:
            block['prompt_cache_breakpoint'] = {'mode': 'explicit'}
        return block

    def _reasoning(self, low=False):
        sp = spec(self.model)
        out = {'effort': self.turn_effort(low), 'summary': sp['summary']}
        if sp['context']:
            out['context'] = 'all_turns'  # carry reasoning across turns (models that support it)
        return out

    def _post(self, body):
        """One streamed request (server-sent events), returning the final response object. Streaming keeps
        bytes flowing while the model thinks: long unstreamed requests were cut off mid-game ("remote end
        closed connection") at high and max effort."""
        with self.http(self.URL, {**body, 'stream': True}, self._headers()) as resp:
            for event in self.events(resp):
                if event.get('type') in ('response.completed', 'response.incomplete', 'response.failed'):
                    return event['response']
                if event.get('type') == 'error':
                    raise ConnectionError(f"stream error: {json.dumps(event)[:500]}")
        raise ConnectionError('stream ended without a final response')

    def exchange(self, body):
        """Count exact input (including reasoning/schema), then reserve a conservative standard-tier
        cost for EACH network attempt. Unknown outcomes retain their reservation, even after a crash.
        Prices: developers.openai.com/api/docs/models/gpt-6.1-sol (checked 2026-11-05)."""
        if not getattr(self.ledger, 'hard_budget', False):
            return self._post(body)
        if self.model != 'gpt-6.1-sol' or body.get('tools'):
            raise BudgetExceeded('No verified cost bound for this house request.')
        # A probe and the live conversation can share input items; freeze exactly what was counted.
        body = json.loads(json.dumps({**body, 'service_tier': 'default'}))
        count_body = {k: body[k] for k in ('model', 'input', 'text', 'reasoning') if k in body}
        with self.http(self.URL + '/input_tokens', count_body, self._headers(), timeout=30) as resp:
            count = json.load(resp).get('input_tokens')
        output = body['max_output_tokens']
        if type(count) is not int or not 0 <= count <= 922_000 or type(output) is not int or not 1 <= output <= 128_000:
            raise BudgetExceeded('Cannot establish a safe API request cost.')
        # No cache savings assumed: all input may be a 30-minute cache write ($2.50/M).
        # Long-context surcharge applies to all input/cache tokens and all output; include 1% headroom.
        upper = (count * 2.5 * (2 if count > 272_000 else 1)
                 + output * 10 * (1.5 if count > 272_000 else 1)) / 1e6
        upper = math.ceil(upper * 1.01 * 1e6) / 1e6
        reservation = self.ledger.reserve(upper, self.label)
        try:
            raw = self._post(body)
        except urllib.error.HTTPError as e:
            # Rejections before generation are safe to release. Timeouts, conflicts and server errors
            # may have generated a billable response; those reservations stay held for reconciliation.
            if 400 <= e.code < 500 and e.code not in (408, 409):
                self.ledger.add(0, reservation=reservation)
            raise
        usage = raw.get('usage') or {}
        if any(type(usage.get(k)) is not int or usage[k] < 0 for k in ('input_tokens', 'output_tokens')):
            raise BudgetExceeded('API usage is missing; its maximum-cost reservation remains held.')
        detail = usage.get('input_tokens_details') or {}
        cached, written = detail.get('cached_tokens', 0), detail.get('cache_write_tokens', 0)
        if (type(cached) is not int or type(written) is not int or min(cached, written) < 0
                or cached + written > usage['input_tokens'] or usage['input_tokens'] > count
                or usage['output_tokens'] > output or raw.get('service_tier', 'default') != 'default'):
            raise BudgetExceeded('API usage exceeded the verified request bounds; its reservation remains held.')
        raw['_budget_reservation'] = reservation
        return raw

    async def request(self, messages, low=False):
        sp = spec(self.model)
        body = {'model': self.model, 'store': False, 'max_output_tokens': self.max_tokens, 'input': messages,
                'text': {'format': {'type': 'json_schema', 'name': 'game_action', 'strict': True,
                                    'schema': self.schema}},
                'prompt_cache_key': f'clocktower:{self.label}:{id(self) % 10 ** 8}'}
        if sp['reasoning']:
            body['reasoning'] = self._reasoning(low)
        if sp['explicit_cache']:
            body['prompt_cache_options'] = {'mode': 'explicit', 'ttl': '30m'}
        if self.flex:
            body['service_tier'] = 'flex'
        return await self.call(body)

    def read(self, raw):
        u = raw.get('usage') or {}
        d = u.get('input_tokens_details') or {}
        read, write = d.get('cached_tokens', 0), d.get('cache_write_tokens', 0)
        usage = {'input_tokens': u.get('input_tokens', 0) - read - write, 'cache_read_input_tokens': read,
                 'cache_creation_input_tokens': write, 'output_tokens': u.get('output_tokens', 0),
                 'output_tokens_details': {'thinking_tokens': (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0)}}
        priced = usage
        if u.get('input_tokens', 0) > 272_000:  # long-context pricing: input x2, output x1.5
            priced = {k: v * 2 for k, v in usage.items() if k.endswith('input_tokens')}
            priced['output_tokens'] = usage['output_tokens'] * 1.5
        output = raw.get('output') or []
        parts = [c for item in output if item.get('type') == 'message' for c in item.get('content') or []]
        stop = 'refusal' if any(c.get('type') == 'refusal' for c in parts) else raw.get('status')
        if (raw.get('incomplete_details') or {}).get('reason') == 'max_output_tokens':
            stop = 'max_tokens'
        return Turn(stop=stop, usable=stop == 'completed', usage=usage, keep=output,
                    text=''.join(c.get('text', '') for c in parts if c.get('type') == 'output_text'),
                    thinking='\n'.join(s.get('text', '') for item in output if item.get('type') == 'reasoning'
                                       for s in item.get('summary') or []),
                    cost=cost(self.model, priced, 0.5 if raw.get('service_tier') == 'flex' else 1.0),
                    ledger={'reservation': raw['_budget_reservation']} if '_budget_reservation' in raw else {})
