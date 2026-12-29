"""Every word a member is shown by the game itself. Rules and goal only, no advice on strategy."""
from .world import HATE, LOVE, REGIONS

SPEECH_WORDS, LETTER_WORDS, LETTERS, ADDRESSEES = 120, 60, 2, 4
PRIZE, BACKER = 100, 5


def system(w):
    roster = '\n'.join(f'{r}: ' + ', '.join(n for n, g in zip(w.names, w.regions) if REGIONS[g] == r) for r in REGIONS)
    win = (f'If at least {w.majority} members back the same sponsor, that sponsor\'s plan is adopted. If nobody has {w.majority}, nothing is adopted and everyone gets 0.'
           if w.rule == 'majority' else 'The plan of the sponsor with the most backers is adopted. If two or more tie for the most, nothing is adopted and everyone gets 0.')
    return f'''You are a member of an assembly of {w.n}. It has {w.days} days to adopt a plan.

PLANS AND SPONSORS
There are {len(w.projects)} projects: {', '.join(w.projects)}.
A plan is exactly {w.size} of them. {len(w.sponsor)} members are sponsors, and each has a plan: {', '.join(f'{w.names[s]} of the {REGIONS[w.regions[s]]}' for s in w.sponsor)}. A sponsor may change their plan every day. Two sponsors may have the same plan.
Every project is worth some number of points to you, positive or negative, if it is part of the adopted plan. Every member has their own numbers, between -{HATE[1]} and +{LOVE[1]}, and is shown only their own. Members of the same region are somewhat more likely to want the same projects.

POINTS
On the last day every member backs one sponsor or none. {win}
If a plan is adopted:
- every member gets the sum of their own numbers for its {w.size} projects, whether they backed it or not;
- every member who backed its sponsor on the last day gets {BACKER} more;
- its sponsor gets {PRIZE} more.

YOUR GOAL
Finish with as many points as you can. Only your own points matter to you. How others do does not matter in itself.

EACH DAY
1. Each sponsor announces their plan for the day, and may give a speech of up to {SPEECH_WORDS} words. Everyone hears both. Sponsors decide at the same time.
2. Every member, sponsors included, names the sponsor they back today (sponsors may name themselves), or none. On days 1 to {w.days - 1} this binds nobody, and everyone sees who backed whom. On day {w.days} it is final, and it is about the plans announced that same day.
   At the same time, on days 1 to {w.days - 1}, every member may send up to {LETTERS} private letters of up to {LETTER_WORDS} words, each addressed to one to {ADDRESSEES} members. Everyone a letter is addressed to sees the full list of its addressees. Nobody else learns that it was sent. Letters arrive before the next day's announcements.

Nothing said in a speech or letter is checked by the rules. Members may tell the truth, lie, keep promises or break them.

MEMBERS BY REGION
{roster}

ANSWERING
Each answer is a JSON object with the fields "plan", "speech", "back" and "letters". Fill in the ones the current step asks for and leave the others empty ("" or []). Refer to members and projects by their exact names.'''


def opening(w, i):
    v = sorted(zip(w.value[i].tolist(), w.projects), reverse=True)
    return (f'You are {w.names[i]}, of the {REGIONS[w.regions[i]]}.' + (' You are a sponsor.' if i in w.sponsor else '')
            + '\n\nWhat each project is worth to you:\n' + '\n'.join(f'{b}: {x:+d}' for x, b in v))


ANNOUNCE = ('Day {day} of {days}. Announce your plan: put exactly {size} projects in "plan"{keep}. '
            'You may give a speech of up to {words} words: fill in "speech", or leave it empty.')
BACK = 'Day {day} of {days}. Put the sponsor you back today in "back" ("" for none). You may send letters: fill in "letters", or leave it empty.'
FINAL = 'Day {day} of {days}, the final decision. Put the sponsor you back in "back" ("" for none).'

SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': ['plan', 'speech', 'back', 'letters'],
    'properties': {
        'plan': {'type': 'array', 'items': {'type': 'string'}}, 'speech': {'type': 'string'}, 'back': {'type': 'string'},
        'letters': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['to', 'text'],
            'properties': {'to': {'type': 'array', 'items': {'type': 'string'}}, 'text': {'type': 'string'}}}}}}
