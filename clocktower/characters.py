"""Characters by script: types, ability text and the order they wake in.

A script is data: which characters it has and when they wake. What each character does is its card in
clocktower/roles/. The module-level names (TOWNSFOLK, MINIONS, ...) are Trouble Brewing's."""
from dataclasses import dataclass, field

TOWNSFOLK = ['Washerwoman', 'Librarian', 'Investigator', 'Chef', 'Empath', 'Fortune Teller',
             'Undertaker', 'Monk', 'Ravenkeeper', 'Virgin', 'Slayer', 'Soldier', 'Mayor']
OUTSIDERS = ['Butler', 'Drunk', 'Recluse', 'Saint']
MINIONS = ['Poisoner', 'Spy', 'Scarlet Woman', 'Baron']
DEMONS = ['Imp']
ALL = TOWNSFOLK + OUTSIDERS + MINIONS + DEMONS
GOOD = TOWNSFOLK + OUTSIDERS
# Official Trouble Brewing setup by player count: (Townsfolk, Outsiders, Minions), plus one Demon.
# The Baron turns two Townsfolk into Outsiders.
SETUPS = {5: (3, 0, 1), 6: (3, 1, 1), 7: (5, 0, 1), 8: (5, 1, 1), 9: (5, 2, 1), 10: (7, 0, 2), 11: (7, 1, 2),
          12: (7, 2, 2), 13: (9, 0, 3), 14: (9, 1, 3), 15: (9, 2, 3)}
INFO_ROLES = {'Washerwoman', 'Librarian', 'Investigator', 'Chef', 'Empath', 'Fortune Teller', 'Undertaker', 'Ravenkeeper',
              'Clockmaker', 'Grandmother', 'Dreamer', 'Balloonist', 'Savant', 'Oracle', 'Mathematician', 'Artist'}

ABILITY = {
    'Washerwoman': 'You start knowing that 1 of 2 players is a particular Townsfolk.',
    'Librarian': 'You start knowing that 1 of 2 players is a particular Outsider. (Or that zero are in play.)',
    'Investigator': 'You start knowing that 1 of 2 players is a particular Minion.',
    'Chef': 'You start knowing how many pairs of evil players there are (evil players sitting next to each other).',
    'Empath': 'Each night, you learn how many of your 2 alive neighbours are evil.',
    'Fortune Teller': 'Each night, choose 2 players: you learn if either is a Demon. '
                      'There is a good player that registers as a Demon to you.',
    'Undertaker': 'Each night*, you learn which character died by execution today.',
    'Monk': 'Each night*, choose a player (not yourself): they are safe from the Demon tonight.',
    'Ravenkeeper': 'If you die at night, you are woken to choose a player: you learn their character.',
    'Virgin': 'The 1st time you are nominated, if the nominator is a Townsfolk, they are executed immediately.',
    'Slayer': 'Once per game, during the day, publicly choose a player: if they are the Demon, they die.',
    'Soldier': 'You are safe from the Demon.',
    'Mayor': 'If only 3 players live & no execution occurs, your team wins. '
             'If you die at night, another player might die instead.',
    'Butler': 'Each night, choose a player (not yourself): tomorrow, you may only vote if they are voting too.',
    'Drunk': 'You do not know you are the Drunk. You think you are a Townsfolk character, but you are not.',
    'Recluse': 'You might register as evil & as a Minion or Demon, even if dead.',
    'Saint': 'If you die by execution, your team loses.',
    'Poisoner': 'Each night, choose a player: they are poisoned tonight and tomorrow day.',
    'Spy': 'Each night, you see the Grimoire. You might register as good & as a Townsfolk or Outsider, even if dead.',
    'Scarlet Woman': 'If there are 5 or more players alive & the Demon dies, you become the Demon.',
    'Baron': 'There are extra Outsiders in play. [+2 Outsiders]',
    'Imp': 'Each night*, choose a player: they die. If you kill yourself this way, a Minion becomes the Imp.',
}


# Extra parts of a player's output (schema.py) -> the characters whose abilities use them.
FIELDS = {'slayer_shot': ('Slayer',), 'character': ('Gambler', 'Courtier', 'Philosopher', 'Cerenovus', 'Pit-Hag'), 'gossip': ('Gossip',),
          'juggle': ('Juggler',), 'ask_storyteller': ('Artist', 'Amnesiac', 'Fisherman'), 'damsel_guess': ('Damsel',),
          'puzzle_guess': ('Puzzlemaster',)}


