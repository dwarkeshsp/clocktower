"""The scripted Storyteller's discretion: one table of weights per script, and the Choice it picks from.

Everything the Storyteller decides is a Choice: the full list of legal values plus a style, which picks one
at random by these weights. The engine never applies an illegal value.
"""
from __future__ import annotations
import random
from typing import Callable


# How the scripted Storyteller uses its discretion. Every number is a judgment call about what an
# experienced human Storyteller tends to do. There is no separate random floor: the style is itself
# random and can produce any answer a working ability could give in some legal game (tests check
# this), so no plausible option is ever ruled out, and impossible ones never appear.
POLICY = {
    # impaired players
    'drunk_truthful': 0.2,    # per game: the Drunk gets true information (else from their false world)
    'poisoned_false': 0.8,    # per night: a poisoned player's information comes from a false world (else true)
    'false_vouch_evil': 0.7,  # a misinformed Washerwoman's pair includes an evil player (else any player)
    # registration (weighted toward evil, as a Storyteller balancing the game would)
    'spy_evil': 0.1,          # the Spy registers as evil
    'recluse_evil': 0.5,      # the Recluse registers as evil
    'recluse_as_imp': 0.3,    # a Recluse registering as an evil character registers as the Imp (else a Minion)
    'as_bluff': 0.7,          # an evil player shown as a good character is shown as a Demon bluff,
    'as_in_play': 0.1,        # or as a good character in play (else one not in play)
    'misregister_pair': 0.5,  # a Washerwoman/Librarian/Investigator is shown a misregistering Spy/Recluse
    'recluse_slain': 0.2,     # the Slayer's shot kills the Recluse
    'spy_virgin': 0.2,        # the Spy registers as a Townsfolk to the Virgin
    # setup and other
    'drunk_info_weight': 3,   # the Drunk believes they are an information role, 3x as likely as another
    'bluff_drunk_role': 0.05, # the Drunk's apparent character may be among the Demon's bluffs (else kept out)
    'bluff_drunk': 0.05,      # the Drunk may be among the Demon's bluffs (else kept out)
    'herring_townsfolk': 0.85,  # the red herring is a Townsfolk other than the Fortune Teller (else any good player)
    'pair_partner_good': 0.9, # an Investigator's second player is a good player (else anyone)
    'mayor_bounce': 0.5,      # an attack on the Mayor kills someone else
    'bounce_evil': 0.05,      # a Mayor bounce may land on the Minion (else a good player)

    # Bad Moon Rising. A pair (first, again) is for something that should happen about once a game: the
    # chance until it has happened, then the chance after that.
    'bluff_outsider': 0.5,       # one of the Demon's bluffs is an Outsider (the Godfather blurs their number)
    'lunatic_same_demon': 0.7,   # the Lunatic believes they are the Demon that is in play (else another)
    'lunatic_minion_good': 0.8,  # each of the Lunatic's false Minions is a good player (else a real Minion)
    'grandchild_townsfolk': 0.8, # the Grandmother's grandchild is a Townsfolk (else any good player)
    'false_grandchild_evil': 0.7,  # a misinformed Grandmother is shown an evil player (else a good one, wrongly)
    'sailor_drunk_good': 0.5,    # the Sailor chose a good player: the Sailor is the drunk one (else their choice)
    'sailor_drunk_evil': 0.25,   # the Sailor chose an evil player: the Sailor is the drunk one
    'innkeeper_drunk_evil': 0.5, # how likely the Innkeeper's evil choice is to be the drunk one, against 1 for a good one
    'pacifist': (0.5, 0.15),     # an executed good player is saved
    'regurgitate': (0.3, 0.1),   # the Shabaloth brings back a player it chose last night
    'tinker_dies': 0.12,         # per night from the second: the Tinker dies

    # Sects & Violets
    'sweetheart_townsfolk': 0.85,  # a dead Sweetheart makes a living Townsfolk drunk (else anyone)
    'twin_townsfolk': 0.8,       # the Evil Twin's twin is a Townsfolk (else any good player)
    'false_evil_in_play': 0.85,  # the Dreamer's wrong evil character is one in play (else any), as the official advice has it
    'dreamer_shows_claim': 0.5,  # an evil player the Dreamer checks is shown as the character they claim in town (else mostly a bluff)
    'overhear': 0.25,            # the Storyteller overhears a given whisper from a "mad" player
    'mad_executed': 0.6,         # a good player caught breaking madness is executed
    'mad_executed_evil': 0.2,    # an evil one (rarely, so that evil can't use it as a shield)
    'new_kind_quiet': 0.6,       # the Pit-Hag turned a Demon into another Demon: no one dies that night
    'old_demon_dies': 0.7,       # the Pit-Hag made a second Demon, on the evil team: the old one dies
    'old_demon_dies_good': 0.25, # the same, but the new Demon is on the good team

    # Mixed scripts
    'spy_grandchild': 0.2,       # the Spy registers as good to a Grandmother, and is shown as the grandchild
    'guess_misregister': 0.5,    # a Gambler who names what the Spy or Recluse could register as is right
    'balloonist_demon': 0.5,     # how likely the Balloonist is to be shown the Demon, against 1 for each other type
    'puzzle_townsfolk': 0.85,    # the Puzzlemaster's drunk player is a Townsfolk (else an Outsider)
    'puzzle_frames_good': 0.8,   # a wrong guess is answered with a good player's name (else a Minion's)
}


def norm(value):
    """A Storyteller value: any of players, character, number, yes, characters, statements."""
    value = value or {}
    return {'players': list(value.get('players') or []), 'character': value.get('character'),
            'number': value.get('number'), 'yes': value.get('yes'),
            'characters': list(value.get('characters') or []), 'statements': list(value.get('statements') or [])}


def _key(v):
    v = norm(v)
    return tuple(sorted(v['players'])), v['character'], v['number'], v['yes'], tuple(sorted(v['characters'])), tuple(v['statements'])


class Choice:
    """A decision the Storyteller makes: every legal value, and the scripted style."""

    def __init__(self, id, values, style: Callable[[random.Random], dict], truths=None):
        self.id, self.values, self.style = id, [norm(v) for v in values], style
        self.keys = {_key(v) for v in self.values}
        self.truths = None if truths is None else {_key(v) for v in truths}  # what a working ability could give, if it is known
        self.auto = len(self.keys) == 1  # only one legal value: nothing to decide

    def legal(self, value):
        return _key(value) in self.keys

    def options(self, r):
        """The scripted Storyteller's pick: the style (random, and always legal)."""
        if self.auto:
            return self.values[0]
        return norm(self.style(r))


def yes_choice(cid, chance):
    return Choice(cid, [{'yes': True}, {'yes': False}], lambda r: {'yes': r.random() < chance})
