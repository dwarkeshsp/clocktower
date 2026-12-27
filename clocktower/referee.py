"""The referee: narrow questions about what a player actually said, which dice cannot answer.

It rules on a sentence and nothing else. It never chooses who dies or what anyone learns, and it is not told
which models are playing. `None` means it can't be judged, and then nothing happens, as in the official rules.
"""
from __future__ import annotations
import re

from .characters import kind


class PatternReferee:
    """Judges plain statements by pattern ("Alex is the Po", "Blair is evil", "the Demon is a Pukka"), for games
    without models (tests, simulations)."""

    async def truth(self, statement, g):
        text, names = statement.strip().rstrip('.!'), '|'.join(p.name for p in g.players)
        m = re.fullmatch(rf'({names}) is (not )?(?:an? |the )?(.+)', text, re.I)
        if m:
            p, what = g[m[1].title()], m[3].lower()
            if what in ('evil', 'good'): v = p.evil == (what == 'evil')
            elif what in ('demon', 'minion', 'outsider', 'townsfolk'): v = kind(p.character).lower() == what
            elif what in [c.lower() for c in g.script.all]: v = p.character.lower() == what
            else: return None
            return v != bool(m[2])
        m = re.fullmatch(r'the demon is (?:an? |the )?(.+)', text, re.I)
        if m and g.demon():
            return g.demon().character.lower() == m[1].lower()
        return None
