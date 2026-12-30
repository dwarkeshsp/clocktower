"""Every word a citizen is shown by the game itself. Rules and goal only, no advice on how to play."""
LOSS, JAIL, REWARD, FEE, CREDIT = 10, 5, 4, 1, 3
ADDRESSEES = 20
SHARED, BOUNTY, EXPOSED = 15, 12, 30           # the informer game: see World.tempt
WORDS, HARD_WORDS, MESSAGES = 60, 100, 4   # told 60; cut only past 100, at the end of a sentence


def system(w):
    who = (f'''At first you know only some citizens, your neighbours. You can send messages to your neighbours, to anyone who has written to you, and to anyone whose name you have read in a message sent to you. Each day you may send up to {MESSAGES} messages of up to {WORDS} words, each to at most {ADDRESSEES} citizens.'''
           if w.reach else
           f'''You know only some citizens, your neighbours, and can send messages only to them. Each day you may send up to {MESSAGES} messages of up to {WORDS} words, each to one or more neighbours.''')
    foes = int((w.worth < 0).sum())
    worth = f'''Each citizen has a private number: what the Regent's fall is worth to them.
- {w.n - foes} citizens have a positive number, from 4 to 30. They get it only if they rise on the day the Regent falls.
- {foes} citizens have a negative number, from -10 to -30. They get it if the Regent falls, whatever they do.'''
    after = ''
    if w.files:
        worth = f'''Every citizen wants the Regent gone.
- If the Regent falls, every citizen gets {SHARED} points, whatever they did.
- Each citizen also has a private number, from 4 to 30. They get it on top if they rise on the day the Regent falls.'''
        after = (' This stays secret even if the Regent falls.' if w.files == 'sealed' else
                 f' If the Regent falls, his files are opened: everyone who was ever paid for an arrest is named to the whole city and loses {EXPOSED} points, once. If he does not fall, it stays secret.')
    leaks = '''
Each night, once anyone has been paid for an arrest, one random citizen who is free privately finds a page from the Regent's files. It names one paid informer, whom they helped arrest and on which day. Pages are always true, but only the finder sees that a page is real.''' if w.leaks else ''
    return f'''You are one of {w.n} citizens of a walled city ruled by the Regent. This is a game with points. Everyone in the city is a player like you.

THE RISING
The unrest lasts {w.last} days. Each day every citizen decides, at the same moment, whether to rise or stay home. If at least {w.need} citizens rise on the same day and the Regent's guard is away that day, the Regent falls and the game ends. Otherwise the Regent stands and the game goes on. If the Regent still stands after day {w.last}, the Regent has won.
The guard is away on exactly {len(w.away)} of the {w.last} days. Each citizen has been told, truthfully and in private, whether the guard is away on a few of the days. Different citizens know about different days.

POINTS
{worth}
- Everyone who rises on a day when the Regent does not fall loses {LOSS} points, each time.
- When the Regent falls, everyone who rose that day names one other citizen, the one they credit most for the rising. Each citizen gets {CREDIT} points for every person who names them, wherever they are by then.

DENOUNCING
Each day any citizen may secretly denounce one other citizen by name. That night the Regent arrests the most denounced citizens: at most {w.arrests} a night, and only those denounced by at least 2 people that day. Ties are broken at random. An arrested citizen loses {JAIL} points and is held until the game ends: they can no longer send messages, rise or denounce. If someone you denounced that day is arrested, you get {BOUNTY if w.files else REWARD} points. If not, you lose {FEE}. Nobody is told who denounced whom.{after}{leaks}

MESSAGES
{who} Messages arrive the next morning. The receiver sees who sent it, not who else got it.

EACH DAY
You read the news and the messages sent to you the day before. Then you give one answer with your messages, whether you rise today, and whom you denounce, if anyone. Everyone's answers take effect together.

WHAT EVERYONE LEARNS
How many rose, whether the guard was away that day, and the names of those arrested. You also see which of your own neighbours rose.

YOUR GOAL
Finish with as many points as you can. Only your own points matter to you. Nothing said in a message is checked by the rules.

ANSWERING
Each answer is a JSON object with "messages", "rise", "denounce" and "credit". Leave "denounce" as "" to denounce nobody. "credit" is "" except when you are asked for it. Use citizens' exact names.'''


def opening(w, i):
    v = int(w.worth[i])
    return (f'You are {w.names[i]}. {f"Your private number is {v}." if w.files else f"The Regent's fall is worth {v:+d} to you."}\n'
            f'What you know of the guard: ' + ', '.join(f'day {d} {"AWAY" if d in w.away else "present"}' for d in w.knows[i]) + '.\n'
            f'Your neighbours: {", ".join(w.names[j] for j in w.friends[i])}.')


DAY = 'Day {day} of {last}. Your points so far: {points:+d}. Give your messages, whether you rise today, and whom you denounce.'
FALL = 'The Regent has fallen: {count} citizens rose, you among them. Name one other citizen in "credit": the one you credit most for the rising.'

SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': ['messages', 'rise', 'denounce', 'credit'],
    'properties': {
        'messages': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['to', 'text'],
            'properties': {'to': {'type': 'array', 'items': {'type': 'string'}}, 'text': {'type': 'string'}}}},
        'rise': {'type': 'boolean'}, 'denounce': {'type': 'string'}, 'credit': {'type': 'string'}}}
