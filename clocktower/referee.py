"""The referee: narrow questions about what a player actually said, which dice cannot answer.

It rules on a sentence and nothing else. It never chooses who dies or what anyone learns, and it is not told
which models are playing. `None` means it can't be judged, and then nothing happens, as in the official rules.
"""
from __future__ import annotations
import re

from .characters import kind, script_text
from .schema import _obj


class PatternReferee:
    """Judges plain statements by pattern ("Alex is the Po", "Blair is evil", "the Demon is a Pukka"), for games
    without models (tests, simulations)."""

    async def truth(self, statement, game):
        g = game.g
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


RULES = """You are the referee for a game of Blood on the Clocktower ({name} script). A player has made the Gossip's public statement. Decide whether it was true at the moment it was said. You are shown everything that is really going on; the players are not.

Answer "true" or "false" only if the statement is a definite claim about this game that the facts settle, reading the words the way the table would. Answer "unclear" if it is vague, an opinion, a question, about the future, about what someone privately thinks, or if it depends on something the facts do not show. If a statement joins several claims, it is true only if all of them are ("or" needs one). A player's team is the team they are on now. A player who is alive but registers as dead is alive.

CHARACTERS
{characters}"""
SCHEMA = _obj({'say': {'type': 'string', 'description': 'one sentence of reasoning'},
               'verdict': {'type': 'string', 'enum': ['true', 'false', 'unclear']}})


def facts(game):
    """What the referee is shown: the Grimoire, and what has happened at night and to whom."""
    g, lines = game.g, []
    for p in g.players:
        tags = [('alive, but registers as dead' if p.looks_dead else 'alive') if p.alive else 'dead']
        if g.is_poisoned(p): tags.append('drunk or poisoned')
        if p.shown != p.character: tags.append(f'believes they are the {p.shown}')
        lines.append(f'{p.seat + 1}. {p.name}: {p.character} ({"evil" if p.evil else "good"}; {", ".join(tags)})')
    lines += ['', f'It is day {game.day}. Seats run clockwise in this order, and the last sits beside the first.',
              'What has happened:']
    for e in game.events:
        d, when = e['data'], f'{"Night" if e["phase"] == "night" else "Day"} {e["day"]}'
        if e['kind'] == 'night_choice':
            lines.append(f'{when}: {d["player"]} ({d["role"]}) chose {", ".join(d["targets"]) or "nobody"}.')
        elif e['kind'] == 'death':
            lines.append(f'{when}: {d["player"]} died ({d["cause"]}).')
        elif e['kind'] == 'revived':
            lines.append(f'{when}: {d["player"]} came back to life ({d["cause"]}).')
        elif e['kind'] == 'turns':
            lines.append(f'{when}: {d["player"]} became {d["team"]}.')
        elif e['kind'] == 'st_note':
            lines.append(f'{when}: {d["text"]}')
        elif e['kind'] == 'nomination':
            lines.append(f'{when}: {d["nominator"]} nominated {d["nominee"]}.')
        elif e['kind'] == 'execution':
            lines.append(f'{when}: {d["player"]} was executed{" but did not die" if d.get("survived") else ""}.')
    return '\n'.join(lines)


class ModelReferee:
    """One fixed model, the same in every game whoever is playing. `ask(system, schema)` starts a conversation."""

    def __init__(self, ask):
        self.ask = ask

    async def truth(self, statement, game):
        system = RULES.format(name=game.script.name, characters=script_text(game.script))
        reply = await self.ask(system, SCHEMA).send(f'{facts(game)}\n\nThe statement: "{statement}"',
                                                    {'kind': 'referee', 'day': game.day, 'beat': None})
        action = reply.action or {}
        game.note(f'Referee on "{statement}": {action.get("verdict")}. {action.get("say") or ""}')
        return {'true': True, 'false': False}.get(action.get('verdict'))
