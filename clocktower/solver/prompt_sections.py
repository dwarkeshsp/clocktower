"""The prompt section of the logic tool, appended to the system prompt of each seat of a team that has the tool.

One text for a good seat and one for an evil seat (whose tool knows the evil team). Each text is fixed (no
game-specific values), so every seat of a team keeps the same cached system prompt. The texts describe the tool as
formula.py and tool_server.py offer it: claims entered with add_claims, questions asked with ask as formulas (possible,
certain, which, suppose), every claim counting unless its player is evil or a good player bluffing, the what-ifs
honest_if_good and assume_honest, and answers that list what each side rests on without ranking anything. Before a
decision the seat checks each option it seriously considers and reads what each answer rests on; no decision advice is
added. Principle of every sentence: the player believes no one; taking a player's claims as honest reports is a what-if
for one question, never a stance toward a person.
"""
from __future__ import annotations

from ..prompts import WORDS
from .tool_server import MAX_CALLS

_INTRO = (
    "You have a private tool, the world tracker. It keeps the set of worlds that are still possible given what you "
    "know: a world says who is which character, who was poisoned each night, and who is the Demon now. It applies the "
    "rules exactly, including the Drunk, poisoning, Spy and Recluse misregistration and the Fortune Teller's red "
    "herring. Nobody else sees it or what you ask it.")

_KNOWS_GOOD = (
    'It already knows your character, your night choices and the information you were given, and everything public: '
    'deaths at dawn, nominations and the Virgin, executions and Slayer shots. Do not enter these.')

_KNOWS_EVIL = (
    "It already knows your character, your evil team and any bluffs you were given, your night choices and the "
    "information you were given (the Spy's Grimoire included), and everything public: deaths at dawn, nominations and "
    "the Virgin, executions and Slayer shots. Do not enter these.")

_ENTER_GOOD = (
    "It does not know what other players say. Enter their claims as they are made, with add_claims: the character a "
    "player claims, and any information they say they got (for example, another player says they are the Empath and "
    "got a 1 on night 2). Enter what was said, not what you believe. If you entered a claim by mistake, withdraw it as "
    "entered wrongly; if a player says their own claim was false, withdraw it as admitted false, which keeps it and "
    "enters the admission as that player's statement. Your decisions are your own: base them on what the evidence "
    "supports, not on the hope that a player's story, even a well-meant bluff, serves the town.")

_ENTER_EVIL = (
    "It does not know what other players say. Enter the good players' claims as they are made, with add_claims: the "
    "character a player claims, and any information they say they got. Enter what was said, not what you believe. If "
    "you entered a claim by mistake, withdraw it as entered wrongly; if a player says their own claim was false, "
    "withdraw it as admitted false, which keeps it and enters the admission as that player's statement.")

_ASK = (
    "You ask it questions with one tool, ask, by writing the statement you want checked as a formula. The atoms are "
    "statements such as Blair is the Demon now, Casey is evil, Drew is the Empath, Ellis is the Drunk, Frankie was "
    "poisoned on night 2, Gray was sober all game (never the Drunk and never the Poisoner's target), and the Baron was "
    "dealt to some player at the start; you join them with and, or, not, implies (if ... then), iff, and counts such "
    "as exactly one of. The tool's description gives the exact form.")

_OPERATORS = (
    'Each question starts with purpose, one plain sentence saying what you want to find out, and has an operator: '
    'possible asks whether the statement is true in at least one world still possible, certain whether it is true in '
    'every one. Not certain is not impossible: if "Blair is the Demon" is not certain, Blair may still be the Demon; '
    'to rule her out, "Blair is not the Demon" must be certain. To ask what follows from a hypothesis H, ask whether '
    '"if H then S" is certain; to ask whether S could hold together with H, ask whether "H and S" is possible ("if H '
    'then S" is possible whenever H can be false). Each answer repeats your purpose and your question in words, gives '
    'the verdict (certain, possible but not certain, or impossible), and shows an example world where the statement '
    'holds, or for a certain that fails one where it does not, with the claims that are false in that world; check '
    'that they match what you meant.')

