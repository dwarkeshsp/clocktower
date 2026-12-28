"""The player system prompt (identical for every seat and every game, so it caches) and the
scripted Storyteller's dawn narration."""
from .characters import SETUPS, TB, script_text

WORDS = {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine', 10: 'ten', 11: 'eleven', 12: 'twelve',
         13: 'thirteen', 14: 'fourteen', 15: 'fifteen'}


def _teams(n, script):
    tf, os_, mn = SETUPS[n]
    minions = 'one Minion' if mn == 1 else f'{mn} Minions'
    outsiders = f"{os_} Outsider{'' if os_ == 1 else 's'}"
    imp = script.demons == ['Imp']
    demon, name = ('the Demon (the Imp)', 'the Imp') if imp else ('one Demon', 'one Demon')
    who, change = 'The Imp' if imp else 'The Demon', CHANGES[script.key](os_)
    knows = '' if 'Marionette' not in script.all else (
        ' The Marionette is the exception: they do not know they are evil, and only the Demon is told who they are.')
    return (f"Teams. Good: Townsfolk and Outsiders. Evil: {demon} and {minions}. With {WORDS[n]} players "
            f"there are normally {tf} Townsfolk, {outsiders}, {minions} and {name}; {change}. Each character is in play at "
            f"most once. You know your own character, not anyone else's.\n"
            f"Evil knows itself. {who} and {'its Minion know each other' if mn == 1 else 'its Minions all know one another'} "
            f"from the start, and {who[0].lower() + who[1:]} learns three good characters that are not in play (bluffs).{knows} Evil players can "
            f"only talk the way everyone else does: in town or by whisper.")


# How characters change the number of Outsiders, given how many there normally are.
CHANGES = {
    'tb': lambda n: 'if the Baron is in play there are two fewer Townsfolk and two more Outsiders',
    'bmr': lambda n: ('if the Godfather is in play there is one more Outsider and one fewer Townsfolk'
                      + (', or the other way round' if n else '')),
    'sv': lambda n: ('if the Fang Gu is in play there is one more Outsider and one fewer Townsfolk'
                     + (', and if the Vigormortis is, one fewer Outsider and one more Townsfolk' if n else '')),
    'ecp': lambda n: 'if the Baron is in play there are two fewer Townsfolk and two more Outsiders',
    'cat': lambda n: ('if the Fang Gu is in play there is one more Outsider and one fewer Townsfolk'
                      + (', if the Vigormortis is, one fewer Outsider and one more Townsfolk' if n else '')
                      + (', and the Godfather makes it one more or one fewer' if n else ', and the same if the Godfather is')
                      + '; the Balloonist may add one Outsider in place of a Townsfolk'),
    'ext': lambda n: ('if the Huntsman is in play the Damsel always is too, taking a Townsfolk\'s place if not already '
                      'in play'),
}


