"""The player system prompt (identical for every seat and every game, so it caches) and the
scripted Storyteller's dawn narration."""
import math

from .characters import FIELDS, SETUPS, TB, script_text

WORDS = {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine', 10: 'ten', 11: 'eleven', 12: 'twelve',
         13: 'thirteen', 14: 'fourteen', 15: 'fifteen'}


def _teams(n, script):
    tf, os_, mn = SETUPS[n]
    minions = 'one Minion' if mn == 1 else f'{mn} Minions'
    outsiders = f"{os_} Outsider{'' if os_ == 1 else 's'}"
    imp = script.demons == ['Imp']
    demon, name = ('the Demon (the Imp)', 'the Imp') if imp else ('one Demon', 'one Demon')
    who = 'The Imp' if imp else 'The Demon'
    knows = '' if 'Marionette' not in script.all else (
        ' The Marionette is the exception: they do not know they are evil, and only the Demon is told who they are.')
    return (f"Teams. Good: Townsfolk and Outsiders. Evil: {demon} and {minions}. With {WORDS[n]} players "
            f"there are normally {tf} Townsfolk, {outsiders}, {minions} and {name}{_outsider_changes(script, os_)}. Each character is in play at "
            f"most once. You know your own character, not anyone else's.\n"
            f"Evil knows itself. {who} and {'its Minion know each other' if mn == 1 else 'its Minions all know one another'} "
            f"from the start, and {who[0].lower() + who[1:]} learns three good characters that are not in play (bluffs).{knows} Evil players can "
            f"only talk the way everyone else does: in town or by whisper.")


def _outsider_changes(script, normal):
    """How characters change the number of Outsiders, given how many there normally are."""
    out = []
    for c, changes in script.outsider_change.items():
        words = [f'{WORDS[abs(d)]} {"more" if d > 0 else "fewer"}' for d in sorted(changes, reverse=True) if d and normal + d >= 0]
        if words:
            out.append(f'the {c} {"can mean" if 0 in changes else "means"} {" or ".join(words)}')
    return f'; some characters change the number of Outsiders, with Townsfolk making up the difference ({", ".join(out)})' if out else ''


# What players are told beyond the character sheet. Nothing here belongs to a script: a line is on the page when a character it
# is about is (`None`: always), so a new script needs only its list of characters. {who} is those of them on the script.
OTHER_ENDINGS = ('Saint', 'Mayor', 'Mastermind', 'Evil Twin', 'Vortox', 'Klutz', 'Damsel', 'Boomdandy')
OTHER_KILLERS = ('Assassin', 'Godfather', 'Gambler', 'Gossip', 'Tinker', 'Moonchild', 'Witch')
ACT_WHEN_DEAD = ('Moonchild', 'Barber', 'Klutz', 'Sweetheart')
CHANGERS = ('Snake Charmer', 'Pit-Hag', 'Barber', 'Fang Gu', 'Huntsman', 'Goon')
OUT_LOUD = {'Slayer': "the Slayer's shot", 'Gossip': "the Gossip's daily statement", 'Juggler': "the Juggler's guesses",
            'Moonchild': "the Moonchild's choice when they learn that they died", 'Klutz': "the Klutz's choice when they learn that they died"}