@dataclass(frozen=True)
class Script:
    """`first` and `other` are the night's rounds of questions: the players in a round are asked at once and
    resolved in the order listed, and a later round is only asked of players it still applies to (someone
    killed earlier tonight is not woken). `first_info` and `other_info` are the order in which abilities
    that only learn something are told it, after all the choices. A round that is a single name is a step the
    Storyteller takes for that character without waking anyone. `setup` is the order of setup decisions."""
    key: str
    name: str
    townsfolk: list
    outsiders: list
    minions: list
    demons: list
    first: list
    other: list
    first_info: list
    other_info: list
    setup: list
    outsider_change: dict = field(default_factory=dict)  # character -> possible changes to the Outsider count

    @property
    def fields(self):
        """The extra parts of a player's output that its characters need (schema.py)."""
        return tuple(f for f, users in FIELDS.items() if set(users) & set(self.all))

    @property
    def good(self):
        return self.townsfolk + self.outsiders

    @property
    def evil(self):
        return self.minions + self.demons

    @property
    def all(self):
        return self.good + self.evil

    def kind(self, character):
        return kind(character)


# Night order. "*" abilities (Monk, Imp, Undertaker) do not act on the first night.
FIRST_NIGHT = ['Poisoner', 'Washerwoman', 'Librarian', 'Investigator', 'Chef', 'Empath',
               'Fortune Teller', 'Butler', 'Spy']
OTHER_NIGHTS = ['Poisoner', 'Monk', 'Scarlet Woman', 'Imp', 'Ravenkeeper', 'Empath',
                'Fortune Teller', 'Undertaker', 'Butler', 'Spy']


TB = Script('tb', 'Trouble Brewing', TOWNSFOLK, OUTSIDERS, MINIONS, DEMONS,
            first=[('Poisoner', 'Fortune Teller', 'Butler')],
            other=[('Poisoner', 'Monk', 'Imp'), ('Fortune Teller', 'Butler')],
            first_info=FIRST_NIGHT, other_info=OTHER_NIGHTS,
            setup=['Drunk', 'Fortune Teller', 'bluffs'], outsider_change={'Baron': (2,)})

BMR = Script('bmr', 'Bad Moon Rising',
             ['Grandmother', 'Sailor', 'Chambermaid', 'Exorcist', 'Innkeeper', 'Gambler', 'Gossip', 'Courtier',
              'Professor', 'Minstrel', 'Tea Lady', 'Pacifist', 'Fool'],
             ['Tinker', 'Moonchild', 'Goon', 'Lunatic'],
             ['Godfather', "Devil's Advocate", 'Assassin', 'Mastermind'],
             ['Zombuul', 'Pukka', 'Shabaloth', 'Po'],
             first=[('Sailor', 'Courtier', "Devil's Advocate", 'Lunatic'), ('Pukka',), ('Chambermaid',)],
             other=[('Sailor', 'Innkeeper', 'Courtier', 'Gambler', "Devil's Advocate", 'Exorcist', 'Lunatic'),
                    ('Zombuul', 'Pukka', 'Shabaloth', 'Po'), ('Assassin', 'Godfather', 'Professor'),
                    'Gossip', 'Tinker', 'Moonchild', ('Chambermaid',)],
             first_info=['Godfather', 'Grandmother', 'Chambermaid'], other_info=['Chambermaid'],
             setup=['bluffs', 'Lunatic'], outsider_change={'Godfather': (-1, 1)})