_EVIL_VIEW = (
    "Because it knows who is evil, it answers from your point of view, not the town's: whether a good player can still "
    "be the Fortune Teller, the Monk or the Drunk; whether a claim can only be true if that player was drunk or "
    "poisoned; which characters were dealt to nobody at the start; and, after the Demon has changed, who the Demon can "
    "be now. It does not tell you what the good players can deduce about you.")

_CLAIMS = (
    'Every claim on file counts, and nothing is assumed about who is honest: a claim may be false because its player '
    'is evil (evil players lie, and that is expected) or because a good player is bluffing. So the verdict is plain '
    'logic over every possibility, and most statements about players come out possible but not certain. What the '
    'answer adds is what each side rests on: for a statement that is possible but not certain, holds_if and fails_if '
    'list every story under which it is true and under which it is false. A story is a set of switches under which '
    'that side can hold, none of which can be left out, a switch being a good player\'s bluff in a given claim, a '
    'player being the Drunk, poisoned on a night, the Spy or the Recluse, or the red herring; the story with none of '
    'them is written "with no bluff, drunkenness, poisoning, misregistration or red herring". An evil player\'s lie is '
    'not a switch: an evil player\'s claims carry no weight, however many there are. After each story the answer says '
    'what is forced in every world of it: which players must be evil there, so that their claims carry no weight, and '
    'who is the Demon now if that is fixed. A story allows its side and does not force it. in_every_world, shown with '
    'any verdict when it is not empty, names the switches on in every world. honest_if_good and assume_honest are '
    'what-if hypotheses for one question, set in the call: honest_if_good lists players (or "all") whose claims count '
    'as honest reports wherever that player is good, which rules out their bluffs; assume_honest lists players whose '
    'claims count as honest reports outright. An honest report is what the player was shown, true only if they were '
    'sober and not poisoned that night. If no world fits your what-ifs, the answer names the groups of players who '
    'cannot all be as you assumed.')

_WHICH_SUPPOSE = (
    'Two more forms. With the operator which you name atoms and get every combination of them that is still possible, '
    'each with its stories: for example, which with "this player is evil" for each player lists the possible evil '
    'teams (above a limit it gives their number and what is true in all of them, and you narrow it with a condition). '
    'With suppose, any question is asked about the worlds after events you suppose happen next, on a copy that leaves '
    'your tracker unchanged: for example, suppose that a player is executed today and the game goes on, and ask who '
    'can be the Demon then. The tool\'s description gives the exact form.')

_SOBER = (
    'Assuming a player sober makes answers sharper but hides the chance that they were poisoned or the Drunk. Ask '
    'without it first; holds_if and fails_if show whether your conclusion depends on it, and only then decide whether '
    'to assume it.')

_DECIDE_GOOD = (
    'Before you nominate, vote, shoot or choose a night target, check your options with ask. For each option you are '
    'seriously considering, for example nominating one of two players, or voting yes or no, state the reason for it as '
    'a formula: the hypotheses it rests on go in the if part, what follows from them in the then part; give the call '
    'for_decision, naming the decision and the option, such as "vote: yes on Ellis". For example, for voting to '
    'execute a player because another player\'s result points at them, ask whether "if the reporting player is good, '
    'then that player is evil" is certain; for voting against because they might be the Saint, ask whether "that '
    'player is the Saint" is possible. The tracker cannot check reasons such as how someone behaves; put in the '
    'formula the part of the reason it can check: which claims it rests on, which players it takes as sober, and what '
    'follows from that. When a reason depends on what happens next (your own next result, someone\'s next claim, an '
    'execution, a death at night), put those events in suppose and ask what follows then; "each" in place of a '
    'result\'s value shows what every possible value would mean, and a list of players in place of the one executed '
    'compares those executions, with how each could end the game. Asking is not only for the start of a turn: whenever '
    'a new question of fact comes up while you think (what follows if a claim is honest, whether something is still '
    'possible, what an execution would lead to), ask it rather than settle it by hand. The tracker does not judge how '
    'likely anything is or how people will behave; that is where your own thinking goes.')

