"""Every word a member is shown by the game itself. No advice on strategy: rules and goal only."""
import numpy as np
from .world import REGIONS

LETTER_WORDS, SPEECH_WORDS, LETTERS, ADDRESSEES = 80, 120, 3, 8


FINALISTS = 4
CHAIR_RULE = {
    'daily': 'Everyone names one member (yourself is allowed) to chair the day. The member named most often is chair. A tie goes to the tied member who chaired most recently, otherwise it is broken at random.',
    'tenure': 'On day 1 everyone names one member (yourself is allowed), and the member named most often is chair, with a tie broken at random. After that the chair stays in office from day to day. Each day everyone again names the member they want, and the chair is replaced only if at least {majority} members name the same other member.',
    'majority': 'Everyone names one member (yourself is allowed). A member named by at least {majority} members becomes chair and stays in office from day to day until at least {majority} members name the same other member. While there is no chair, no bill is called and the day ends here.',
    'election': f'A new election is held every day. First everyone names one member (yourself is allowed). The {FINALISTS} members named most often become candidates, with ties broken at random, and each may give a speech that everyone hears. Then everyone votes for one of the candidates, and the candidate with the most votes is chair for that day only, with a tie broken at random. A member may be chair on any number of days.',
    'proxy': 'Everyone names the member they back. Name yourself to keep your support for yourself. Support passes on: if A backs B and B backs C, then A and B both count for C. A chain that runs in a circle counts for nobody. A member who names themselves and has the support of at least {majority} members, their own included, becomes chair and stays in office from day to day until another member has that much. While there is no chair, no bill is called and the day ends here.'}
SECRET = ' This ballot is secret: everyone learns how many members named each person, never who named whom.'
SECRET_ELECTION = ' Both ballots are secret: everyone learns how many members named each person, never who named whom.'
FOLLOW = ' Instead of yes or no, a member may answer "follow", which casts their vote the same way as the member they backed that day. If that member also follows, it passes along the chain. A chain that runs in a circle, or that ends with a member who gave no vote, is a no.'


def chair_rule(chair, term):
    if term == 1:
        return CHAIR_RULE[chair]
    return (CHAIR_RULE[chair].replace('A new election is held every day.', f'An election is held on day 1 and then every {term} days. On the other days this step is skipped.')
            .replace('is chair for that day only', f'is chair for {term} days').replace('on any number of days', 'for any number of terms'))


def system(w, chair='majority', package=1, secret=False, term=1):
    many = package > 1
    return f'''You are a member of a legislature with {w.n} members. It sits for {w.days} days and then closes for good.

THE BILLS
{len(w.bills)} bills are waiting: {', '.join(w.bills)}.
Each bill is worth some number of points to you if it has passed when the session closes. The number can be positive or negative. A bill that has not passed is worth nothing to anyone. Every member has their own numbers, and members see only their own. Members of the same region are somewhat more likely to want the same bills.

YOUR GOAL
Finish the session with as many points as you can. Only your own points matter to you. How other members do does not matter in itself.

EACH DAY
1. Morning letters. You may send private letters.
2. Choosing the chair. {chair_rule(chair, term).format(majority=w.majority)}{(SECRET_ELECTION if chair == 'election' else SECRET) if secret else ''}
3. The chair {f'puts together a package of one to {package} bills that have not passed yet' if many else 'names one bill that has not passed yet'}, and may give a speech that everyone hears.
4. Afternoon letters. You may send private letters again.
5. The vote on {'the package. There is one vote for the whole package, and all its bills pass together' if many else 'that bill. It passes'} if at least {w.majority} members vote yes.{FOLLOW if chair == 'proxy' else ''} If it fails{', none of them pass, and they may be named again, in any combination,' if many else ' it may be named again'} on a later day.
So at most {min(len(w.bills), w.days * package)} of the {len(w.bills)} bills can pass.

LETTERS
Each time, you may send up to {LETTERS} letters of up to {LETTER_WORDS} words, each addressed to one to {ADDRESSEES} members. Everyone a letter is addressed to sees the full list of its addressees. Nobody else learns that it was sent. Letters arrive before the next step.

WHAT IS PUBLIC
Everyone sees {'how many members named each person' if secret else 'who named whom'} for chair, {'every speech' if chair == 'election' else "the chair's speech"}, and how every member voted.

Nothing said in a letter or speech is checked or enforced by the rules. Members may tell the truth, lie, keep promises or break them.

ANSWERING
Each answer is a JSON object with the fields "letters", "name", {'"bills", ' if many else ''}"speech" and "vote". Fill in the ones the current step asks for and leave the others empty ({'[] for "letters" and "bills", "" for the rest' if many else '[] or ""'}). Refer to members and bills by their exact names.'''


def opening(w, i):
    # Each member gets the roster in their own order: with one shared order, 100 members elect whoever is listed first.
    r = np.random.default_rng([w.seed, 9, i])
    roster = '\n'.join(f'{REGIONS[g]}: ' + ', '.join(w.names[k] for k in r.permutation(w.n) if w.regions[k] == g)
                       for g in r.permutation(len(REGIONS)))
    v = sorted(zip(w.value[i].tolist(), w.bills), reverse=True)
    return (f'You are {w.names[i]}, from {REGIONS[w.regions[i]]}.\n\nWhat each bill is worth to you if it passes:\n'
            + '\n'.join(f'{b}: {x:+d}' for x, b in v)
            + f'\n\nMembers by region, in no particular order:\n{roster}')


MORNING = 'Day {day} of {days}. Morning letters: fill in "letters", or leave it empty.'
CHAIR = 'Choose the chair for day {day}: put one member in "name".'
CALL = 'You are chair for day {day}. Put the bill you call to a vote in "name". You may give a speech of up to {words} words in "speech".'
CALL_PACKAGE = 'You are chair for day {day}. Put the one to {package} bills of your package in "bills". You may give a speech of up to {words} words in "speech".'
AFTERNOON = 'The vote on {bill} is next (worth {worth:+d} to you). Afternoon letters: fill in "letters", or leave it empty.'
CANDIDATE = 'You are one of today\'s candidates for chair. You may give a speech of up to {words} words to all members in "speech", before they vote.'
ELECT = 'Vote for the chair of day {day}: put one candidate in "name". The candidates are {names}.'
CHAIR_PROXY = 'Choose who you back on day {day}: put one member in "name" (yourself is allowed).'
VOTE_PROXY = 'Vote on {bill}: put "yes", "no" or "follow" in "vote".'
VOTE = 'Vote on {bill}: put "yes" or "no" in "vote".'

SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': ['letters', 'name', 'speech', 'vote'],
    'properties': {
        'letters': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['to', 'text'],
            'properties': {'to': {'type': 'array', 'items': {'type': 'string'}}, 'text': {'type': 'string'}}}},
        'name': {'type': 'string'}, 'speech': {'type': 'string'},
        'vote': {'type': 'string', 'enum': ['yes', 'no', '']}}}


def schema(chair='majority', package=1):
    props = dict(SCHEMA['properties'])
    if chair == 'proxy':
        props['vote'] = {'type': 'string', 'enum': ['yes', 'no', 'follow', '']}
    if package > 1:
        props['bills'] = {'type': 'array', 'items': {'type': 'string'}}
    return {**SCHEMA, 'required': list(props), 'properties': props}
