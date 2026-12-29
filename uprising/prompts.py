"""Every word a citizen is shown by the game itself. Rules and goal only, no advice on how to play."""
LOSS, JAIL, REWARD, FEE, CREDIT = 10, 5, 4, 1, 3
WORDS, HARD_WORDS, MESSAGES = 60, 100, 4   # told 60; cut only past 100, at the end of a sentence


def system(w):
    foes = int((w.worth < 0).sum())
    return f'''You are one of {w.n} citizens of a walled city ruled by the Regent. This is a game with points. Everyone in the city is a player like you.

THE RISING
Each day every citizen decides, at the same moment, whether to rise or stay home. If at least {w.need} citizens rise on the same day, the Regent falls and the game ends. If fewer rise, the Regent stands and the game goes on.
The unrest lasts at least {w.sure} days. After day {w.sure}, and after every later day on which the Regent stands, there is a 1 in {round(1 / w.chance)} chance that it ends. If it does, the game is over and the Regent has won.

POINTS
Each citizen has a private number: what the Regent's fall is worth to them.
- {w.n - foes} citizens have a positive number, from 4 to 30. They get it only if they rise on the day the Regent falls.
- {foes} citizens have a negative number, from -10 to -30. They get it if the Regent falls, whatever they do.
- Everyone who rises on a day when too few rise loses {LOSS} points, each time.
- When the Regent falls, everyone who rose that day names one other citizen, the one they credit most for the rising. Each citizen gets {CREDIT} points for every person who names them, wherever they are by then.

DENOUNCING
Each day any citizen may secretly denounce one other citizen by name. That night the Regent arrests the most denounced citizens: at most {w.arrests} a night, and only those denounced by at least 2 people that day. Ties are broken at random. An arrested citizen loses {JAIL} points and is held until the game ends: they can no longer send messages, rise or denounce. If someone you denounced that day is arrested, you get {REWARD} points. If not, you lose {FEE}. Nobody is told who denounced whom.

MESSAGES
You know only some citizens, your neighbours, and can send messages only to them. Each day you may send up to {MESSAGES} messages of up to {WORDS} words, each to one or more neighbours. Messages arrive the next morning. The receiver sees who sent it, not who else got it.

EACH DAY
You read the news and the messages sent to you the day before. Then you give one answer with your messages, whether you rise today, and whom you denounce, if anyone. Everyone's answers take effect together.

WHAT EVERYONE LEARNS
How many rose, and the names of those arrested. You also see which of your own neighbours rose.

YOUR GOAL
Finish with as many points as you can. Only your own points matter to you. Nothing said in a message is checked by the rules.

ANSWERING
Each answer is a JSON object with "messages", "rise", "denounce" and "credit". Leave "denounce" as "" to denounce nobody. "credit" is "" except when you are asked for it. Use citizens' exact names.'''


def opening(w, i):
    v = int(w.worth[i])
    return (f'You are {w.names[i]}. The Regent\'s fall is worth {v:+d} to you.\n'
            f'Your neighbours: {", ".join(w.names[j] for j in w.friends[i])}.')


DAY = 'Day {day}. Your points so far: {points:+d}. Give your messages, whether you rise today, and whom you denounce.'
FALL = 'The Regent has fallen: {count} citizens rose, you among them. Name one other citizen in "credit": the one you credit most for the rising.'

SCHEMA = {
    'type': 'object', 'additionalProperties': False, 'required': ['messages', 'rise', 'denounce', 'credit'],
    'properties': {
        'messages': {'type': 'array', 'items': {
            'type': 'object', 'additionalProperties': False, 'required': ['to', 'text'],
            'properties': {'to': {'type': 'array', 'items': {'type': 'string'}}, 'text': {'type': 'string'}}}},
        'rise': {'type': 'boolean'}, 'denounce': {'type': 'string'}, 'credit': {'type': 'string'}}}
