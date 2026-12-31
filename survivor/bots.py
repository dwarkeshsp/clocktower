"""Scripted players: random ones that try every legal move, for checking the rules without a model."""
import random
import re
from .world import NAMES, SPOTS


class Dice:
    def __init__(self, seed):
        self.r, self.mates = random.Random(seed), []

    async def act(self, step, text):
        r = self.r
        if m := re.findall(r'vote for: ([^.]*)\.|should win: ([^.]*)\.|between ([^.]*)\. You decide', text):
            can = [n for n in NAMES if n in ''.join(m[-1])]
            return {'vote': r.choice(can), 'expect': r.choice(can), 'confessional': 'dice', 'play_idol_for': r.choice([*can, '']) if 'To play one' in text else ''}
        if step in ('morning', 'afternoon', 'evening'):
            base = {'hold_back': r.random() < .1, 'expect': r.choice(NAMES), 'show_idol_to': r.sample(NAMES, 1), 'give_idol_to': r.choice(NAMES) if r.random() < .1 else ''}
            if r.random() < .4:
                return {**base, 'search': r.randint(1, SPOTS)}
            return {**base, 'messages': [{'to': r.sample(NAMES, 4), 'text': 'Vote with me.'} for _ in range(3)]}
        return {'say': 'I have nothing to hide.', 'confessional': 'dice'}
