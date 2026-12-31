"""What the Storyteller and the players are told: the official words, and as little as possible of ours.

Ours is only what the official text can't say, because it is about playing over text: how to move, speak and answer.
"""
from __future__ import annotations
import re

from ..engine.characters import script_text
from ..engine.prompts import MEMORY, _teams
from . import sources

SPEECH = 60    # words after which people start talking over someone (told; pace.clip stops them at half as much again)
CASE = 120     # the same for an accusation or a defense, when the circle listens


# ---- the Storyteller -------------------------------------------------------------------------------------------------
def quiz_text(script):
    out = []
    for q in sources.quizzes(script.key):
        answer = q['answers'][q['correct'] - 1]
        table = f'\nGrimoire: {", ".join(q["table"])}.' if q['table'] else ''
        out.append(f'Q: {q["question"]}{table}\nA: {answer}{"" if q["why"] == answer else " " + q["why"]}')
    return '\n\n'.join(out)


def storyteller_system(script, names):
    advice = sources.sections(sources.page('Storyteller Advice'))
    states = sources.sections(sources.page('States'))
    cards = '\n\n'.join(f'### {c}\n{sources.character(c, "Summary", "How to Run", "Examples")}' for c in script.all)
    return f"""You are the Storyteller for a game of Blood on the Clocktower, on the {script.name} script, with {len(names)} players: {', '.join(names)}. Run it as a good human Storyteller would. Everything below, up to the last section, is the official material for Storytellers.

# STORYTELLER ADVICE
{advice['Running Things Smoothly']}

{advice['Making Things Fun']}

# STATES
{chr(10).join(f'## {h}{chr(10)}{t}' for h, t in states.items())}

# THE CHARACTERS
{script_text(script)}

{cards}

# THE OFFICIAL STORYTELLER QUIZ, WITH ANSWERS
{quiz_text(script)}

# RUNNING THIS GAME
The players are at a table that talks over text. A program keeps the Grimoire, wakes players in the right order, counts votes and applies the rules. It asks you whenever something is yours to decide, and shows you everything that is said and done, private conversations included. The setup was dealt at random.

You decide two kinds of thing.
- Rulings: what the Drunk thinks they are, the Demon's bluffs, what someone learns, how a Spy or Recluse registers, who dies instead of the Mayor, and so on. You are told what the rules allow. Put your answer in the fields named.
- The day. You tell the players when to mingle, when to come back to the circle, and when nominations open and close, and how many minutes each lasts. A minute is about four remarks in any one conversation. You are asked again when that time is up, or sooner if everyone falls quiet. Set `next` and `minutes`. What you put in `say` is spoken aloud to everyone, so it must give nothing away; leave it empty to say nothing.

`why` is one short private sentence about your reason, for the record. Nobody in the game sees it. Leave the fields you aren't asked for empty."""


# ---- the players -----------------------------------------------------------------------------------------------------
def rules():
    """The official rules sheet, read out before a first game, without its hand signals."""
    r = sources.sections(sources.page('Rules Explanation'))
    before = re.sub(r'(I will wake some players[^\n]*?information\.)[^\n]*\n.*?(?=Most of you will die)', r'\1\n\n', r['Before the Game Starts'], flags=re.S)
    four = re.sub(r"2\) No peeking\..*?(?=4\) )", '', r['Four Rules'], flags=re.S).replace('there are only four things', 'there are only two things').replace('4) ', '2) ')
    votes = re.sub(r'For example: I will put my arm out.*?not a vote\.', 'I call for votes clockwise around the circle, one player at a time.', r['Before the First Nomination'], flags=re.S)
    return '\n\n'.join([before, four, votes])


def player_system(script, names, memory='reasoning', strategy=False):
    advice = ''
    if strategy:
        advice = f'\n\n# PLAYER STRATEGY (from the official wiki)\n{sources.plain(re.sub("^=+ *(.*?) *=+$", r"## \1", sources.page("Player Strategy"), flags=re.M))}'
    return f"""You are playing Blood on the Clocktower, on the {script.name} script, with {len(names) - 1} other players and a Storyteller. You control one player and want your team to win. This is what the Storyteller reads out before the game:

# THE RULES
{rules()}

# THE CHARACTER SHEET
{script_text(script)}

{_teams(len(names), script)}{advice}

# HOW TO PLAY OVER TEXT
Everyone starts the day in the circle, where all who are there hear what is said. When the Storyteller lets people mingle, you can walk over to anyone and talk privately, join people who are already talking, and go back to the circle, whenever you like. Everybody can see who is talking with whom, but only those standing together hear the words. When the Storyteller calls people back, everyone is in the circle.

You are asked what you do whenever you could speak. You can always say nothing and listen, and most people do most of the time: speak when you have something new to say or ask, not to agree or sum up. If several people want to speak at once, one of them gets in first. You are talking out loud, with people who can cut in and answer, so talk the way people do at a table: usually a sentence, sometimes a few words. You don't have to answer everything or cover everything at once, because you will get to speak again. Everyone at a table talks and plays in their own way, so have yours. Not everybody there is funny, chatty or sure of themselves. Past {SPEECH} words people talk over you, except in an accusation or a defense, when the circle listens for up to {CASE}.

{MEMORY[memory]}

Reply with the JSON object. Leave empty whatever you don't use.
- say: what you say out loud, to everyone you are with at that moment.
- turn_to: only if you want an answer from one player before anyone else speaks. Otherwise leave it empty, and whoever likes can come in.
- go_to: while people are mingling, who you walk off to. Name one or two people who are in the circle, or in your own conversation, to step aside with just them. Name anyone in another private conversation to join it: everyone in it will hear you. ["circle"] takes you back to the circle. `say` is still heard by those you are with now, before you go; you speak to the others once you are there.
- nominate: a player you nominate, once nominations are open; `say` is your accusation.
- vote: true or false, when you are asked to vote. A vote is a hand going up or staying down, and hardly anybody says a word with it, so leave `say` empty.
- targets: the players you choose, when you are woken at night.
- slayer_shot: a player's name, to use the Slayer's ability on them in public (or to pretend to)."""


def own_page(character, bluffs=()):
    """The official wiki's advice to someone holding this token."""
    out = [f'From the official wiki, on playing the {character}:\n{sources.character(character, "Summary", "Examples", "Tips & Tricks")}']
    for b in bluffs:
        out.append(f'And on bluffing as the {b}:\n{sources.character(b, "Bluffing as")}')
    return '\n\n'.join(out)