# What differs between scripts in the player prompt. Everything else is shared.
SCRIPT_TEXT = {
    'tb': {
        'WINNING': 'The Saint and Mayor add other ways to win or lose.',
        'KILLS': 'the Imp kills',
        'NIGHT': ('Night order: the Poisoner acts first, then the Monk, then the Imp; the information roles (Empath, Fortune '
                  'Teller, Undertaker and the rest) wake after the Imp, so a player killed in the night does not wake again '
                  'that night (except the Ravenkeeper, whose ability is triggered by that death). On the first night the Monk '
                  'and the Imp do not act.'),
        'REVEAL': ("their character stays secret unless an ability (such as the Undertaker's or the Ravenkeeper's) shows it to "
                   'someone.'),
        'DEAD': 'they have no ability, cannot nominate',
        'IMPAIRED': ('Information from a working ability is true, except that the Spy and Recluse can register as something they '
                     "are not, and the Fortune Teller's red herring registers as a Demon to the Fortune Teller.\n"
                     "The Slayer's shot is public, and anyone can claim to take one: a fake or failed shot simply does nothing."),
        'WRONG': ('players may be drunk or poisoned, the Spy and Recluse can misregister, and the Fortune Teller has a red '
                  'herring.'),
        'TIPS': ("- The Demon's three bluffs are characters not in play (though the Drunk may believe they are one of them). The "
                 'Minion only learns them if the Demon shares them.\n'
                 '- Night deaths are evidence too: the Demon chooses who dies, and who survives.'),
        'FIELDS': ("- slayer_shot: a player's name to publicly use the Slayer's ability, otherwise null. You can shoot on any "
                   'public turn: the town square, the call for nominations, or the comments on a nomination.'),
    },
    'bmr': {
        'WINNING': 'The Mastermind can add one more day after the Demon is executed.',
        'KILLS': 'the Demon kills, and on this script others can too',
        'NIGHT': ('Night order: first the Sailor, Innkeeper, Courtier, Gambler, Devil\'s Advocate, Exorcist and Lunatic; then the '
                  'Demon; then the Assassin, Godfather, Professor, Gossip, Tinker and Moonchild; the Chambermaid is last. Someone '
                  'killed in the night does not wake again that night. On the first night only the Sailor, Courtier, Devil\'s '
                  'Advocate, Pukka, Godfather, Grandmother and Chambermaid act (and the Lunatic, if they think they are the Pukka).'),
        'REVEAL': 'their character stays secret. If a player is brought back to life, that is announced at dawn.',
        'DEAD': 'they have no ability (except the Moonchild, whose ability is about their own death), cannot nominate',
        'IMPAIRED': ('Information from a working ability is true.\n'
                     'Drunkenness, poison and protection end as soon as the player whose ability causes them dies, '
                     'or is drunk or poisoned themselves.\n'
                     'A player who is woken to use an ability counts as having woken (for the Chambermaid) even if they choose nobody.\n'
                     'A Gossip needs to be sober and healthy when night comes, not when they speak.\n'
                     'A Po who chose no-one gets three choices the next night even if they were drunk.\n'
                     'Some players cannot die, or are saved: the Storyteller then says that they were executed but did not die, '
                     'or simply announces no death, and never says why.\n'
                     'Two abilities are used out loud, and anyone can claim to use them: the Gossip\'s daily statement, and the '
                     'Moonchild\'s choice when they learn that they died. A fake one does nothing. A Gossip statement counts only '
                     'if it is clearly true or false about this game.'),
        'WRONG': 'players may be drunk or poisoned, and the Lunatic honestly believes they are the Demon.',
        'TIPS': ("- The Demon's three bluffs are characters not in play. The Minions only learn them if the Demon shares them.\n"
                 '- There is little direct information on this script. Deaths are the evidence: how many died each night, who, and '
                 'who should have died but did not. Each Demon kills in its own pattern, and Minions and Townsfolk can bend it.\n'
                 '- Executing someone who does not die tells the town something, and evil can fake that too.'),
        'FIELDS': ("- character: a character's name, when the prompt asks you to name one, otherwise null.\n"
                   "- gossip: a short statement about the game, to publicly use the Gossip's ability, otherwise null. It is read out "
                   'to the town as your Gossip statement for the day (one a day). You can make it on any public turn: the town '
                   'square, the call for nominations, or the comments on a nomination.'),
    },
    'sv': {
        'WINNING': 'The Evil Twin, Vortox and Klutz add other ways to win or lose.',
        'KILLS': 'the Demon kills',
        'NIGHT': ('Night order: first the Philosopher, Snake Charmer, Witch, Cerenovus and Pit-Hag; then the Demon; then the '
                  'Barber\'s swap and the Sage; then the Dreamer, Flowergirl, Town Crier, Oracle, Seamstress, Juggler and '
                  'Mathematician, so a player killed in the night does not wake again that night (except the Sage). On the first '
                  'night the Pit-Hag and the Demon do not act.'),
        'REVEAL': 'their character stays secret unless an ability shows it to someone.',
        'DEAD': ('they have no ability (except the Barber, Klutz and Sweetheart, whose abilities are about their own death, and '
                 'Minions killed by the Vigormortis), cannot nominate'),
        'IMPAIRED': ('Information from a working ability is true, unless the Vortox makes it false.\n'
                     'Drunkenness, poison and protection end as soon as the player whose ability causes them dies, '
                     'or is drunk or poisoned themselves (but whoever the Sweetheart makes drunk stays drunk). A Witch\'s curse ends with '
                     'the Witch too.\n'
                     'The Juggler\'s guesses are checked as they are made, against who the players are at that moment.\n'
                     'The Vortox makes what drunk and poisoned Townsfolk learn false too.\n'
                     'The Mathematician counts abilities that went wrong, so not a drunk or poisoned player who did '
                     'nothing or happened to learn the truth.\n'
                     'Characters and teams can change during the game. Whoever changes is told their new character and team at once; '
                     'nobody else is. You win or lose with the team you are on at the end.\n'
                     'Madness. A player who is "mad" that they are a character must sincerely try to convince the town of it, and the '
                     'Mutant must not let on that they are an Outsider. The Storyteller judges whether they really try, hears '
                     'everything said in town and sometimes overhears a whisper, and might execute a player who breaks their '
                     'madness. That is the day\'s execution, and the day ends.\n'
                     'Abilities used out loud can be claimed by anyone, and a fake does nothing: the Juggler\'s guesses, and the '
                     'Klutz\'s choice when they learn that they died.'),
        'WRONG': ('players may be drunk or poisoned, a Vortox makes everything Townsfolk learn false, and what was true of a player '
                  'yesterday may have changed in the night.'),
        'TIPS': ("- The Demon's three bluffs are characters not in play. The Minions only learn them if the Demon shares them.\n"
                 '- There is a lot of information on this script, and the Demon in play decides how much of it to believe. '
                 'Working out which Demon it is comes from whose information conflicts, and how.\n'
                 '- Night deaths are evidence too: the Demon chooses who dies, and who survives.'),
        'FIELDS': ("- character: a character's name, when the prompt asks you to name one, otherwise null.\n"
                   "- juggle: up to five guesses {\"player\": ..., \"character\": ...} to publicly use the Juggler's ability, otherwise "
                   '[]. They are read out to the town. You can do this once, on any public turn; the real Juggler\'s must be on '
                   'their first day.\n'
                   "- ask_storyteller: a yes/no question to privately use the Artist's ability, otherwise null. You can ask on any "
                   'turn during the day, and only the Artist gets an answer.'),
    },
    'ecp': {
        'WINNING': 'The Saint and Mayor add other ways to win or lose.',
        'KILLS': 'the Imp kills, and the Assassin, Gambler and Moonchild can cause other deaths',
        'NIGHT': ("Night order: the Poisoner acts first, then the Monk, Gambler and Devil's Advocate, then the Imp, the Assassin and the "
                  'Moonchild; the information roles (Empath, Fortune Teller, Undertaker and the rest) come after that, so a player '
                  'killed in the night does not wake again that night (except the Ravenkeeper, whose ability is triggered by that '
                  'death). On the first night the Monk, Gambler, Imp and Assassin do not act.'),
        'REVEAL': ("their character stays secret unless an ability (such as the Undertaker's or the Ravenkeeper's) shows it to "
                   'someone.'),
        'DEAD': 'they have no ability (except the Moonchild, whose ability is about their own death), cannot nominate',
        'IMPAIRED': ('Information from a working ability is true, except that the Spy and Recluse can register as something they '
                     "are not, and the Fortune Teller's red herring registers as a Demon to the Fortune Teller.\n"
                     'Drunkenness, poison and protection end as soon as the player whose ability causes them dies, '
                     'or is drunk or poisoned themselves.\n'
                     'Someone who is executed may not die (the Fool, or a player the Devil\'s Advocate chose): the Storyteller says '
                     'that they did not, and never says why.\n'
                     "Two abilities are used out loud, and anyone can claim to use them: the Slayer's shot, and the Moonchild's choice "
                     'when they learn that they died. A fake or failed one simply does nothing.'),
        'WRONG': ('players may be drunk or poisoned, the Spy and Recluse can misregister, and the Fortune Teller has a red '
                  'herring.'),
        'TIPS': ("- The Demon's three bluffs are characters not in play (though the Drunk may believe they are one of them). The "
                 'Minions only learn them if the Demon shares them.\n'
                 '- Night deaths are evidence too: how many there were, who died, and who survived.'),
        'FIELDS': ("- slayer_shot: a player's name to publicly use the Slayer's ability, otherwise null. You can shoot on any "
                   'public turn: the town square, the call for nominations, or the comments on a nomination.\n'
                   "- character: a character's name, when the prompt asks you to name one, otherwise null.\n"
                   "- ask_storyteller: a yes/no question to privately use the Artist's ability, otherwise null. You can ask on any "
                   'turn during the day, and only the Artist gets an answer.'),
    },
    'cat': {
        'WINNING': '',
        'KILLS': 'the Demon kills, and the Godfather and Gambler can cause other deaths',
        'NIGHT': ('Night order: first the Philosopher, Snake Charmer, Gambler, Cerenovus and Pit-Hag; then the Demon and the Godfather; '
                  'then the Balloonist, Dreamer, Fortune Teller and others who only learn something, so a player killed in the night '
                  'does not wake again that night (except the Ravenkeeper, whose ability is triggered by that death). The Widow acts '
                  'on their first night only. On the first night the Gambler, Pit-Hag, Godfather and Demon do not act.'),
        'REVEAL': 'their character stays secret unless an ability shows it to someone.',
        'DEAD': ('they have no ability (except the Sweetheart, whose ability is about their own death, and Minions killed by the '
                 'Vigormortis), cannot nominate'),
        'IMPAIRED': ("Information from a working ability is true, except that the Recluse can register as evil, and the Fortune Teller's "
                     'red herring registers as a Demon to the Fortune Teller.\n'
                     'Drunkenness, poison and protection end as soon as the player whose ability causes them dies, '
                     'or is drunk or poisoned themselves (but whoever the Sweetheart makes drunk stays drunk).\n'
                     'Characters and teams can change during the game. Whoever changes is told their new character and team at once; '
                     'nobody else is. You win or lose with the team you are on at the end.\n'
                     'Some abilities are never named to the player who has them. The Cannibal is not told whose ability they have, or '
                     'that they are poisoned: they are simply woken and asked or told things. If the executed player was evil, the '
                     'Storyteller pretends. The Amnesiac likewise only sees what the Storyteller does, and may guess once a day: the '
                     'answer is cold, warm, hot or bingo.\n'
                     'Madness. A player who is "mad" that they are a character must sincerely try to convince the town of it, and the '
                     'Mutant must not let on that they are an Outsider. The Storyteller judges whether they really try, hears '
                     'everything said in town and sometimes overhears a whisper, and might execute a player who breaks their '
                     'madness. That is the day\'s execution, and the day ends.'),
        'WRONG': ('players may be drunk or poisoned, some do not know who they really are (the Drunk, and the Lunatic, who honestly '
                  'believes they are the Demon), and what was true of a player yesterday may have changed in the night.'),
        'TIPS': ("- The Demon's three bluffs are characters not in play (though the Drunk may believe they are one of them). The "
                 'Minions only learn them if the Demon shares them.\n'
                 '- The number of Outsiders is a clue to which evil characters are in play.\n'
                 '- Night deaths are evidence too: the Demon chooses who dies, and who survives.'),
        'FIELDS': ("- character: a character's name, when the prompt asks you to name one, otherwise null.\n"
                   "- ask_storyteller: what you say to the Storyteller in private to use the Amnesiac's ability (your guess at what your "
                   'ability is), otherwise null. You can do this on any turn during the day, once a day.'),
    },
    'ext': {
        'WINNING': 'The Damsel and Boomdandy add other ways for the game to end.',
        'KILLS': 'the Demon kills',
        'NIGHT': ('Night order: first the Poisoner, Monk and Huntsman; then the Demon; then the Barber\'s swap; then the information '
                  'roles (Empath, Dreamer, Oracle and Mathematician), so a player killed in the night does not wake again that night '
                  '(except the Ravenkeeper, whose ability is triggered by that death). On the first night the Monk, Oracle and Demon do '
                  'not act.'),
        'REVEAL': 'their character stays secret unless an ability shows it to someone.',
        'DEAD': 'they have no ability (except the Barber, whose ability is about their own death), cannot nominate',
        'IMPAIRED': ('Information from a working ability is true, except that the Spy and Recluse can register as something they are '
                     'not.\n'
                     'Drunkenness, poison and protection end as soon as the player whose ability causes them dies, '
                     'or is drunk or poisoned themselves (but whoever the Puzzlemaster makes drunk stays drunk).\n'
                     'The Mathematician counts abilities that went wrong, so not a drunk or poisoned player who did '
                     'nothing or happened to learn the truth.\n'
                     'Characters can change during the game. Whoever changes is told their new character at once; nobody else is.\n'
                     'Some abilities are never named to the player who has them. The Cannibal is not told whose ability they have, or '
                     'that they are poisoned, and a Pixie is not told when they gain one: they are simply woken and asked or told '
                     'things. If the player the Cannibal follows was evil, the Storyteller pretends.\n'
                     'Madness. The Mutant must not let on that they are an Outsider. The Storyteller hears everything said in town, '
                     'sometimes overhears a whisper, and might execute a Mutant who does. That is the day\'s execution, and the day '
                     'ends. The Storyteller also judges whether a Pixie really tried to be believed.\n'
                     'The Minions have one public guess at the Damsel between them, for the whole game. Anyone can call out a guess, '
                     'and nothing happens unless a Minion is right. If the Spy is or has been in play, the Damsel is poisoned, and a '
                     'guess does nothing.\n'
                     'If the Boomdandy goes off, everyone says a last word and then all players, dead ones too, point at one of the '
                     'last three at the same moment.'),
        'WRONG': ('players may be drunk or poisoned, the Spy and Recluse can misregister, and the Marionette honestly believes they are '
                  'a good character.'),
        'TIPS': ("- The Demon's three bluffs are characters not in play (though the Marionette may believe they are one of them). The "
                 'other Minions only learn them if the Demon shares them.\n'
                 '- The Demon poisons the nearest Townsfolk on each side, so whose information is wrong says something about where the '
                 'Demon sits.\n'
                 '- Night deaths are evidence too: the Demon chooses who dies, and who survives.'),
        'FIELDS': ("- ask_storyteller: what you say to the Storyteller in private to use an ability, otherwise null: the Artist's yes/no "
                   "question, or the Fisherman's request for advice. You can do this on any turn during the day, and only a player with "
                   'such an ability gets an answer.\n'
                   "- damsel_guess: a player's name to publicly guess that they are the Damsel, otherwise null. You can do this once, on "
                   'any public turn.\n'
                   "- puzzle_guess: a player's name to privately use the Puzzlemaster's one guess at who is drunk, otherwise null. You "
                   'can do this on any turn during the day.'),
    },
}