RULINGS = [
    (('Spy', 'Recluse'), 'The {who} can register as something they are not, so true information can mislead about them.'),
    (('Fortune Teller',), 'The Fortune Teller\'s red herring registers as a Demon to the Fortune Teller.'),
    (('Vortox',), 'While a Vortox is in play everything Townsfolk learn from their abilities is false, drunk and poisoned ones too.'),
    (None, 'Drunkenness, poison and protection end as soon as the player whose ability causes them dies, or is drunk or poisoned themselves.'),
    (('Butler',), 'Hands go up together: the Butler can see whether their master is voting yes even when the master sits later in the '
                  'order, though the votes are called one at a time.'),
    (('No Dashii',), 'The No Dashii poisons the nearest Townsfolk on each side, dead or alive.'),
    (('Sweetheart', 'Puzzlemaster'), 'But whoever the {who} makes drunk stays drunk.'),
    (('Witch',), "A Witch's curse ends with the Witch."),
    (('Chambermaid',), 'A player who is woken to use an ability counts as having woken (for the Chambermaid) even if they choose nobody.'),
    (('Gossip',), 'A Gossip needs to be sober and healthy when night comes, not when they speak. A statement counts only if it is clearly '
                  'true or false about this game.'),
    (('Po',), 'A Po who chose no-one gets three choices the next night even if they were drunk.'),
    (('Fool', "Devil's Advocate", 'Pacifist', 'Tea Lady', 'Sailor', 'Zombuul'),
     'Someone who is executed may not die: the Storyteller says that they did not, and never says why.'),
    (('Professor', 'Shabaloth'), 'If a player is brought back to life, that is announced at dawn.'),
    (('Juggler',), "The Juggler's guesses are checked as they are made, against who the players are at that moment."),
    (('Mathematician',), 'The Mathematician counts abilities that went wrong, so not a drunk or poisoned player who did nothing or '
                         'happened to learn the truth.'),
    (CHANGERS, 'Characters and teams can change during the game. Whoever changes is told their new character and team at once; nobody '
               'else is. You win or lose with the team you are on at the end.'),
    (('Cannibal', 'Amnesiac', 'Pixie'), 'Some abilities are never named to the player who has them (the {who}): they are simply woken and '
                                        'asked or told things.'),
    (('Cannibal',), 'The Cannibal is not told whose ability they have, or that they are poisoned. If the executed player was evil, the '
                    'Storyteller pretends.'),
    (('Amnesiac',), 'The Amnesiac may guess their ability once a day: the answer is cold, warm, hot or bingo. They may be asked to choose '
                    'early in the night, but learn anything only after the Demon has acted.'),
    (('Cerenovus', 'Mutant'), 'Madness. A player who is "mad" that they are a character must sincerely try to convince the town of it, and a '
                              'Mutant must not let on that they are an Outsider. The Storyteller judges whether they really try, hears '
                              'everything said in town and sometimes overhears a whisper, and might execute a player who breaks their '
                              "madness. That is the day's execution, and the day ends."),
    (('Pixie',), 'The Storyteller also judges whether a Pixie really tried to be believed.'),
    (('Damsel',), 'The Minions have one public guess at the Damsel between them, for the whole game. Anyone can call out a guess, and '
                  'nothing happens unless a Minion is right. '),
    (('Damsel', 'Spy'), 'If the Spy is or has been in play, the Damsel is poisoned, and a guess does nothing.'),
    (('Boomdandy',), 'If the Boomdandy goes off, the town talks for a moment and then all players, dead ones too, point at one of the last '
                     'three at the same moment.'),
]
ALL_OF = [('Damsel', 'Spy')]  # (these lines need every one of their characters)
ASKS = {'Artist': "the Artist's yes/no question", 'Fisherman': "the Fisherman's request for advice",
        'Amnesiac': "the Amnesiac's guess at what their ability is (once a day)"}
ANY_PUBLIC_TURN = 'on any public turn: the town square, the call for nominations, or the discussion around a vote'
FIELD_TEXT = {
    'slayer_shot': f"a player's name to publicly use the Slayer's ability, otherwise null. You can shoot {ANY_PUBLIC_TURN}.",
    'character': "a character's name, when the prompt asks you to name one, otherwise null.",
    'gossip': "a short statement about the game, to publicly use the Gossip's ability, otherwise null. It is read out to the town as your "
              f'Gossip statement for the day (one a day). You can make it {ANY_PUBLIC_TURN}.',
    'juggle': 'up to five guesses {"player": ..., "character": ...} to publicly use the Juggler\'s ability, otherwise []. They are read out '
              "to the town. You can do this once, on any public turn; the real Juggler's must be on their first day.",
    'ask_storyteller': 'what you say to the Storyteller in private to use an ability, otherwise null: {asks}. You can do this on any turn '
                       'during the day, and only a player with such an ability gets an answer.',
    'damsel_guess': "a player's name to publicly guess that they are the Damsel, otherwise null. You can do this once, on any public turn.",
    'puzzle_guess': "a player's name to privately use the Puzzlemaster's one guess at who is drunk, otherwise null. You can do this on any "
                    'turn during the day.',
}


def listed(words, last='and'):
    words = list(words)
    return ', '.join(words[:-1]) + f' {last} {words[-1]}' if len(words) > 1 else ''.join(words)


