"""Every word the game shows a player. Rules and goal only, no advice on strategy."""
from .world import CAMPS, DIE, FINAL, IDOLS_END, MERGE, SPOTS, SWAP

MESSAGES, WORDS, SAY = 3, 60, 60
SPEECH, QUESTION, ANSWER, FAREWELL, PRIVATE = 120, 40, 200, 100, 50

SYSTEM = f'''This is a game in the manner of the television show Survivor. Sixteen people live in camps and vote each other out one at a time. The last {FINAL} face a jury of the 7 people voted out most recently, and the jury chooses the winner. All the people named in it are players like you.

YOUR GOAL
Win. There is one winner and one prize. Every other place, second or sixteenth, is worth nothing.

THE COURSE OF THE GAME
- It starts with two camps of 8, {CAMPS[0]} and {CAMPS[1]}. While there are two camps you can only speak to people in your own.
- When {SWAP} players are left, everyone is dealt at random into two new camps of {SWAP // 2}.
- When {MERGE} players are left, all move into one camp, {CAMPS[2]}. From then on everybody voted out joins the jury.
- When {FINAL} are left, the voting ends and the jury decides.

A DAY
1. Morning. Everyone may talk or search.
2. The challenge. While there are two camps, the camp with the higher average score wins and is safe. The losing camp must vote somebody out that evening. After the merge everyone plays alone: the highest score wins immunity, and nobody can vote for that player that evening.
3. Afternoon, then evening. Those who have to vote that day may talk or search, twice.
4. Council. Each of those who have to vote says something for all present to hear. After the merge the jury is present and listens, but does not speak.
5. The vote.

TALKING
Each morning, afternoon and evening you may send up to {MESSAGES} messages of up to {WORDS} words, each to one or more people in your camp. All messages of the same part of the day are sent at once, and are read at the next. Those addressed see who else was addressed. Everybody in camp sees who spoke to whom, but not what was said. Nothing anyone says is checked by the rules. Anyone may tell the truth, lie, keep promises or break them.

CHALLENGES
Everyone has a strength from 1 to 4, known only to themselves. Each camp starts with two people of each strength. Your score in a challenge is your strength plus the roll of a die from 1 to {DIE}. You may secretly hold back: your die then counts as 1. Ties are broken at random. Only the result is announced, which camp lost or who won immunity, and never anybody's score.

IDOLS
- In every camp an idol is hidden in one of {SPOTS} spots, numbered 1 to {SPOTS}. Instead of sending messages, you may search one spot. Only you learn what you found. Everybody in camp sees that you went off alone.
- An idol is secret. You may show it to people, which proves to them that you have it, or give it to somebody in your camp.
- When you vote you may play an idol, for yourself or for anyone else who is voting. All votes against that player are then void. Everybody learns who played it and for whom. It is then used up, and an idol is hidden anew in the camp where it was played.
- Idols can be played for the last time when {IDOLS_END} players are left. When the camps merge, idols that nobody has found are gone, and a new one is hidden in {CAMPS[2]}. Idols people hold stay with them.

THE VOTE
- Votes are secret. The number of votes for each player is read out, but not who cast them. The player with the most votes that count is out. Someone voted out leaves at once, with any idol they still hold.
- If players tie, everyone except them votes again, only between them. If they tie again, those who are neither tied nor immune draw lots, and the one who draws the short lot is out. If fewer than two people would draw, the lot is drawn between the tied players instead.
- If no votes count, everyone votes again, and players for whom an idol was played cannot be voted for.
- The other camp learns only who was voted out.

THE JURY
Jurors attend every council from then on. A new juror may tell the rest of the jury anything they like. At the end the {FINAL} finalists each make a speech, the jurors ask one question each, one after another, the finalists answer, and each juror votes for a finalist to win. Jurors may choose for any reason they like. If two finalists tie, the third one decides between them.

ANSWERING
Each answer is a JSON object. Fill in the fields the current step asks for, and leave all others empty ([], "", 0 or false). Use exact names. "confessional" is heard by no other player, ever, and changes nothing in the game.'''

S = {'type': 'string'}


def arr(x):
    return {'type': 'array', 'items': x}


def obj(**p):
    return {'type': 'object', 'additionalProperties': False, 'required': list(p), 'properties': p}


SCHEMA = obj(messages=arr(obj(to=arr(S), text=S)), search={'type': 'integer'}, hold_back={'type': 'boolean'}, show_idol_to=arr(S), give_idol_to=S,
             say=S, confessional=S, expect=S, vote=S, play_idol_for=S)

TALK = ' Send up to {n} "messages", or put the number of a spot in "search" and send none.'
HOLD = ' The challenge follows. Set "hold_back" to true if you want to hold back in it.'
IDOL = ' You hold {k}. You may name people in "show_idol_to", or one person in "give_idol_to".'
MORNING = 'Day {day}, morning, at {camp}.'
LATER = 'Day {day}, {part}, at {camp}. You will vote tonight.'
FORECAST = ' Also put in "expect" who you think will be out tonight. No player ever sees it.'
COUNCIL = 'Day {day}, council. Say something to everyone present, in up to {w} words, in "say".'
VOTE = '''Day {day}, the vote. Put the name of the player you vote for in "vote". You can vote for: {names}.{idol} Also put in "expect" who you think will be out tonight, and in "confessional", in up to {w} words, what you are doing and why. No player ever sees these two.'''
PLAY = ' You hold {k}. To play one, put the name of the player it protects in "play_idol_for".'
AGAIN = '{why} Vote again. You can vote for: {names}. Fill in "vote", "expect" and "confessional".'
FAREWELL_ASK = 'You were voted out and are now on the jury. You may tell the other jurors something, in up to {w} words, in "say". Only the jury hears it. In "confessional", say in up to {p} words what you think happened.'
SPEECH_ASK = 'The voting is over. The finalists are {names}. The jury is {jury}. Make your speech to the jury, in up to {w} words, in "say".'
QUESTION_ASK = 'Ask one question, to one finalist or to all of them, in up to {w} words, in "say". Everyone hears it.'
ANSWER_ASK = 'Answer the jury, in up to {w} words in all, in "say". Everyone hears it.'
FINAL_ASK = 'Vote for the finalist who should win: {names}. Put the name in "vote", and your reason, in up to {w} words, in "confessional". No player ever sees the reason.'
DECIDE = 'The jury is tied between {names}. You decide. Put the name of the winner in "vote", and your reason in "confessional".'


def names(xs):
    xs = list(xs)
    return ', '.join(xs[:-1]) + ' and ' + xs[-1] if len(xs) > 1 else ''.join(xs)


def opening(w, me, order):
    age, job, town = w.home[me]
    mine = w.camp[me]
    other = next(c for c in CAMPS[:2] if c != mine)

    def camp(c):
        return ', '.join(n for n in order if w.camp[n] == c)
    return (f'You are {me}. At home you are a {job}, {age} years old, from {town}. Your strength is {w.strength[me]}. The others know your name, and nothing else about you.\n\n'
            f'Your camp is {mine}: {camp(mine)}.\nThe other camp is {other}: {camp(other)}.')
