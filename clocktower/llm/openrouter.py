"""Older Claude models through OpenRouter."""
from __future__ import annotations
import json
import os

from .base import HttpConversation, Turn, bare_json, in_words
from .models import cost


class OpenRouterConversation(HttpConversation):
    """Older Claude models still served only through OpenRouter (Amazon Bedrock): chat completions with a
    thinking budget (three quarters of the ceiling, as for the other budget-thinking Claude models) and
    Anthropic prompt caching. These endpoints take no structured-output setting, so the reply schema is
    stated in the system prompt and the JSON is parsed (a malformed reply is retried). The API drops
    earlier thinking from the context, so these models remember their replies only."""
    URL = 'https://openrouter.ai/api/v1/chat/completions'
    NAME = 'OpenRouter'
    REFUSALS_PASS = False

    def __init__(self, system, schema, **kw):
        super().__init__(system, schema, **kw)
        self.key = os.environ.get('OPENROUTER_API_KEY')
        if not self.key:
            raise RuntimeError('OPENROUTER_API_KEY is not set')
        self.slug = self.model.split(':', 1)[1]
        self.messages = [{'role': 'system', 'content': [{'type': 'text', 'text': system + in_words(schema),
                                                         'cache_control': {'type': 'ephemeral'}}]}]

    def user(self, text):
        return {'role': 'user', 'content': [{'type': 'text', 'text': text}]}

    def _post(self, body):
        with self.http(self.URL, body, {'Authorization': f'Bearer {self.key}'}) as resp:
            return json.load(resp)

    async def request(self, messages, low=False):
        for m in messages[1:]:  # one cache breakpoint on the newest user turn (plus the system prompt)
            if m['role'] == 'user':
                m['content'][-1].pop('cache_control', None)
        messages[-1]['content'][-1]['cache_control'] = {'type': 'ephemeral'}
        return await self.call({'model': self.slug, 'messages': messages, 'max_tokens': self.max_tokens,
                                'reasoning': {'max_tokens': 1024 if low else self.max_tokens * 3 // 4},
                                'usage': {'include': True}, 'provider': {'require_parameters': True}})

    def read(self, raw):
        u = raw.get('usage') or {}
        read = (u.get('prompt_tokens_details') or {}).get('cached_tokens', 0)
        write = (u.get('prompt_tokens_details') or {}).get('cache_write_tokens', 0)
        usage = {'input_tokens': u.get('prompt_tokens', 0) - read - write, 'cache_read_input_tokens': read,
                 'cache_creation_input_tokens': write, 'output_tokens': u.get('completion_tokens', 0),
                 'output_tokens_details': {'thinking_tokens': (u.get('completion_tokens_details') or {}).get('reasoning_tokens', 0)}}
        choice = (raw.get('choices') or [{}])[0]
        msg, finish = choice.get('message') or {}, choice.get('finish_reason')
        out = (msg.get('content') or '').strip()
        return Turn(stop={'stop': 'end_turn', 'length': 'max_tokens'}.get(finish, finish), text=out,
                    thinking=msg.get('reasoning') or '', usage=usage,
                    cost=u.get('cost') if u.get('cost') is not None else cost(self.model, usage),
                    keep=[{'role': 'assistant', 'content': out}])

    def parse(self, text):
        return bare_json(text)