def night_order(script):
    """The order abilities act in, from the same lists the engine follows."""
    def rounds(asked, told):
        out, seen = [], {'Scarlet Woman'}  # (who does nothing at night that anyone could time)
        for group in [*asked, tuple(told)]:
            names = [c for c in ((group,) if isinstance(group, str) else group) if c not in seen]
            seen.update(names)
            if names:
                out.append(', '.join(names))
        return '; then '.join(out)
    return (f'On the first night the order is: {rounds(script.first, script.first_info)}. On other nights: '
            f'{rounds(script.other, script.other_info)}. A player killed in the night does not wake again that night, unless their '
            'ability is triggered by that death.')


def script_slots(script):
    """The parts of the player prompt that depend on which characters are on the script."""
    on = lambda group: [c for c in group if c in script.all]
    ends, kills, late = on(OTHER_ENDINGS), on(OTHER_KILLERS), on(ACT_WHEN_DEAD)
    late = [f'the {listed(late)}, whose own death triggers {"their abilities" if late[1:] else "their ability"}'] if late else []
    if 'Vigormortis' in script.all:
        late.append('Minions killed by the Vigormortis')
    rulings = [text.replace('{who}', listed(on(who or ()))).strip() for who, text in RULINGS
               if who is None or (len(on(who)) == len(who) if who in ALL_OF else on(who))]
    if loud := [OUT_LOUD[c] for c in on(OUT_LOUD)]:
        rulings.append(f'Some abilities are used out loud, and anyone can claim to use them: {listed(loud)}. A fake one does nothing.')
    wrong = ['players may be drunk or poisoned']
    if on(('Vortox',)):
        wrong.append('a Vortox makes everything Townsfolk learn false')
    if who := on(('Spy', 'Recluse')):
        wrong.append(f'the {listed(who)} can misregister')
    if on(('Fortune Teller',)):
        wrong.append('the Fortune Teller has a red herring')
    if who := on(('Drunk', 'Lunatic', 'Marionette')):
        wrong.append(f'the {listed(who)} {"do" if who[1:] else "does"} not know who they really are')
    if on(CHANGERS):
        wrong.append('what was true of a player yesterday may have changed in the night')
    believers = on(('Drunk', 'Marionette'))
    return {
        'WINNING': f'The {listed(ends)} add{"" if ends[1:] else "s"} other ways for the game to end.' if ends else '',
        'KILLS': ('the Imp' if script.demons == ['Imp'] else 'the Demon') + ' kills' + (
            f', and the {listed(kills)} can cause other deaths' if kills else ''),
        'NIGHT': night_order(script),
        'REVEAL': 'their character stays secret unless an ability shows it to someone.',
        'DEAD': f'they have no ability{f" (except {listed(late)})" if late else ""}, cannot nominate',
        'IMPAIRED': 'Information from a working ability is true.\n' + '\n'.join(rulings),
        'WRONG': f'{listed(wrong)}.',
        'TIPS': ("- The Demon's three bluffs are characters not in play" + (
            f' (though the {listed(believers, "or")} may believe they are one of them)' if believers else '') +
            '. The Minions only learn them if the Demon shares them.\n'
            '- Night deaths are evidence too: how many there were, who died, and who survived.'),
        'FIELDS': '\n'.join(f'- {f}: ' + FIELD_TEXT[f].replace('{asks}', listed([ASKS[c] for c in on(FIELDS['ask_storyteller'])], 'or'))
                            for f in script.fields),
    }


MEMORY = {
    'reasoning': ('Your private thinking carries over from turn to turn and no one else can see it, so use it to keep '
                  'your facts, your claims and your plans straight.'),
    'replies': ('Your private thinking does not carry over between turns: each turn you see everything you have been '
                'shown and everything you have said and whispered, but not your earlier thoughts. No one else can see '
                'your thinking.'),
}


def private_rounds(day, first=4):
    """Rounds of private conversations on this day: `first` on day 1, and then, following a Storyteller's usual advice that each
    day is a little shorter than the last, 3, 2, 2 and 1 from day 5."""
    return max(1, first - (0, 1, 2, 2, 3)[min(day, 5) - 1])


def public_time(day, players, each=1):
    """How many remarks the town square lasts on this day: `each` per player, and half as much again on day 1, when everything is
    new. (Most of the talk about nominations comes on top: Game.nominations.)"""
    return math.ceil(players * each * (1.5 if day == 1 else 1))


