"""The Storyteller: one conversation with one model, for the whole game.

The engine still knows what is legal. Each of its decisions is a Choice with every legal value, and this Storyteller answers it
instead of the scripted style. It also runs the day.
"""
from __future__ import annotations
import asyncio
import json
import threading

from ..engine.characters import ABILITY
from ..engine.schema import _nullable, _obj
from ..engine.storyteller import _key, norm
from ..llm import SeatFailed

NEXT = ['mingle', 'circle', 'nominations', 'end day']

QUESTIONS = {  # by the first part of a Choice's id; {who} is the second
    'drunk_as': 'One player is the Drunk. Which Townsfolk do they think they are?',
    'red_herring': "Which good player registers as a Demon to the Fortune Teller (the red herring)?",
    'bluffs': "Which three good characters do you show the Demon as not in play, to bluff as?",
    'starpass': 'The Imp has killed themselves. Which Minion becomes the Imp?',
    'Mayor': 'The Demon attacks {who}, the Mayor. Who dies? (Naming {who} means the Mayor dies.)',
    'Virgin': '{who} has nominated the Virgin. Do they register as a Townsfolk (and die)?',
    'Slayer': 'The Slayer shoots {who}. Do they register as the Demon (and die)?',
}


def schema(script, names):
    name, character = {'type': 'string', 'enum': list(names)}, {'type': 'string', 'enum': script.all}
    return _obj({'why': {'type': 'string'}, 'say': {'type': 'string'}, 'next': _nullable({'type': 'string', 'enum': NEXT}),
                 'minutes': _nullable({'type': 'integer'}), 'players': {'type': 'array', 'items': name}, 'character': _nullable(character),
                 'characters': {'type': 'array', 'items': character}, 'number': _nullable({'type': 'integer'}),
                 'yes': _nullable({'type': 'boolean'}), 'statements': {'type': 'array', 'items': {'type': 'string'}}})


def short(v):
    """A Storyteller value in a few words."""
    v = {k: x for k, x in norm(v).items() if x not in (None, [])}
    return ' / '.join(', '.join(x) if isinstance(x, list) else ('yes' if x is True else 'no' if x is False else str(x)) for x in v.values()) or 'nothing (none in play)'


def allowed(choice):
    """What the rules allow, as briefly as it can be said."""
    values = choice.values
    fields = [f for f in ('players', 'character', 'characters', 'number', 'yes', 'statements') if any(v[f] not in (None, []) for v in values)]
    text = f'Answer in {" and ".join(f"`{f}`" for f in fields)}. '
    if len(values) <= 30:
        return text + 'The rules allow: ' + '; '.join(short(v) for v in values) + '.'
    parts = []
    for f in fields:
        if f in ('players', 'characters'):
            counts, options = sorted({len(v[f]) for v in values}), sorted({x for v in values for x in v[f]})
            parts.append(f'{" or ".join(map(str, counts))} of {", ".join(options)}')
        else:
            parts.append('one of ' + ', '.join(sorted({str(v[f]) for v in values if v[f] is not None})))
    return text + 'The rules allow ' + ', with '.join(parts) + '.'


class Storyteller:
    """`choose` is called from inside the engine's rules, which don't wait for anything, so the model runs on a loop of its own and
    the game's stands still until it answers. That is why each game has its own process (run.py)."""

    def __init__(self, conversation):
        self.conversation = conversation  # made on the first question, on this Storyteller's own loop
        self.game, self.heard, self.about = None, [], None
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()

    def send(self, prompt, kind):
        text, self.heard = '\n'.join(self.heard).strip(), []
        text = (text + '\n\n' if text else '') + '>>> ' + prompt
        meta = {'kind': kind, 'day': self.game.day, 'beat': None}
        return asyncio.run_coroutine_threadsafe(self.conversation.send(text, meta), self.loop)

    def record(self, reply, what):
        a = reply.action or {}
        if a.get('why'):
            self.game.note(f'{what}: {a["why"]}')
        return a

    def question(self, choice):
        what, _, who = choice.id.partition(':')
        if what in QUESTIONS:
            return QUESTIONS[what].format(who=who)
        if self.about and choice.truths is not None:
            p, target = self.about
            g = self.game.g
            state = 'has no working ability (they are drunk, poisoned or not who they think they are), so this may be false' if g.impaired(p) else 'has a working ability'
            names = [target] if isinstance(target, str) else target if isinstance(target, (list, tuple)) else []  # (a Juggler's is a count)
            target = f' about {" and ".join(names)}' if names else ''
            truths = [v for v in choice.values if _key(v) in choice.truths]
            true = f' A working ability could show: {"; ".join(short(v) for v in truths)}.' if 0 < len(truths) <= 12 else ''
            return f'What does {p.name}, the {p.shown}, learn{target}? {p.name} {state}.{true}'
        rule = ABILITY.get(what)
        return f'Your ruling: {choice.id}.' + (f' ({what}: {rule})' if rule else '')

    def choose(self, choice):
        prompt = f'{self.question(choice)} {allowed(choice)}'
        for _ in range(4):
            a = self.record(self.send(prompt, 'ruling').result(), choice.id)
            value = norm({k: a.get(k) for k in ('players', 'character', 'characters', 'number', 'yes', 'statements')})
            used = {f for v in choice.values for f in v if v[f] not in (None, [])}
            value = norm({f: x for f, x in value.items() if f in used})  # (a stray field doesn't make an answer wrong)
            if choice.legal(value):
                return value
            prompt = f'The rules do not allow {json.dumps(short(value))} here. {allowed(choice)}'
        raise SeatFailed(f'storyteller: no legal answer to {choice.id}')

    async def pace(self, prompt, options):
        """How the day goes on: (what next, minutes, what the Storyteller says aloud)."""
        listed = ', '.join(f'"{o}"' for o in options)
        a = self.record(await asyncio.wrap_future(self.send(f'{prompt} Set `next` ({listed}) and `minutes`.' if options else prompt, 'pace')), 'Day')
        step = a.get('next') if a.get('next') in options else (options[0] if options else None)
        return step, a.get('minutes'), (a.get('say') or '').strip()
