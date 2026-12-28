"""What abilities tell players, and the one rule for when it is false.

An ability that learns something is written once, as `read(r)`: what it would show, read off the Grimoire, with any choice
the Storyteller has left to `r`. Every answer comes from it:

- a working ability reads the real Grimoire;
- a drunk or poisoned one is usually told something false, and so, while a working Vortox is in play, is every Townsfolk;
- something false is usually what the ability would show in a false world where evil players are who they claim to be
  (Grimoire.lie), so that it backs up evil's story. Otherwise it is just wrong (`false(r)`).
"""
from __future__ import annotations

from ..storyteller import Choice, _key, norm


def vortox(g):
    return any(q.ability == 'Vortox' and g.works(q, 'Vortox') for q in g.players)


def answers(g, p, name, truths, everything, read=None, false=None, true=None, about=None):
    """The Storyteller's choice of what p's ability tells them. `truths` are the values a working ability can give and
    `everything` all it could ever say. A working ability shows `true(r)` if that is not simply `read(r)`.
    Someone who asks `about` the same player again is told the same lie, while it still is one."""
    truths, everything = [norm(v) for v in truths], [norm(v) for v in everything]
    keys, legal = {_key(v) for v in truths}, {_key(v) for v in everything}
    wrong = [v for v in everything if _key(v) not in keys]
    true, false = true or read or (lambda r: r.choice(truths)), false or (lambda r: r.choice(everything))

    def lie(r):
        v = g.told.get((p.name, name, about))
        if about is None or v is None or _key(v) not in legal - keys:
            v = g.told[p.name, name, about] = invent(r)
        return v

    def invent(r):
        v = g.lie(p, r, read, legal, keys) if read and wrong else None
        for _ in range(50):
            if v is not None:
                return v
            v = norm(false(r))
            if _key(v) in keys or _key(v) not in legal:
                v = None
        return r.choice(wrong or everything)

    if wrong and p.acting in g.script.townsfolk and vortox(g):
        return Choice(f'{name}:{p.name}', wrong, lie, truths)
    if g.impaired(p):
        return Choice(f'{name}:{p.name}', everything, lambda r: lie(r) if g.misled(p, r) else true(r), truths)
    return Choice(f'{name}:{p.name}', truths, true, truths)


def inform(game, p, name, truths, everything, read=None, false=None, true=None, target=None, about=None):
    """Tell p what their ability learned."""
    return game.learn(p, answers(game.g, p, name, list(truths), list(everything), read, false, true, about), target, value=True)


def yes_no(game, p, name, truth, target=None, possible=True):
    """With `possible` false everyone knows the answer is no, so only a Vortox has the Storyteller say yes."""
    inform(game, p, name, [{'yes': truth}], [{'yes': True}, {'yes': False}] if possible or vortox(game.g) else [{'yes': False}], target=target)


def number(g, p, name, truths, most, read, least=0, true=None):
    """A number from `least` to `most`: one that is just wrong is a near miss more often than a wild one."""
    truths = sorted(truths)
    as_value = lambda f: f and (lambda r: {'number': f(r)})
    return answers(g, p, name, [{'number': x} for x in truths], [{'number': x} for x in range(least, most + 1)], as_value(read),
                   lambda r: {'number': max(least, min(most, r.choice(truths) + r.choice((-1, -1, 1, 1, 2))))}, as_value(true))