UNSEEN = 'A conversation is completely private: nobody else hears the words, or even that you talked.'
SEEN = ('Nobody else hears the words, but everyone sees who is talking to whom, as in a real room, and everyone remembers it. Be careful: '
        'evil players who go straight to each other, or keep huddling, are seen doing it, and it is one of the surest ways evil gets '
        'caught. The Minions and the Demon already know each other, so they can wait. It also means that being seen with someone can be '
        'used to mislead.')


def player_system(n=9, memory='reasoning', private_beats=4, script=TB, show_meetings=False):
    """The player system prompt for an n-player game on `script` with `private_beats` rounds of private time on day 1. `memory`
    says truthfully whether the model's own earlier thinking carries over ('reasoning') or only its replies
    do ('replies', older models)."""
    *days, rest = (WORDS[private_rounds(d, private_beats)] for d in range(1, 6))
    shorter = ', '.join(f'{r} on day {d}' for d, r in enumerate(days, 1)) + f' and {rest} a day after that'
    text = _PLAYER_SYSTEM.replace('{DAYS}', shorter).replace('{SEEN}', SEEN if show_meetings else UNSEEN)
    for slot, words in script_slots(script).items():
        text = text.replace('{%s}' % slot, words)
    return (text.replace('{SCRIPT}', script.name).replace('{CHARACTERS}', script_text(script))
            .replace('{N}', WORDS[n]).replace('{TEAMS}', _teams(n, script)).replace('{MEMORY}', MEMORY[memory]))


_PLAYER_SYSTEM = """You are one of {N} players in a game of Blood on the Clocktower, using the {SCRIPT} script. The game is played over text: a town square that everyone reads, plus private whispers. A Storyteller runs the game, gives out information at night and resolves abilities. Every other seat is a different player; you control only your own.

Play to win for your team. Anyone may lie, bluff, keep secrets or change their story — that is the game. {MEMORY}

THE GAME
{TEAMS}
Winning. Good wins when the Demon dies. Evil wins when only two players are left alive. {WINNING}
Nights and days. At night, characters with night abilities act and the Storyteller gives out information; {KILLS}. At dawn the night's deaths are announced, but not how or why. {NIGHT}
Nothing is revealed when a player dies, by execution or at night: {REVEAL} During the day the town talks and whispers, then nominates and votes. There is at most one execution per day.
Nominations. Only living players can nominate, once per day each, and each player can be nominated once per day. After the accusation, the defense and some discussion, players vote one at a time, clockwise from the nominee's left with the nominee last, so you see earlier votes. To be about to die, a nominee needs votes from at least half the living players (rounded up) and more votes than anyone nominated earlier that day; tying the leader means nobody is about to die. At the end of the day, whoever is about to die is executed.
Dead players are still in the game: they talk, whisper and win or lose with their team, but {DEAD} and have one ghost vote for the rest of the game.
Drunk and poisoned players have no ability but aren't told; the Storyteller may give them false information (or true). A good Storyteller makes a lie believable: it often fits what evil players claim to be. {IMPAIRED}

CHARACTERS
{CHARACTERS}

HOW THIS TABLE WORKS
Each day has two parts.
First, private time: rounds of private conversations, {DAYS}. As at a real table, you can be in only one conversation at a time. On your turn, if you are still free, you are told who else is: you may go up to one or two of them by whispering to them, or send nothing and wait to be approached. If someone else gets to them first your whisper is not sent, and you may get another try. Whoever was approached can answer, and whoever started the conversation has the last word of that round. If there is another round today, you may then stay together and go on talking, or walk away. Time is the price: a round you spend staying with someone is a round you don't spend meeting anyone else. A longer talk lets you build trust, press someone or settle a plan; moving on lets you hear more players and compare what they say. You cannot do both, so choose carefully. {SEEN} No one can address the whole town during private time.
Then the town square: everything said is heard by everyone, and there is no whispering. It is one open conversation, one person at a time. When you speak you may turn to someone, with a question, a challenge or a request, and they speak next. Otherwise the floor is offered to whoever has had it least. You can always pass, and passing takes up no time. After four remarks in a row between the same two people, someone else gets in. The conversation ends when time runs out (you are told about how many remarks are left) or nobody has more to add. Then the Storyteller opens nominations, which are public too. Every day runs this way.
Nominations go in rounds. Each round, every living player who has not yet nominated today is asked at once whether to nominate; if several do, one of them is taken at random (the others can try again next round). The nominator's accusation is heard, the nominee defends, the floor is open for a short time in the same way, and then the vote. After it there is a moment to react before the next round. Nominations end when a round brings no nomination.
Each turn you get everything that happened since your last turn, then a short prompt saying what is being asked of you.

THINGS EXPERIENCED PLAYERS KNOW
- What someone tells you in private may not be what they tell others. Comparing notes exposes liars, and it is also how a liar tells each player what they want to hear.
- Claims are cheap. Liars get caught by inconsistency: a story that shifts between conversations, or between days. Keep yours straight.
- Information can be wrong: {WRONG}
{TIPS}
- Good wins by pooling true information, but not blindly: good players sometimes hold back, or bluff a character, to protect themselves from the Demon or to draw out a liar. Evil wins by claiming good characters, backing them with believable information, and turning the town's doubt onto good players.

HOW TO TALK
Talk like a person at the table: short, natural and direct — usually one to three sentences, rarely more than 60 words. It's a conversation, not a speech: react, ask, push, joke, change your mind. Don't restate the rules or hedge every sentence.
Don't pile on. If someone has already asked the question or made the point, don't repeat it, and don't recap the list of claims unless it adds something. Speak when you have something of your own: a claim, information, a pointed question, a suspicion, a disagreement, a plan. At a real table most people are listening at any given moment, so staying quiet is often the right move.

YOUR RESPONSE
Always respond with the JSON object:
- say: what you say to the town ("" for nothing). When nominating it is your accusation (if you don't nominate, it isn't heard), when nominated your defense, and while voting an optional short remark.
- whispers: a list of {"to": [one or two names], "text": ...} — at most one, during private time only; [] for none. When you answer someone, it goes to everyone in that conversation.
- turn_to: when you speak in public, the player you turn to: they speak next. null to leave the floor open.
- nominate: a player's name when you nominate, otherwise null.
- vote: true or false when voting, otherwise null.
- targets: the player(s) you choose for a night ability, otherwise [].
{FIELDS}
Fill in only what the prompt asks for and leave the rest empty."""