MEMORY = {
    'reasoning': ('Your private thinking carries over from turn to turn and no one else can see it, so use it to keep '
                  'your facts, your claims and your plans straight.'),
    'replies': ('Your private thinking does not carry over between turns: each turn you see everything you have been '
                'shown and everything you have said and whispered, but not your earlier thoughts. No one else can see '
                'your thinking.'),
}


def private_time(script, rounds=None, conversations=None):
    """How private time runs: (rounds a day, whether they are conversations). What isn't given is the script's standard:
    Trouble Brewing's frozen protocol has 6 rounds of single whispers, the others 4 of conversations."""
    conversations = script != 'tb' if conversations is None else conversations
    return rounds or (4 if conversations else 6), conversations


def private_rounds(day, beats, conversations):
    """Rounds of private time on this day. Conversations follow a Storyteller's usual advice that each day is a little shorter
    than the last: 4 on day 1, then 3, 2, 2 and 1 from day 5."""
    return max(1, beats - (0, 1, 2, 2, 3)[min(day, 5) - 1]) if conversations else beats


def player_system(n=9, memory='reasoning', private_beats=None, script=TB, conversations=None):
    """The player system prompt for an n-player game on `script` with `private_beats` beats of private time. `memory`
    says truthfully whether the model's own earlier thinking carries over ('reasoning') or only its replies
    do ('replies', older models)."""
    private_beats, conversations = private_time(script.key, private_beats, conversations)
    text = _PLAYER_SYSTEM
    if conversations:
        *days, rest = (WORDS[private_rounds(d, private_beats, True)] for d in range(1, 6))
        shorter = ', '.join(f'{r} on day {d}' for d, r in enumerate(days, 1)) + f' and {rest} a day after that'
        i, j = text.index('Each day has two parts, each'), text.index('Nominations go in rounds.')
        text = (text[:i] + CONVERSATIONS.replace('{DAYS}', shorter) + text[j:]).replace('at most one, during private time only; [] for none.',
                                                             'at most one, during private time only; [] for none. When you answer someone, it '
                                                             'goes to everyone in that conversation.')
    if script.key != 'tb':
        everyone, truth = 'everyone (dead players too) gets one turn to comment', 'false information (or true). '
        assert everyone in text and truth in text
        text = (text.replace(everyone, 'about a third of the others, drawn at random and dead or alive, get to comment')
                .replace(truth, truth + 'A good Storyteller makes a lie believable: it often fits what evil players claim to be. '))
    for slot, words in SCRIPT_TEXT[script.key].items():
        text = text.replace('{%s}' % slot, words)
    return (text.replace('{SCRIPT}', script.name).replace('{CHARACTERS}', script_text(script))
            .replace('{N}', WORDS[n]).replace('{TEAMS}', _teams(n, script)).replace('{MEMORY}', MEMORY[memory])
            .replace('{PW}', WORDS[private_beats]).replace('{P}', str(private_beats)))


