"""How long everything takes: the one table of rounds, remarks and words."""
from __future__ import annotations
import math
import re


PACE = {
    'private_rounds': (4, 3, 2, 2, 1),  # rounds of private conversations on day 1, 2, 3, 4, and every day after that
    # remarks in an open conversation, per player at the table: the first time, the second, and so on (the last figure stands for the rest)
    'town_square': (1.5, 1, 0.75, 0.75, 0.5),  # on day 1, 2, ...
    'before_vote': (0.5, 0.25),  # for the day's first nomination, and every one after it
    'after_vote': (0.2,),
    'countdown': (1,),      # the Boomdandy's
    'same_two': 4,          # remarks in a row between the same two people, before someone else gets in
}
# What players are told to stay under in one turn. Nobody counts words exactly, so they are stopped only `GRACE` times later.
WORDS = {'beat': 120, 'whisper': 120, 'nominate': 120, 'defense': 160, 'comment': 120, 'vote': 50}
GRACE = 1.5


def private_rounds(day, first=PACE['private_rounds'][0]):
    """Rounds of private conversations on this day, each day a little shorter than the last, as Storytellers usually advise.
    `first`, for day 1, moves every day by as much."""
    rounds = PACE['private_rounds']
    return max(1, rounds[min(day, len(rounds)) - 1] + first - rounds[0])


def remarks(what, players, nth=1, each=1):
    """How many remarks the nth such open conversation lasts."""
    return math.ceil(players * PACE[what][min(nth, len(PACE[what])) - 1] * each)


# Every seat's text reaches the others in one typography, so a model's style (curly quotes, dash and
# hyphen variants, bullets, arrows, emoji, markdown) can't mark which team a seat is on when the two
# teams are different models.
TYPOGRAPHY = str.maketrans({'\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u2014': ' - ',
                            '\u2013': ' - ', '\u2026': '...', '\u2010': '-', '\u2011': '-', '\u2012': '-',
                            '\u2212': '-', '\u00a0': ' ', '\u202f': ' ', '\u2022': '-', '\u00b7': '-', '\u25e6': '-',
                            '\u2023': '-', '\u2192': '->', '\u2190': '<-', '\u21d2': '=>', '\u2194': '<->',
                            '*': None, '`': None, '#': None})
EMOJI = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]')


def plain(text):
    return ' '.join(EMOJI.sub('', (text or '').translate(TYPOGRAPHY)).split())


def clip(text, words):
    """What is heard of a turn meant to stay under `words`: one that runs far over ends with its last whole sentence."""
    text = plain(text)
    w = text.split(' ')
    if len(w) <= words * GRACE:
        return text
    heard = ' '.join(w[:int(words * GRACE)])
    whole = re.match(r'.*[.?!]["\')]*(?= |$)', heard)
    return whole[0] if whole else heard + '...'  # the same for every model