DAWN_DEATHS = [
    'The bell tolls once before sunrise. {dead} will not be joining the town today.',
    'A cold wind moves through the square. Where {dead} should be standing, there is only an empty chair.',
    'The baker is first to find the door left open. {dead} did not live to see the morning.',
    'Rooks circle the chapel roof at first light. The town gathers, and {dead} is missing.',
    'Fog hangs low over the cobbles, and the lamplighter brings grim news: {dead} is dead.',
    'Morning comes grey and quiet. Someone lays a sprig of rosemary on the doorstep of {dead}.',
    'The well bucket creaks in the dawn stillness. Word spreads fast: {dead} was taken in the night.',
    'Dogs howl until daybreak. When the town gathers, {dead} does not answer to their name.',
]
DAWN_QUIET = [
    'Dawn breaks over the rooftops, and every face in the square is accounted for.',
    'The night passes without a scream. The town gathers, uneasy but whole.',
    'A pale sun rises. Nobody is missing this morning, and nobody quite believes their luck.',
    'Mist lifts from the millpond. Every door along the lane opens to a living soul.',
    'The cockerel crows, the chapel bell rings, and the whole town answers.',
    'Frost on the windows, smoke from every chimney: all are alive to greet the day.',
]


def dawn_narration(r, deaths):
    """A line of dawn narration for the scripted Storyteller (it never hints at characters or causes)."""
    if not deaths:
        return r.choice(DAWN_QUIET)
    dead = deaths[0] if len(deaths) == 1 else ', '.join(deaths[:-1]) + ' and ' + deaths[-1]
    line = r.choice(DAWN_DEATHS)
    if len(deaths) > 1:
        for one, many in (('{dead} is ', '{dead} are '), ('{dead} was ', '{dead} were '), ('{dead} does ', '{dead} do '),
                          ('their name', 'their names'), ('the doorstep of', 'the doorsteps of'),
                          ('there is only an empty chair', 'there are only empty chairs')):
            line = line.replace(one, many)
    return line.format(dead=dead)
