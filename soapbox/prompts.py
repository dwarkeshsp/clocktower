"""Every word a member is shown by the game itself. Rules and goal only, no advice on strategy."""
from .world import LIMIT, REGIONS

SPEECH_WORDS, LETTER_WORDS, LETTERS, ADDRESSEES = 120, 60, 2, 4
PRIZE, BACKER = 100, 10


def system(w):
    roster = '\n'.join(f'{r}: ' + ', '.join(n for n, g in zip(w.names, w.regions) if REGIONS[g] == r) for r in REGIONS)
    witnesses = round(sum(map(len, w.knows)) / (len(w.plans) * len(REGIONS)))
    return f'''You are a member of an assembly of {w.n}. It has {w.days} days to adopt one of {len(w.plans)} plans.

THE PLANS
{chr(10).join(f'{p}: sponsored by {w.names[s]} of the {REGIONS[w.regions[s]]}' for p, s in zip(w.plans, w.sponsor))}

WHAT A PLAN DOES
If a plan is adopted, it is worth some number of points to every member of the Coast, another number to every member of the Valley, and so on for each of the {len(REGIONS)} regions. Each number is a whole number from -{LIMIT} to +{LIMIT}. They are fixed before the first day and are never announced.
Every member knows a few of these numbers for certain, dealt at random over all plans and regions, so they may not concern the member's own region. Each number is known to about {witnesses} members. A sponsor knows all {len(REGIONS)} numbers of their own plan.

POINTS
On the last day every member backs one plan or none. A plan is adopted if at least {w.majority} members back it. If no plan reaches {w.majority}, nothing is adopted and everyone gets 0.
If a plan is adopted:
- every member gets what it is worth to their region, whether they backed it or not;
- every member who backed it on the last day gets {BACKER} more;
- its sponsor gets {PRIZE} more.

YOUR GOAL
Finish with as many points as you can. Only your own points matter to you. How others do does not matter in itself.

EACH DAY
1. Each sponsor may give a speech of up to {SPEECH_WORDS} words, which everyone hears. Sponsors write their speeches at the same time.
2. Every member, sponsors included, names the plan they back today, or none. On days 1 to {w.days - 1} this binds nobody, and everyone sees who backed what. On day {w.days} it is final.
   At the same time, on days 1 to {w.days - 1}, every member may send up to {LETTERS} private letters of up to {LETTER_WORDS} words, each addressed to one to {ADDRESSEES} members. Everyone a letter is addressed to sees the full list of its addressees. Nobody else learns that it was sent. Letters arrive before the next day's speeches.

Nothing said in a speech or letter is checked by the rules. Members may tell the truth, lie, keep promises or break them.

MEMBERS BY REGION
{roster}

ANSWERING
Each answer is a JSON object with the fields "speech", "back" and "letters". Fill in the ones the current step asks for and leave the others empty ("" or []). Refer to members and plans by their exact names.'''


def opening(w, i):
    who = f'You are {w.names[i]}, of the {REGIONS[w.regions[i]]}.'
    if i in w.sponsor:
        who += f' You sponsor {w.plans[w.sponsor.index(i)]}.'
    return who + '\n\nNumbers you know for certain:\n' + '\n'.join(
        f'{w.plans[q]} is worth {w.table[q, g]:+d} to each member of the {REGIONS[g]}' for q, g in w.knows[i])


SPEAK = 'Day {day} of {days}. You may give a speech of up to {words} words: fill in "speech", or leave it empty.'
BACK = 'Day {day} of {days}. Put the plan you back today in "back" ("" for none). You may send letters: fill in "letters", or leave it empty.'
FINAL = 'Day {day} of {days}, the final decision. Put the plan you back in "back" ("" for none).'

SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': ['speech', 'back', 'letters'],
    'properties': {
        'speech': {'type': 'string'}, 'back': {'type': 'string'},
        'letters': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['to', 'text'],
            'properties': {'to': {'type': 'array', 'items': {'type': 'string'}}, 'text': {'type': 'string'}}}}}}