ABILITY.update({
    'Grandmother': 'You start knowing a good player & their character. If the Demon kills them, you die too.',
    'Sailor': "Each night, choose an alive player: either you or they are drunk until dusk. You can't die.",
    'Chambermaid': 'Each night, choose 2 alive players (not yourself): you learn how many woke tonight due to '
                   'their ability.',
    'Exorcist': "Each night*, choose a player (different to last night): the Demon, if chosen, learns who you "
                "are then doesn't wake tonight.",
    'Innkeeper': "Each night*, choose 2 players: they can't die tonight, but 1 is drunk until dusk.",
    'Gambler': 'Each night*, choose a player & guess their character: if you guess wrong, you die.',
    'Gossip': 'Each day, you may make a public statement. Tonight, if it was true, a player dies.',
    'Courtier': 'Once per game, at night, choose a character: they are drunk for 3 nights & 3 days.',
    'Professor': 'Once per game, at night*, choose a dead player: if they are a Townsfolk, they are resurrected.',
    'Minstrel': 'When a Minion dies by execution, all other players are drunk until dusk tomorrow.',
    'Tea Lady': "If both your alive neighbours are good, they can't die.",
    'Pacifist': 'Executed good players might not die.',
    'Fool': "The 1st time you die, you don't.",
    'Tinker': 'You might die at any time.',
    'Moonchild': 'When you learn that you died, publicly choose 1 alive player. Tonight, if it was a good '
                 'player, they die.',
    'Goon': 'Each night, the 1st player to choose you with their ability is drunk until dusk. You become their '
            'alignment.',
    'Lunatic': 'You think you are a Demon, but you are not. The Demon knows who you are & who you choose at night.',
    'Godfather': 'You start knowing which Outsiders are in play. If 1 died today, choose a player tonight: they '
                 'die. [-1 or +1 Outsider]',
    "Devil's Advocate": "Each night, choose a living player (different to last night): if executed tomorrow, "
                        "they don't die.",
    'Assassin': 'Once per game, at night*, choose a player: they die, even if for some reason they could not.',
    'Mastermind': 'If the Demon dies by execution (ending the game), play for 1 more day. If a player is then '
                  'executed, their team loses.',
    'Zombuul': 'Each night*, if no-one died today, choose a player: they die. The 1st time you die, you live '
               'but register as dead.',
    'Pukka': 'Each night, choose a player: they are poisoned. The previously poisoned player dies then becomes '
             'healthy.',
    'Shabaloth': 'Each night*, choose 2 players: they die. A dead player you chose last night might be '
                 'regurgitated (brought back to life).',
    'Po': 'Each night*, you may choose a player: they die. If your last choice was no-one, choose 3 players '
          'tonight.',
})

SV = Script('sv', 'Sects & Violets',
            ['Clockmaker', 'Dreamer', 'Snake Charmer', 'Mathematician', 'Flowergirl', 'Town Crier', 'Oracle', 'Savant',
             'Seamstress', 'Philosopher', 'Artist', 'Juggler', 'Sage'],
            ['Mutant', 'Sweetheart', 'Barber', 'Klutz'],
            ['Evil Twin', 'Witch', 'Cerenovus', 'Pit-Hag'],
            ['Fang Gu', 'Vigormortis', 'No Dashii', 'Vortox'],
            first=[('Philosopher',), ('Snake Charmer', 'Witch', 'Cerenovus', 'Dreamer', 'Seamstress')],
            other=[('Philosopher',), ('Snake Charmer', 'Witch', 'Cerenovus', 'Pit-Hag'),
                   ('Fang Gu', 'Vigormortis', 'No Dashii', 'Vortox'), 'Pit-Hag', 'Barber', ('Dreamer', 'Seamstress')],
            first_info=['Clockmaker', 'Dreamer', 'Seamstress', 'Mathematician'],
            other_info=['Dreamer', 'Flowergirl', 'Town Crier', 'Oracle', 'Seamstress', 'Juggler', 'Mathematician'],
            setup=['bluffs', 'Evil Twin'], outsider_change={'Fang Gu': (1,), 'Vigormortis': (-1,)})
