"""What is heard of a turn: one typography for every model, and a limit on length that is the same for all."""
import re

GRACE = 1.5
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
