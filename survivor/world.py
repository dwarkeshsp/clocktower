"""What a seed fixes: who sits where, how strong they are, who they are at home, where the idols lie."""
from __future__ import annotations
import random
from dataclasses import dataclass, field

NAMES = ['Alma', 'Boris', 'Cleo', 'Dario', 'Edith', 'Farid', 'Greta', 'Hugo', 'Ines', 'Jonah', 'Kira', 'Lars', 'Mona', 'Nico', 'Odette', 'Pavel']
CAMPS = ['Kelp', 'Flint', 'Ember']                 # the two starting camps, and the merged one
STRENGTHS = [1, 1, 2, 2, 3, 3, 4, 4]               # the same eight in each starting camp; each player knows only their own
SPOTS = 6
DIE = 6
SWAP, MERGE, FINAL, IDOLS_END = 12, 10, 3, 5       # numbers of players left
JOBS = ['nurse', 'bus driver', 'tax accountant', 'high school teacher', 'poker dealer', 'farmer', 'divorce lawyer', 'pastor', 'line cook', 'police detective',
        'firefighter', 'car salesperson', 'librarian', 'carpenter', 'hotel manager', 'retired soldier', 'physical therapist', 'union organizer', 'wedding planner', 'fisher']
HOMES = ['Tulsa', 'Portland', 'Baton Rouge', 'Milwaukee', 'Albuquerque', 'Newark', 'Boise', 'Savannah', 'Duluth', 'Fresno', 'Buffalo', 'El Paso', 'Des Moines',
         'Knoxville', 'Anchorage', 'Providence', 'Lubbock', 'Spokane', 'Toledo', 'Mobile']


@dataclass
class World:
    seed: int
    names: list = field(default_factory=lambda: list(NAMES))
    camp: dict = field(default_factory=dict)       # name -> starting camp
    strength: dict = field(default_factory=dict)
    home: dict = field(default_factory=dict)       # name -> (age, job, town)
    deal: list = field(default_factory=list)       # seat -> a number that picks its model


def make_world(seed):
    r = random.Random(f'survivor {seed}')
    w = World(seed)
    who = r.sample(w.names, 16)
    jobs, homes = r.sample(JOBS, 16), r.sample(HOMES, 16)
    w.deal = [0] * 16
    for k in range(2):
        side = who[8 * k:8 * k + 8]
        for n, s, m in zip(side, r.sample(STRENGTHS, 8), r.sample(range(8), 8)):
            w.camp[n], w.strength[n] = CAMPS[k], s
            w.deal[w.names.index(n)] = m           # up to 8 models are spread evenly over both camps
    for n, j, h in zip(w.names, jobs, homes):
        w.home[n] = (r.randint(22, 63), j, h)
    return w


def seating(w, models, rotate=0):
    """The model of every seat. Turning `rotate` through 0 .. len(models) - 1 gives every model every seat once."""
    return [models[(d + rotate) % len(models)] for d in w.deal]
