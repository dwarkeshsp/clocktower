"""Gemini models through Google's Gemini API."""
from __future__ import annotations
import json
import os
import urllib.request

from .base import TLS, HttpConversation, Turn, bare_json, in_words
from .models import cost


class GeminiConversation(HttpConversation):
    """Google's Gemini API: generateContent, streamed as server-sent events. Each model turn is kept whole,
    thought parts and their thoughtSignatures included, and sent back unchanged, as Google's API asks. That does not
    let the model read its earlier thoughts: Gemini 4 Neon answers NO ACCESS on the memory check even when they are
    carried, so it is registered as memory 'replies' and told so in its system prompt, like o3 and GPT-5.1-5.4.
    Repeated prefixes are cached by Gemini itself (implicit caching) and billed at the cached-input rate.
    The game's effort sets thinkingLevel; the per-turn ceiling (maxOutputTokens) includes thinking.
    The reply schema goes in responseJsonSchema; if the API rejects the schema, it is stated in the system
    prompt instead and the JSON parsed, as for OpenRouter."""
    URL = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse'
    NAME = 'Gemini'
    WAITS_FOR_CREDIT = False
    LEVELS = {'low': 'low', 'medium': 'medium', 'high': 'high', 'xhigh': 'xhigh', 'max': 'xhigh'}
    REFUSALS = ('SAFETY', 'PROHIBITED_CONTENT', 'BLOCKLIST', 'SPII', 'RECITATION', 'IMAGE_SAFETY')

    def __init__(self, system, schema, *, api_key=None, **kw):
        super().__init__(system, schema, **kw)
        self.key = api_key or os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY')
        if not self.key:
            raise RuntimeError('GEMINI_API_KEY is not set')
        self.schema_in_prompt = False  # set when the API rejects responseJsonSchema

    def user(self, text):
        return {'role': 'user', 'parts': [{'text': text}]}

    def _system(self):
        return {'parts': [{'text': self.system + (in_words(self.schema) if self.schema_in_prompt else '')}]}

    def _post(self, body):
        """One streamed request. Text chunks are joined into one part per run of thought or answer text; a
        thoughtSignature closes the part it arrives on, so every signature goes back exactly where it came."""
        parts, usage, finish, block = [], {}, None, None
        with self.http(self.URL.format(model=self.model), body, {'x-goog-api-key': self.key}) as resp:
            for chunk in self.events(resp):
                if chunk.get('error'):
                    raise ConnectionError(f"stream error: {json.dumps(chunk)[:500]}")
                usage = chunk.get('usageMetadata') or usage
                block = (chunk.get('promptFeedback') or {}).get('blockReason') or block
                for cand in chunk.get('candidates') or []:
                    finish = cand.get('finishReason') or finish
                    for p in (cand.get('content') or {}).get('parts') or []:
                        last = parts[-1] if parts else None
                        if (last is not None and set(p) <= {'text', 'thought', 'thoughtSignature'} and 'text' in last
                                and 'thoughtSignature' not in last and bool(p.get('thought')) == bool(last.get('thought'))):
                            last['text'] += p.get('text', '')
                            if 'thoughtSignature' in p:
                                last['thoughtSignature'] = p['thoughtSignature']
                        else:
                            parts.append(dict(p))
        return {'parts': parts, 'usage': usage, 'finish': block or finish}

    def adapt(self, code, detail, body):
        if code != 400 or self.schema_in_prompt or 'schema' not in detail.lower():
            return False
        self.schema_in_prompt = True  # this model rejects the schema: state it in the prompt instead
        body['systemInstruction'] = self._system()
        body['generationConfig'].pop('responseJsonSchema', None)
        return True

    async def request(self, messages, low=False):
        config = {'maxOutputTokens': self.max_tokens, 'responseMimeType': 'application/json',
                  'thinkingConfig': {'thinkingLevel': self.LEVELS.get(self.turn_effort(low), 'high'),
                                     'includeThoughts': True}}
        if not self.schema_in_prompt:
            config['responseJsonSchema'] = self.schema
        return await self.call({'systemInstruction': self._system(), 'contents': messages, 'generationConfig': config})

    def read(self, raw):
        u, parts, finish = raw['usage'], raw['parts'], raw['finish']
        read, thoughts = u.get('cachedContentTokenCount', 0), u.get('thoughtsTokenCount', 0)
        usage = {'input_tokens': u.get('promptTokenCount', 0) - read, 'cache_read_input_tokens': read,
                 'cache_creation_input_tokens': 0,
                 'output_tokens': u.get('candidatesTokenCount', 0) + thoughts,
                 'output_tokens_details': {'thinking_tokens': thoughts}}
        stop = ('max_tokens' if finish == 'MAX_TOKENS' else 'refusal' if finish in self.REFUSALS
                else 'end_turn' if finish == 'STOP' else finish)
        return Turn(stop=stop, text=''.join(p.get('text', '') for p in parts if not p.get('thought')).strip(),
                    thinking='\n'.join(p.get('text', '') for p in parts if p.get('thought')),
                    usage=usage, cost=cost(self.model, usage), keep=[{'role': 'model', 'parts': parts}])

    def parse(self, text):
        return bare_json(text) if self.schema_in_prompt else json.loads(text)


def list_gemini_models(key=None):
    """The Gemini models this key can call: (name, display name, input and output token limits)."""
    key = key or os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY')
    out, token = [], ''
    while True:
        url = 'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000' + (f'&pageToken={token}' if token else '')
        with urllib.request.urlopen(urllib.request.Request(url, headers={'x-goog-api-key': key}), timeout=60,
                                    context=TLS) as resp:
            page = json.load(resp)
        out += [(m['name'].split('/', 1)[-1], m.get('displayName', ''), m.get('inputTokenLimit'), m.get('outputTokenLimit'))
                for m in page.get('models', []) if 'generateContent' in m.get('supportedGenerationMethods', [])]
        token = page.get('nextPageToken')
        if not token:
            return out
