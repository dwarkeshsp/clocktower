"""The referee: narrow questions about what a player actually said, which dice cannot answer.

It rules on a sentence and nothing else. It never chooses who dies or what anyone learns, and it is not told
which models are playing. `None` means it can't be judged, and then nothing happens, as in the official rules.
"""
from __future__ import annotations
import re

from .characters import kind, script_text
from .llm import BudgetExceeded, SeatFailed
from .schema import _obj
from .state import ROLES

REFEREE = 'claude-sonnet-5-5'  # the same model in every rated game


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

    answer = truth

    async def accuracy(self, guess, ability, game):
        """How close an Amnesiac's guess is, by the share of the ability's words it has."""
        words = lambda s: set(re.findall(r'[a-z]{4,}|[0-9]', s.lower()))
        share = len(words(guess) & words(ability)) / len(words(ability))
        return 'bingo' if share > 0.9 else 'hot' if share > 0.6 else 'warm' if share > 0.3 else 'cold'

    async def claimed(self, p, speech, game):
        """The character p last said they were, or None."""
        claims = [m[1] for s in speech for m in re.finditer(r"I(?:'m| am) the ([A-Z][\w' -]*\w)", s)]
        return next((c for c in reversed(claims) if c in game.script.all), None)

    async def broke_madness(self, p, what, must, speech, game, all_days=False, earlier=()):
        """`must`: p has to claim to be `what` (else: must not). `earlier`: what they said in town on days before."""
        claims = [m[1] for s in speech for m in re.finditer(r"I(?:'m| am) the ([A-Z][\w' -]*\w)", s)]
        if must:
            return any(c != what for c in claims)
        return any(c in game.script.outsiders for c in claims)


HEAD = """You are the referee for a game of Blood on the Clocktower ({name} script). {task}

CHARACTERS
{characters}"""
STATEMENT = """A player has made a statement, or asked the Storyteller a yes/no question. Decide whether the statement is true (or the answer to the question is yes: verdict "true") at this moment. You are shown everything that is really going on; the players are not.

Answer "true" or "false" only if the statement is a definite claim about this game that the facts settle, reading the words the way the table would. Answer "unclear" if it is vague, an opinion, not a yes/no matter, about the future, about what someone privately thinks, or if it depends on something the facts do not show. If a statement joins several claims, it is true only if all of them are ("or" needs one). A player's team is the team they are on now. A player who is alive but registers as dead is alive."""
MADNESS = """You judge "madness", as a fair and experienced human Storyteller does. You are given what one player has said today in town, and any whispers the Storyteller happened to overhear. Judge the effort and the intent, not the skill: a player may be clumsy, evasive about details, or disbelieved and still be keeping it.

{rule} Verdict "kept" or "broke"; if it is a close call, "kept"."""
MUST = """They must sincerely try to convince the town that they are the {what}. They break it if today they claim to be something else, tell someone (in an overheard whisper too) that they are only pretending or were made to say it, wink or hint that it is untrue, or have had chances to speak and the town has still never heard them claim to be the {what}. A claim they made in town on an earlier day still stands until they take it back, so not repeating it today keeps it. So does saying that they are really the {what} and that something else they claimed before was a bluff."""
MUST_NOT = """They must not let on that they are {what}. They break it if they claim or clearly hint to anyone that they are an Outsider, or say they could be executed for what they say. Claiming to be something else, or saying nothing about their character, keeps it. So does preferring not to be executed, or hoping to be killed at night instead: anyone may say that. So does talking about somebody else: what they say of another player's character, or of a hint another player gave them, is not a hint about their own."""


PIXIE = """They were asked to convince the town that they are the {what}. Verdict "kept" if, taking the whole game together, they made a real and sincere-sounding effort to be believed to be the {what}: they claimed it in town and stood by it. Verdict "broke" if they never clearly claimed it, claimed to be something else, or let on that they were only pretending."""
ACCURACY = """The Amnesiac has an ability but does not know what it is. Each day they guess, and the Storyteller says how close the guess is. Compare the guess with the real ability, by what it says and not how it is worded.

"bingo": the same ability in substance (small differences in wording, or leaving out a detail such as which nights, are fine). "hot": the right idea with one important part wrong or missing. "warm": something real in common, such as the kind of thing it learns or does, but not the main idea. "cold": little or nothing in common."""
CLAIM = """You are given everything one player has said to the other team, or to the town, this game. Name the character on this script they have most recently claimed to be. A character they name in passing, or as what their ability showed them about someone else, is not a claim, and nor is one they say they made up. Answer "none" if they never clearly claimed one."""


def facts(game):
    """What the referee is shown: the Grimoire, and what has happened at night and to whom."""
    g, lines = game.g, []
    for p in g.players:
        tags = [('alive, but registers as dead' if p.looks_dead else 'alive') if p.alive else 'dead']
        if g.is_poisoned(p): tags.append('drunk or poisoned')
        if p.shown != p.character: tags.append(f'believes they are the {p.shown}')
        if p.gained: tags.append(f'has the ability: {ROLES[p.gained].text}' if ROLES[p.gained].slot else f'has the ability of the {p.gained}')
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
        elif e['kind'] == 'becomes':
            lines.append(f'{when}: {d["player"]} became the {d["character"]}.')
        elif e['kind'] == 'vote' and d['yes']:
            lines.append(f'{when}: {d["voter"]} voted for {d["nominee"]}.')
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

    async def rule(self, game, task, text, verdicts):
        system = HEAD.format(name=game.script.name, task=task, characters=script_text(game.script))
        schema = _obj({'say': {'type': 'string', 'description': 'one sentence of reasoning'},
                       'verdict': {'type': 'string', 'enum': verdicts}})
        try:
            reply = await self.ask(system, schema).send(text, {'kind': 'referee', 'day': game.day, 'beat': None})
        except BudgetExceeded:
            raise
        except Exception as e:  # as for a seat: stop the game, which resumes from its last dusk
            raise SeatFailed(f'referee: {e!r}') from e
        action = reply.action or {}
        game.note(f'Referee: {action.get("verdict")}. {action.get("say") or ""} ({text.splitlines()[-1]})')
        return action.get('verdict')

    async def truth(self, statement, game):
        verdict = await self.rule(game, STATEMENT, f'{facts(game)}\n\nThe statement or question: "{statement}"',
                                  ['true', 'false', 'unclear'])
        return {'true': True, 'false': False}.get(verdict)

    answer = truth

    async def accuracy(self, guess, ability, game):
        return await self.rule(game, ACCURACY, f'The real ability: "{ability}"\nThe guess: "{guess}"', ['cold', 'warm', 'hot', 'bingo'])

    async def claimed(self, p, speech, game):
        said = '\n'.join(f'- {s}' for s in speech) or '(nothing)'
        verdict = await self.rule(game, CLAIM, f'What {p.name} has said:\n{said}\n\nWhich character has {p.name} claimed to be?',
                                  game.script.all + ['none'])
        return None if verdict == 'none' else verdict

    async def broke_madness(self, p, what, must, speech, game, all_days=False, earlier=()):
        rule = (PIXIE if all_days else MUST if must else MUST_NOT).format(what=what)
        said = '\n'.join(f'- {s}' for s in speech) or '(nothing)'
        before = 'What they said in town on earlier days:\n' + '\n'.join(f'- {s}' for s in earlier) + '\n\n' if must and earlier else ''
        text = f'Day {game.day}. {before}What {p.name} has said {"this game" if all_days else "today"}:\n{said}\n\nHas {p.name} kept or broken their madness?'
        return await self.rule(game, MADNESS.format(rule=rule), text, ['kept', 'broke']) == 'broke'