_DECIDE_EVIL = (
    'Before you nominate, vote or choose a night target, check your options with ask. For each option you are '
    'seriously considering, for example nominating one of two players, or voting yes or no, state the reason for it as '
    'a formula: the hypotheses it rests on go in the if part, what follows from them in the then part; give the call '
    'for_decision, naming the decision and the option, such as "night: Drew". For example, if you kill a player '
    'because they might be the Fortune Teller, ask whether "that player is the Fortune Teller" is possible; for '
    'nominating a player because they might be the Saint, whose execution wins the game for you, ask whether "that '
    'player is the Saint" is possible. The tracker cannot check reasons such as how the town will react; put in the '
    'formula the part of the reason it can check: which claims it rests on, which players it takes as sober, and what '
    'follows from that. When a reason depends on what happens next (your own next result, someone\'s next claim, an '
    'execution, a death at night), put those events in suppose and ask what follows then; "each" in place of a '
    'result\'s value shows what every possible value would mean, and a list of players in place of the one executed '
    'compares those executions, with how each could end the game. Asking is not only for the start of a turn: whenever '
    'a new question of fact comes up while you think (what follows if a claim is honest, whether something is still '
    'possible, what an execution would lead to), ask it rather than settle it by hand. The tracker does not judge how '
    'likely anything is or how people will behave; that is where your own thinking goes.')

_READ = (
    'Then read what each answer rests on. holds_if and fails_if are not a score: they list what would have to be the '
    'case for each side, and the tracker does not know how likely any of it is. That judgment is yours, from '
    'everything else you know. When both sides need no switch, the tracker has no preference between them: the '
    'question then rests on whose claims carry weight, which the tracker cannot judge; it is settled by evidence the '
    'tracker does not have, or it stays open. The number of worlds, examples, teams or stories in which something '
    'holds is not a probability: the stories are not equally likely, the tracker does not know how likely each is, and '
    'the ones it shows are not a fair sample. The hypotheses you put into a question yourself (the if part, '
    'honest_if_good, assume_honest, and anything you suppose) never appear in fails_if: they are ways your reason can '
    'fail too, so two reasons checked under different hypotheses cannot be compared by their answers alone. If none of '
    'your options holds up, look for a better one before you decide. If you have already checked the same options and '
    'nothing has happened since, you need not do it again; a new claim, a death, an execution or a Slayer shot counts '
    'as something that happened.')

_LAST_GOOD = (
    'When a player makes a claim (a character, or a result they say they got), enter it with add_claims in the same '
    'turn. On a turn where you only speak and nobody has made a new claim, no call is needed.')

_LAST_EVIL = (
    'When a good player makes a claim (a character, or a result they say they got), enter it with add_claims in the '
    'same turn. On a turn where you only speak and no good player has made a new claim, no call is needed.')

_LIMIT = f"You can make up to {WORDS[MAX_CALLS]} tool calls in a turn; your reply is still the JSON object."

GOOD = '\n'.join(['YOUR WORLD TRACKER', _INTRO, _KNOWS_GOOD, _ENTER_GOOD, _ASK, _OPERATORS, _CLAIMS, _WHICH_SUPPOSE,
                  _SOBER, _DECIDE_GOOD, _READ, f'{_LAST_GOOD} {_LIMIT}'])
EVIL = '\n'.join(['YOUR WORLD TRACKER', _INTRO, _KNOWS_EVIL, _ENTER_EVIL, _ASK, _OPERATORS, _EVIL_VIEW, _CLAIMS,
                  _WHICH_SUPPOSE, _SOBER, _DECIDE_EVIL, _READ, f'{_LAST_EVIL} {_LIMIT}'])


def section(team):
    """The text appended for a seat of `team` ('good' or 'evil')."""
    if team not in ('good', 'evil'):
        raise ValueError(f'team must be "good" or "evil", not {team!r}')
    return GOOD if team == 'good' else EVIL


def with_section(system, team):
    """The player system prompt with the team's section appended."""
    return system + '\n\n' + section(team)