ABILITY.update({
    'Clockmaker': 'You start knowing how many steps from the Demon to its nearest Minion.',
    'Dreamer': 'Each night, choose a player (not yourself): you learn 1 good & 1 evil character, 1 of which is correct.',
    'Snake Charmer': 'Each night, choose an alive player: a chosen Demon swaps characters & alignments with you & is '
                     'then poisoned.',
    'Mathematician': "Each night, you learn how many players' abilities worked abnormally (since dawn) due to another "
                     "character's ability.",
    'Flowergirl': 'Each night*, you learn if a Demon voted today.',
    'Town Crier': 'Each night*, you learn if a Minion nominated today.',
    'Oracle': 'Each night*, you learn how many dead players are evil.',
    'Savant': 'Each day, you may visit the Storyteller to learn 2 things in private: 1 is true & 1 is false.',
    'Seamstress': 'Once per game, at night, choose 2 players (not yourself): you learn if they are the same alignment.',
    'Philosopher': 'Once per game, at night, choose a good character: gain that ability. If this character is in play, '
                   'they are drunk.',
    'Artist': 'Once per game, during the day, privately ask the Storyteller any yes/no question.',
    'Juggler': "On your 1st day, publicly guess up to 5 players' characters. That night, you learn how many you got correct.",
    'Sage': 'If the Demon kills you, you learn that it is 1 of 2 players.',
    'Mutant': 'If you are "mad" about being an Outsider, you might be executed.',
    'Sweetheart': 'When you die, 1 player is drunk from now on.',
    'Barber': 'If you died today or tonight, the Demon may choose 2 players (not another Demon) to swap characters.',
    'Klutz': 'When you learn that you died, publicly choose 1 alive player: if they are evil, your team loses.',
    'Evil Twin': "You & an opposing player know each other. If the good player is executed, evil wins. Good can't win if "
                 'you both live.',
    'Witch': 'Each night, choose a player: if they nominate tomorrow, they die. If just 3 players live, you lose this '
             'ability.',
    'Cerenovus': 'Each night, choose a player & a good character: they are "mad" they are this character tomorrow, or '
                 'might be executed.',
    'Pit-Hag': 'Each night*, choose a player & a character they become (if not in play). If a Demon is made, deaths '
               'tonight are arbitrary.',
    'Fang Gu': 'Each night*, choose a player: they die. The 1st Outsider this kills becomes an evil Fang Gu & you die '
               'instead. [+1 Outsider]',
    'Vigormortis': 'Each night*, choose a player: they die. Minions you kill keep their ability & poison 1 Townsfolk '
                   'neighbour. [-1 Outsider]',
    'No Dashii': 'Each night*, choose a player: they die. Your 2 Townsfolk neighbours are poisoned.',
    'Vortox': 'Each night*, choose a player: they die. Townsfolk abilities yield false info. Each day, if no-one is '
              'executed, evil wins.',
})

# Mixed scripts: characters from several sets. Travellers and other extras on the original sheets are left out.
ECP = Script('ecp', 'Everyone Can Play',
             ['Librarian', 'Clockmaker', 'Grandmother', 'Fortune Teller', 'Empath', 'Monk', 'Undertaker', 'Gambler',
              'Artist', 'Slayer', 'Fool', 'Ravenkeeper', 'Mayor'],
             ['Drunk', 'Recluse', 'Saint', 'Moonchild'],
             ['Baron', 'Poisoner', 'Assassin', "Devil's Advocate", 'Spy', 'Scarlet Woman'],
             ['Imp'],
             first=[('Poisoner', "Devil's Advocate", 'Fortune Teller')],
             other=[('Poisoner', 'Monk', 'Gambler', "Devil's Advocate", 'Imp', 'Assassin'), 'Moonchild', ('Fortune Teller',)],
             first_info=['Librarian', 'Empath', 'Fortune Teller', 'Clockmaker', 'Grandmother', 'Spy'],
             other_info=['Empath', 'Fortune Teller', 'Undertaker', 'Spy'],
             setup=['Drunk', 'Fortune Teller', 'bluffs'], outsider_change={'Baron': (2,)})

CAT = Script('cat', 'Catfishing',
             ['Chef', 'Investigator', 'Grandmother', 'Balloonist', 'Snake Charmer', 'Dreamer', 'Fortune Teller', 'Gambler',
              'Savant', 'Philosopher', 'Cannibal', 'Amnesiac', 'Ravenkeeper'],
             ['Lunatic', 'Drunk', 'Recluse', 'Sweetheart', 'Mutant'],
             ['Godfather', 'Cerenovus', 'Pit-Hag', 'Widow'],
             ['Imp', 'Vigormortis', 'Fang Gu'],
             first=[('Philosopher',), ('Widow', 'Snake Charmer', 'Cerenovus', 'Dreamer', 'Fortune Teller', 'Amnesiac')],
             other=['Cannibal', ('Philosopher',), 'Cannibal',
                    ('Snake Charmer', 'Gambler', 'Cerenovus', 'Pit-Hag', 'Lunatic', 'Amnesiac'), ('Widow',),
                    ('Imp', 'Vigormortis', 'Fang Gu'), ('Godfather',), 'Pit-Hag', ('Dreamer', 'Fortune Teller')],
             first_info=['Chef', 'Investigator', 'Grandmother', 'Godfather', 'Balloonist', 'Dreamer', 'Fortune Teller', 'Amnesiac'],
             other_info=['Balloonist', 'Dreamer', 'Fortune Teller', 'Amnesiac'],
             setup=['Drunk', 'Amnesiac', 'Fortune Teller', 'bluffs', 'Lunatic'],
             outsider_change={'Godfather': (-1, 1), 'Fang Gu': (1,), 'Vigormortis': (-1,), 'Balloonist': (0, 1)})

