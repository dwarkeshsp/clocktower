"""One card per character: everything the engine needs to know about what a character does.

A card is a Role with only the moments that matter to it filled in. The engine (clocktower/game.py) calls
them in a fixed order and never asks which script is being played, so any script can use any card:

    setup       before the game: decisions about the bag and what players are shown
    question    is this player woken tonight, and what are they asked?
    act         what their answer does
    before      just before this character's turn in the night, whether or not it will be asked anything
    stir        a step the Storyteller takes for this character at night (dead or alive)
    inform      what their ability tells them tonight
    chosen      another player picked this one with an ability
    saves       would this ability stop a death?
    survives    this player "dies" but lives on (the Zombuul)
    redirect    a Demon's attack on this player lands on someone else
    on_death    someone has just died
    after_night a player killed tonight still has something to do
    morning     what they learn at the start of each day
    mad         what they must not (or must) claim to be today, or the Storyteller might execute them
    claim, confide  what a player says or does in public, or tells the Storyteller, on any turn
    on_nomination, votes_with, on_execution, after_execution, day_end    the rest of the day
    passive     who is drunk or poisoned simply because this player is alive
    begin       they have just got this ability, mid-game
    disguise    what they are told they are instead, if that is not the truth
    known_to    what this player's ability lets another player know from the start
    aftermath   the day's execution is over
    holds_victory   this team can't win yet

`p` is always the player whose card it is. Moments that belong to an ability check that it works; `question`,
`act` and `inform` are also called for players who only believe they have it, so that they are asked too.
"""
from __future__ import annotations
from dataclasses import dataclass, field

from ..state import ROLES


@dataclass
class Ask:
    """A night question. `text` ends up after 'Night 3 — Monk: '."""
    text: str
    n: int = 1                  # how many players to choose
    options: list | None = None  # legal choices (default: everyone)
    optional: bool = False      # may be declined
    characters: list = field(default_factory=list)  # legal characters to name, when one is asked for


class Role:
    name = ''
    own_slot = False            # wakes in its own place in the night, not its apparent character's (the Lunatic)
    save_order = 0              # when several abilities could stop a death, the lowest goes first
    slot = None                 # whose place in the night it shares, for abilities that are not a character's own
    last_words = None           # what a newly dead player may publicly claim to do, for characters with such a power
    must_choose = False         # and whether the real one has to

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        for name in ([cls.name] if isinstance(cls.name, str) else cls.name):
            if name:
                ROLES[name] = cls()
                ROLES[name].name = name

    # before the game
    def setup(self, game, p): pass
    def intro(self, game, p, reader): return self.known_to(game, p, reader)  # lines added to `reader`'s introduction
    def known_to(self, game, p, reader): return []
    def disguise(self, game, p): pass
    def lent(self, game): return self.name  # the ability to lend someone who is to have this character's

    def begin(self, game, p): pass  # p has just got this ability, mid-game

    # night
    def nightfall(self, game, p): pass
    def question(self, game, p, n): return None
    async def act(self, game, p, targets, character, n): pass
    def inform(self, game, p, n): pass
    def tell(self, value, target): raise NotImplementedError(self.name)  # the words for what `inform` learned
    async def before(self, game, p, n): pass
    async def stir(self, game, p, n): pass
    async def after_night(self, game, p, n): pass

    # things that happen to anyone
    def passive(self, g, p): return ()  # [('drunk' or 'poisoned', name)] for as long as p is alive and sober
    def chosen(self, game, p, by): pass
    def saves(self, game, p, victim, cause, spend): return False
    def survives(self, game, p, cause): return False
    def redirect(self, game, p, by): return p
    def on_death(self, game, p, victim, cause, before): pass

    # day
    def morning(self, game, p, n): pass
    def mad(self, game, p): return None
    async def confide(self, game, speaker, act): pass
    def on_nomination(self, game, p, nominator, nominee): return False
    def votes_with(self, game, p): return None
    def on_execution(self, game, p): return None
    def after_execution(self, game, p, executed): pass
    async def aftermath(self, game, p): pass
    def day_end(self, game, p): pass
    def on_last_words(self, game, p, target): pass
    async def claim(self, game, speaker, act): pass

    def holds_victory(self, g, p, winner): return False


from . import bmr, more, sv, tb  # noqa: E402

CARDS = (tb, bmr, sv, more)  # importing them registers their cards
BLUFFS = {'tb': tb.tb_bluffs, 'bmr': bmr.bluffs, 'sv': bmr.bluffs, 'ecp': tb.tb_bluffs, 'cat': bmr.bluffs,
          'ext': bmr.bluffs}  # how each script picks the Demon's three bluffs