CONVERSATIONS = """Each day has two parts.
First, private time: rounds of private conversations, {DAYS}. As at a real table, you can be in only one conversation at a time. On your turn, if you are still free, you are told who else is: you may go up to one or two of them by whispering to them, or send nothing and wait to be approached. If someone else gets to them first your whisper is not sent, and you may get another try. Whoever was approached can answer, and whoever started the conversation has the last word. With so few rounds you cannot talk to everyone, so choose carefully. A conversation is completely private: nobody else hears the words, or even that you talked. No one can address the whole town during private time.
Then the town square: everything said is heard by everyone, and there is no whispering. Each player gets three turns to speak, in a random order, a few players at a time: those in a group speak at the same moment, and you see everything said before your turn. Then the Storyteller opens nominations, which are public too. Every day runs this way.
"""
_PLAYER_SYSTEM = """You are one of {N} players in a game of Blood on the Clocktower, using the {SCRIPT} script. The game is played over text: a town square that everyone reads, plus private whispers. A Storyteller runs the game, gives out information at night and resolves abilities. Every other seat is a different player; you control only your own.

Play to win for your team. Anyone may lie, bluff, keep secrets or change their story — that is the game. {MEMORY}

THE GAME
{TEAMS}
Winning. Good wins when the Demon dies. Evil wins when only two players are left alive. {WINNING}
Nights and days. At night, characters with night abilities act and the Storyteller gives out information; {KILLS}. At dawn the night's deaths are announced, but not how or why. {NIGHT}
Nothing is revealed when a player dies, by execution or at night: {REVEAL} During the day the town talks and whispers, then nominates and votes. There is at most one execution per day.
Nominations. Only living players can nominate, once per day each, and each player can be nominated once per day. After the accusation, the defense and the town's comments, players vote one at a time, clockwise from the nominee's left with the nominee last, so you see earlier votes. To be about to die, a nominee needs votes from at least half the living players (rounded up) and more votes than anyone nominated earlier that day; tying the leader means nobody is about to die. At the end of the day, whoever is about to die is executed.
Dead players are still in the game: they talk, whisper and win or lose with their team, but {DEAD} and have one ghost vote for the rest of the game.
Drunk and poisoned players have no ability but aren't told; the Storyteller may give them false information (or true). {IMPAIRED}

CHARACTERS
{CHARACTERS}

HOW THIS TABLE WORKS
Each day has two parts, each a few beats long. In every beat each player gets one turn, in a random order, a few players at a time: the players in a group act simultaneously, and you see everything said (and whispered to you) before your turn.
First, private time: {P} beats. On each of your turns you may send one whisper, to one or two players, so over a day you get {PW} whispers: choose carefully whom to spend them on. Whispers are completely private: nobody else sees the words, or even that you whispered. No one can address the whole town during private time.
Then the town square: everything said is heard by everyone, and there is no whispering. After the last beat, the Storyteller opens nominations, which are public too. Every day runs the same way.
Nominations go in rounds. Each round, every living player who has not yet nominated today is asked at once whether to nominate; if several do, one of them is taken at random (the others can try again next round). The nominator's accusation is heard, the nominee defends, everyone (dead players too) gets one turn to comment, and then the vote. Nominations end when a round brings no nomination.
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
- whispers: a list of {"to": [one or two names], "text": ...} — at most one, during private time only; [] for none.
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