EXT = Script('ext', 'Extension Cord',
             ['Investigator', 'Pixie', 'Empath', 'Mathematician', 'Dreamer', 'Oracle', 'Monk', 'Huntsman', 'Artist',
              'Fisherman', 'Soldier', 'Cannibal', 'Ravenkeeper'],
             ['Recluse', 'Barber', 'Mutant', 'Damsel', 'Puzzlemaster'],
             ['Poisoner', 'Spy', 'Marionette', 'Boomdandy', 'Scarlet Woman'],
             ['No Dashii'],
             first=[('Poisoner', 'Huntsman'), ('Dreamer',)],
             other=['Cannibal', 'Pixie', ('Poisoner', 'Monk', 'Huntsman', 'No Dashii'), 'Pixie', 'Barber', ('Dreamer',)],
             first_info=['Investigator', 'Pixie', 'Empath', 'Dreamer', 'Mathematician', 'Spy'],
             other_info=['Empath', 'Dreamer', 'Oracle', 'Mathematician', 'Spy'],
             setup=['Marionette', 'Puzzlemaster', 'bluffs'], outsider_change={'Huntsman': (0, 1)})
ABILITY.update({
    'Balloonist': 'Each night, you learn a player of a different character type than last night. [+0 or +1 Outsider]',
    'Cannibal': 'You have the ability of the recently killed executee. If they are evil, you are poisoned until a good player '
                'dies by execution.',
    'Amnesiac': 'You do not know what your ability is. Each day, privately guess what it is: you learn how accurate you are.',
    'Widow': 'On your 1st night, look at the Grimoire & choose a player: they are poisoned. 1 good player knows a Widow is in '
             'play.',
    'Pixie': 'You start knowing 1 in-play Townsfolk. If you were "mad" that you were this character, you gain their ability '
             'when they die.',
    'Huntsman': 'Once per game, at night, choose a living player: the Damsel, if chosen, becomes a not-in-play Townsfolk. '
                '[+the Damsel]',
    'Fisherman': 'Once per game, during the day, visit the Storyteller for some advice to help your team win.',
    'Damsel': 'All Minions know a Damsel is in play. If a Minion publicly guesses you (once), your team loses.',
    'Puzzlemaster': '1 player is drunk, even if you die. If you guess (once) who it is, learn the Demon player, but guess wrong '
                    '& get false info.',
    'Marionette': 'You think you are a good character, but you are not. The Demon knows who you are. [You neighbour the Demon]',
    'Boomdandy': 'If you are executed, all but 3 players die. After a 10 to 1 countdown, the player with the most players '
                 'pointing at them, dies.',
})
SCRIPTS = {'tb': TB, 'bmr': BMR, 'sv': SV, 'ecp': ECP, 'cat': CAT, 'ext': EXT}
EVERY_DEMON = {c for s in SCRIPTS.values() for c in s.demons}
EVERY_EVIL = {c for s in SCRIPTS.values() for c in s.evil}


def kind(character):
    for s in SCRIPTS.values():
        for name, group in (('Townsfolk', s.townsfolk), ('Outsider', s.outsiders), ('Minion', s.minions),
                            ('Demon', s.demons)):
            if character in group:
                return name
    raise KeyError(character)


def is_evil_character(character):
    return kind(character) in ('Minion', 'Demon')


def card(character):
    team = 'evil' if is_evil_character(character) else 'good'
    return f'{character} ({kind(character)}, {team} team): {ABILITY[character]}'


def script_text(script=TB):
    """The character sheet every player and the Storyteller sees."""
    lines = []
    for title, group in [('Townsfolk (good)', script.townsfolk), ('Outsiders (good)', script.outsiders),
                         ('Minions (evil)', script.minions),
                         ('Demon (evil)' if len(script.demons) == 1 else 'Demons (evil)', script.demons)]:
        lines.append(f'{title}:')
        lines += [f'- {c}: {ABILITY[c]}' for c in group]
    lines.append('(* = not on the first night)')
    return '\n'.join(lines)
