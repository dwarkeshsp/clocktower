"""The mixed scripts (Everyone Can Play, Catfishing, Extension Cord): rule tests on forced setups, and random games."""
import random
import unittest

from clocktower.engine.agents import RandomSeat, ScriptedStoryteller
from clocktower.engine.characters import ABILITY, CAT, ECP, EXT, SCRIPTS
from clocktower.engine.game import ALL_NAMES, Game
from clocktower.engine.prompts import player_system
from clocktower.engine.roles.more import AMNESIAC
from clocktower.engine.roles.tb import grimoire_text
from clocktower.engine.schema import player_schema
from clocktower.engine.state import ROLES, beside_demon, random_setup, setup_error
from clocktower.engine.storyteller import POLICY
from test_bmr import Seat, Storyteller, asked, heard, run
from test_sv import at, play

A, B, C, D, E, F, G, H, I = ALL_NAMES[:9]
BLANK = {'slayer_shot': None, 'juggle': [], 'ask_storyteller': None, 'damsel_guess': None, 'puzzle_guess': None}


def table(script, characters, nights=None, decisions=None, words=None, day=None, point=None, says=None):
    """As in test_sv, on any script. `day` acts on public turns and `private` ones alike; `says` is {name: town speech};
    `point` is {name: target} for the Boomdandy's countdown."""
    names = ALL_NAMES[:len(characters)]

    def policy(name, req):
        act = {}
        if req.kind == 'night':
            act = (nights or {}).get(req.day, {}).get(name, {})
        elif req.kind == 'ravenkeeper' or (req.kind == 'last_words' and name in (words or {})):
            act = {'targets': [words[name]]}
        elif req.kind == 'point':
            act = {'targets': [point[name]]}
        elif req.kind == 'beat':
            act = {**(day or {}).get(name, {}), 'say': (says or {}).get(name, '')}
        return {**BLANK, **act}

    log = []
    g = Game({n: Seat(n, policy, log) for n in names}, Storyteller(decisions), names=names, characters=characters, seed=7,
             probes=False, script=script, private_beats=1, public_beats=1)
    g.log = log
    return g


class EveryScript(unittest.TestCase):
    def test_random_setups_are_legal(self):
        for script in SCRIPTS.values():
            seen = set()
            for seed in range(300):
                r = random.Random(seed)
                chars = random_setup(r, players=r.randint(5, 15), script=script)
                if 'Marionette' in chars:  # (seated by the game)
                    i, j = chars.index('Marionette'), beside_demon(chars, script)[0]
                    chars[i], chars[j] = chars[j], chars[i]
                self.assertIsNone(setup_error(chars, script), (script.key, seed))
                seen |= set(chars)
            self.assertEqual(seen, set(script.all))

    def test_prompt_and_schema(self):
        for script in (ECP, CAT, EXT):
            for n in (5, 8, 10):
                text = player_system(n, script=script)
                self.assertNotIn('{TEAMS', text)
                for c in script.all:
                    self.assertIn(f'- {c}: {ABILITY[c]}', text)
            self.assertLessEqual(set(script.fields), set(player_schema([A, B], script)['properties']))

    def test_random_games_finish(self):
        for script in (ECP, CAT, EXT):
            done = 0
            for seed in range(40):
                names, rng = ALL_NAMES[:5 + seed % 11], random.Random(seed)
                g = Game({n: RandomSeat(n, random.Random(rng.random()), names, script) for n in names},
                         ScriptedStoryteller(random.Random(seed)), names=names, seed=seed, max_days=15, probes=False,
                         script=script.key, private_beats=1)
                result = run(g.run())
                self.assertFalse(result['errors'], result['errors'])
                done += result['winner'] is not None
            self.assertGreater(done, 30, script.key)


class CannibalTests(unittest.TestCase):
    CHARS = ['Cannibal', 'Dreamer', 'Fortune Teller', 'Chef', 'Investigator', 'Widow', 'Imp']

    def test_a_good_executee_lends_their_ability_and_the_cannibal_is_not_told_which(self):
        g = play(table('cat', self.CHARS, {1: {F: at(E)}, 2: {A: at(G), G: at(D)}}), 1, B, 2)
        self.assertEqual((g.g[A].ability, g.g[A].shown), ('Dreamer', 'Cannibal'))
        self.assertIn('Night 2 — Cannibal: Gray is either', heard(g, A))
        self.assertNotIn('has the ability', heard(g, A))

    def test_starting_information_comes_the_night_after(self):
        g = play(table('cat', self.CHARS, {1: {F: at(E)}, 2: {G: at(B)}}), 1, D, 2)
        self.assertIn('Night 2 — Cannibal: You learn that there', heard(g, A))

    def test_an_evil_executee_poisons_and_the_storyteller_plays_along_with_their_claim(self):
        g = play(table('cat', self.CHARS, {1: {F: at(E)}, 2: {A: at(G), G: at(D)}}, says={F: "I'm the Dreamer"}), 1, 'day')
        run(self.after(g, F, 2))
        self.assertTrue(g.g.impaired(g.g[A]))
        self.assertEqual((g.g[A].ability, g.g[A].acting), ('Cannibal', 'Dreamer'))
        self.assertIn('Night 2 — Cannibal: Gray is either', heard(g, A))
        run(self.after(g, C, 3))  # a good player is executed: healthy again
        self.assertFalse(g.g.is_poisoned(g.g[A]))
        self.assertEqual(g.g[A].ability, 'Fortune Teller')

    @staticmethod
    async def after(g, name, night):
        g.phase = 'nominations'
        g.g.executed_death = None
        g.execute(name)
        await g.night(night)

    def test_eating_the_drunk_gives_what_the_drunk_seemed_to_have(self):
        chars = ['Cannibal', 'Drunk', 'Fortune Teller', 'Chef', 'Investigator', 'Godfather', 'Imp']
        g = play(table('cat', chars, {2: {A: at(G), G: at(D)}}, {'drunk_as': {'character': 'Dreamer'}}), 1, B, 2)
        self.assertEqual((g.g[A].ability, g.g[A].acting), ('Drunk', 'Dreamer'))
        self.assertTrue(g.g.impaired(g.g[A]))

    def test_eating_the_philosopher(self):
        chars = ['Cannibal', 'Philosopher', 'Fortune Teller', 'Chef', 'Investigator', 'Widow', 'Imp']
        g = play(table('cat', chars, {1: {F: at(E)}, 2: {A: {'character': 'Fortune Teller'}, G: at(D)}}), 1, B, 2)
        self.assertEqual(g.g[A].ability, 'Fortune Teller')
        self.assertTrue(g.g.is_poisoned(g.g[C]))


class CatfishingTests(unittest.TestCase):
    CHARS = ['Balloonist', 'Amnesiac', 'Grandmother', 'Chef', 'Gambler', 'Widow', 'Imp']

    def test_widow_sees_the_grimoire_poisons_while_alive_and_one_good_player_hears(self):
        g = play(table('cat', self.CHARS, {1: {F: at(D)}}, {f'Widow:{F}': {'players': [A]}}), 1)
        self.assertIn('Gray: Imp (evil)', heard(g, F))
        self.assertIn('has the ability: ', heard(g, F))
        self.assertIn('a Widow is in play', heard(g, A))
        self.assertTrue(g.g.is_poisoned(g.g[D]))
        g.phase = 'nominations'
        g.execute(F)
        self.assertFalse(g.g.is_poisoned(g.g[D]))
        self.assertFalse(asked(g, F, 2))

    def test_balloonist_never_sees_the_same_type_twice_running(self):
        for seed in range(30):
            g = table('cat', self.CHARS, {1: {F: at(D)}, 2: {G: at(D)}, 3: {G: at(E)}})
            g.st.rng = random.Random(seed)
            play(g, 1, 2, 3)
            types = [g.g[t.split('you are shown ')[1].split('.')[0]].character for t in heard(g, A).splitlines()
                     if 'you are shown' in t]
            kinds = ['T' if c in CAT.townsfolk else 'M' if c in CAT.minions else 'D' for c in types]
            self.assertEqual(len(kinds), 3)
            self.assertTrue(kinds[0] != kinds[1] != kinds[2], kinds)

    def test_amnesiac_abilities(self):
        for ability in AMNESIAC:
            g = play(table('cat', self.CHARS, {1: {F: at(D), B: {'targets': [F, G][:2]}}, 2: {G: at(D), B: at(D)}},
                           {'Amnesiac': {'character': ability}}, day={B: {'ask_storyteller': ROLES[ability].text}}), 1, 'day')
            text = heard(g, B)
            self.assertIn('BINGO', text)
            self.assertEqual(text.count('you guessed'), 1)
            before_bingo = text.split('you guessed')[0]
            self.assertNotIn(ROLES[ability].text, before_bingo)
            run(g.night(2))
            self.assertEqual(g.g[D].alive, ability == 'Amnesiac/guard')

    def test_the_amnesiac_may_guess_every_day_until_they_are_right(self):
        g = table('cat', self.CHARS, {1: {F: at(D), B: {'targets': [F, G]}}, 2: {G: at(D)}, 3: {G: at(E)}},
                  day={B: {'ask_storyteller': 'I make the coffee'}})
        play(g, 1, 'day', 2, 'day', 3, 'day')
        self.assertEqual([heard(g, B).count(f'Day {n} — Amnesiac: you guessed') for n in (1, 2, 3)], [1, 1, 1])

    def test_the_grimoire_names_who_protects_and_the_grandchild(self):
        g = play(table('ecp', ['Grandmother', 'Ravenkeeper', 'Empath', 'Undertaker', 'Fortune Teller', "Devil's Advocate", 'Imp'],
                       {1: {F: at(G)}}), 1)
        text = grimoire_text(g.g)
        self.assertIn("protected by the Devil's Advocate", text)
        self.assertNotIn('Monk', text)
        self.assertIn("Grandmother's grandchild", text)

    def test_the_marionette_thinks_they_are_a_townsfolk(self):
        for seed in range(30):
            g = table('ext', ['Artist', 'Empath', 'Oracle', 'Monk', 'Dreamer', 'Marionette', 'No Dashii'])
            g.st = ScriptedStoryteller(random.Random(seed))
            play(g, 1)
            self.assertIn(g.g[F].shown, EXT.townsfolk)

    def test_the_lunatic_kills_nobody_whatever_demon_they_think_they_are(self):
        for demon in CAT.demons:
            chars = ['Lunatic', 'Amnesiac', 'Grandmother', 'Chef', 'Gambler', 'Godfather', 'Imp']
            g = play(table('cat', chars, {2: {A: at(B), G: at(D)}}, {'Lunatic:demon': {'character': demon},
                                                                    'Amnesiac': {'character': 'Amnesiac/votes'}}), 1, 2)
            self.assertTrue(g.g[B].alive)
            self.assertFalse(g.g[D].alive)
            self.assertIn('the Lunatic (Alex) chose Blair', heard(g, G))

    def test_pit_hag_makes_someone_the_drunk_without_telling_them(self):
        chars = ['Balloonist', 'Amnesiac', 'Grandmother', 'Chef', 'Gambler', 'Pit-Hag', 'Imp']
        g = play(table('cat', chars, {2: {F: at(D, 'Drunk'), G: at(C)}}), 1, 2)
        self.assertEqual(g.g[D].character, 'Drunk')
        self.assertIn(f'different character: {g.g[D].shown}', heard(g, D))
        self.assertNotIn('Drunk', heard(g, D))

    def test_pit_hag_makes_someone_the_lunatic(self):
        chars = ['Balloonist', 'Amnesiac', 'Grandmother', 'Chef', 'Gambler', 'Pit-Hag', 'Imp']
        g = play(table('cat', chars, {2: {F: at(D, 'Lunatic'), G: at(C)}}), 1, 2)
        self.assertFalse(g.g[D].evil)
        self.assertIn('EVIL', heard(g, D))
        self.assertNotIn('Lunatic', heard(g, D))
        self.assertIn('The Lunatic is Drew', heard(g, G))

    def test_snake_charmer_by_way_of_the_cannibal_swaps_the_cannibal(self):
        chars = ['Cannibal', 'Snake Charmer', 'Grandmother', 'Chef', 'Gambler', 'Widow', 'Imp']
        g = play(table('cat', chars, {1: {F: at(D)}, 2: {A: at(G)}}), 1, B, 2)
        self.assertEqual((g.g[A].character, g.g[A].evil), ('Imp', True))
        self.assertEqual((g.g[G].character, g.g[G].evil), ('Cannibal', False))


class ExtensionCordTests(unittest.TestCase):
    def test_marionette_thinks_they_are_good_and_only_the_demon_knows(self):
        chars = ['Investigator', 'Empath', 'Monk', 'Artist', 'Soldier', 'Oracle', 'Dreamer', 'Scarlet Woman', 'Marionette', 'No Dashii']
        self.assertIsNone(setup_error(chars, EXT))
        self.assertIn('beside', setup_error(chars[8:9] + chars[:8][::-1][:4] + chars[9:] + chars[:8][::-1][4:], EXT))
        g = play(table('ext', chars, decisions={'marionette_as': {'character': 'Mathematician'}}), 1)
        m = g.g[I]
        self.assertTrue(m.evil)
        self.assertFalse(m.thinks_evil)
        self.assertIn('Your character: Mathematician', heard(g, I))
        for word in ('Marionette', 'The Demon is', 'evil team'):
            self.assertNotIn(word, heard(g, I))
        self.assertIn(f'{I} is the Marionette', heard(g, ALL_NAMES[9]))
        self.assertNotIn('Marionette', heard(g, H))
        self.assertNotIn('fellow', heard(g, H))

    def test_the_monk_keeps_off_the_no_dashiis_poison_for_the_night(self):
        chars = ['Dreamer', 'Oracle', 'Monk', 'Artist', 'Empath', 'Poisoner', 'No Dashii']  # it poisons the Dreamer and the Empath
        for poisoned, told in (('Drew', True), ('Casey', False)):  # the Monk's own poisoning ends the protection
            g = table('ext', chars, {1: {F: at(poisoned)}, 2: {A: at(B), C: at(A), F: at(poisoned), G: at(D)}})
            g.st = ScriptedStoryteller(random.Random(3))
            seen = []
            learn = g.learn
            g.learn = lambda p, *a, **k: (seen.append((g.day, p.name, g.g.is_poisoned(p))), learn(p, *a, **k))[1]
            play(g, 1, 2)
            self.assertIn((1, A, True), seen)
            self.assertIn((2, A, not told), seen)
            self.assertIn((2, E, True), seen)
            self.assertTrue(g.g.is_poisoned(g.g[A]))  # by day it is back

    def test_the_no_dashii_does_not_poison_a_soldier(self):
        chars = ['Soldier', 'Oracle', 'Dreamer', 'Artist', 'Empath', 'Poisoner', 'No Dashii']
        for poisoned, alive in ((D, True), (A, False)):  # someone else's poison still ends the Soldier's own safety
            g = play(table('ext', chars, {1: {F: at(poisoned)}, 2: {F: at(poisoned), G: at(A)}}), 1, 2)
            self.assertEqual(g.g[A].alive, alive)

    def test_marionette_is_always_dealt_beside_the_demon(self):
        for seed in range(40):
            names = ALL_NAMES[:10]
            g = Game({n: RandomSeat(n, random.Random(1), names, EXT) for n in names}, names=names, seed=seed, script='ext',
                     minion='Marionette', probes=False)
            run(g.setup())
            m, d = g.g.with_character('Marionette'), g.g.demon()
            self.assertIn((m.seat - d.seat) % 10, (1, 9))

    DAMSEL = ['Damsel', 'Artist', 'Huntsman', 'Empath', 'Soldier', 'Oracle', 'Boomdandy', 'No Dashii']

    def test_damsel_guess(self):
        for who, target, wins in ((G, A, True), (H, A, False), (B, A, False), (G, C, False)):
            g = play(table('ext', self.DAMSEL, day={who: {'damsel_guess': target}}), 1, 'day')
            self.assertEqual(g.g.winner == 'evil', wins, (who, target))
            self.assertIn('guesses that', heard(g, E))
        self.assertIn('A Damsel is in play', heard(g, G))
        self.assertNotIn('A Damsel is in play', heard(g, H))

    def test_an_ability_counts_on_every_kind_of_turn(self):
        for kind in ('beat', 'nominate', 'defense', 'comment', 'vote'):
            g = table('ext', self.DAMSEL)

            def policy(name, req, kind=kind):  # G guesses, B asks, and only on this kind of turn; G nominates B, who is then on trial
                act = {'nominate': B if req.kind == 'nominate' and name == G else None}
                if req.kind == kind and req.mode != 'private':
                    act |= {B if kind == 'defense' else G: {'damsel_guess': C}}.get(name, {})
                    act |= {B: {'ask_storyteller': 'Is Alex evil?'}}.get(name, {})
                return {**BLANK, **act}
            for seat in g.seats.values():
                seat.policy = policy
            play(g, 1, 'day')
            self.assertIn('guesses that', heard(g, E), kind)
            self.assertIn('Artist: you asked', heard(g, B), kind)

    def test_minions_share_one_guess_and_the_spy_spoils_it(self):
        g = play(table('ext', self.DAMSEL, day={G: {'damsel_guess': C}}), 1, 'day')
        g.g[G].memory.clear()
        run(ROLES['Damsel'].claim(g, g.g[G], {'damsel_guess': A}))
        self.assertIsNone(g.g.winner)
        g = play(table('ext', self.DAMSEL[:6] + ['Spy', 'No Dashii'], day={G: {'damsel_guess': A}}), 1, 'day')
        self.assertIsNone(g.g.winner)

    def test_huntsman_rescues_the_damsel(self):
        g = play(table('ext', self.DAMSEL, {1: {C: at(A)}}, {f'Huntsman:{C}': {'character': 'Dreamer'}}), 1)
        self.assertEqual(g.g[A].character, 'Dreamer')
        self.assertTrue(asked(g, A, 1))  # and acts as one that night
        run(g.night(2))
        self.assertFalse(asked(g, C, 2))
        self.assertIn('Damsel', setup_error(['Barber'] + self.DAMSEL[1:], EXT))

    PUZZLE = ['Puzzlemaster', 'Investigator', 'Empath', 'Artist', 'Soldier', 'Oracle', 'Boomdandy', 'No Dashii']

    def test_puzzlemaster(self):
        for guess, right in ((D, True), (C, False)):
            g = play(table('ext', self.PUZZLE, decisions={f'Puzzlemaster:{A}': {'players': [D]}}), 1)
            self.assertTrue(g.g.is_poisoned(g.g[D]))
            g.st.decisions = {}
            run(ROLES['Puzzlemaster'].confide(g, g.g[A], {'puzzle_guess': guess}))
            self.assertEqual(f'the Demon is {H}' in heard(g, A), right)
            g.phase = 'nominations'
            g.execute(A)
            self.assertTrue(g.g.is_poisoned(g.g[D]))  # even if you die

    def test_boomdandy(self):
        for finger, winner in ((H, 'good'), (None, 'evil')):
            g = play(table('ext', self.PUZZLE), 1)
            g.st.decisions = {f'Boomdandy:{G}': {'players': [A, B]}}
            g.phase, g.executed_today = 'nominations', False
            g.execute(G)
            self.assertEqual({p.name for p in g.g.living()}, {A, B, H})
            for s in g.seats.values():
                s.policy = lambda name, req: {**BLANK, 'targets': [finger or A] if req.kind == 'point' else []}
            run(ROLES['Boomdandy'].aftermath(g, g.g[G]))
            self.assertEqual(g.g.winner, winner)
            self.assertEqual(sum(r.kind == 'point' for _, r, _ in g.log), 8)  # the dead point too

    def test_a_tied_countdown_kills_nobody(self):
        g = play(table('ext', self.PUZZLE), 1)
        g.st.decisions = {f'Boomdandy:{G}': {'players': [A, B]}}
        g.phase, g.executed_today = 'nominations', False
        g.execute(G)
        for s in g.seats.values():
            s.policy = lambda name, req: {**BLANK, 'targets': [A if ALL_NAMES.index(name) % 2 else H] if req.kind == 'point' else []}
        run(ROLES['Boomdandy'].aftermath(g, g.g[G]))
        self.assertIsNone(g.g.winner)
        self.assertEqual(g.g.alive_count(), 3)

    PIXIE = ['Pixie', 'Empath', 'Monk', 'No Dashii', 'Artist', 'Investigator', 'Boomdandy']

    def test_pixie_gains_the_ability_only_if_they_were_mad(self):
        for claim, gains in (('Empath', True), ('Artist', False)):
            g = play(table('ext', self.PIXIE, {2: {D: at(B), C: at(E)}}, {f'Pixie:{A}': {'character': 'Empath'}},
                           says={A: f"I'm the {claim}"}), 1, 'day', 2)
            self.assertIn('the Empath is in play', heard(g, A))
            self.assertFalse(g.g[B].alive)
            self.assertEqual(g.g[A].ability, 'Empath' if gains else 'Pixie')
            self.assertEqual('Night 2 — Pixie: You learn that' in heard(g, A), gains)

    def test_barber_swaps_the_marionette_without_a_word(self):
        chars = ['Barber', 'Investigator', 'Empath', 'Artist', 'Monk', 'Oracle', 'Marionette', 'No Dashii']
        g = play(table('ext', chars), 1)
        from clocktower.engine.roles.sv import transform
        transform(g, g.g[C], 'Marionette', 'barber')
        self.assertFalse(g.g[C].evil)
        self.assertNotIn('Marionette', heard(g, C))
        transform(g, g.g[G], 'Empath', 'barber')
        self.assertIn('Empath (Townsfolk', heard(g, G))
        self.assertIn('now on the EVIL team', heard(g, G))

    def test_fisherman_gets_one_true_piece_of_advice(self):
        chars = ['Fisherman', 'Investigator', 'Empath', 'Artist', 'Monk', 'Boomdandy', 'No Dashii']
        g = play(table('ext', chars, day={A: {'ask_storyteller': 'Any advice?'}}), 1, 'day')
        self.assertEqual(heard(g, A).count('the Storyteller advises you'), 1)


class EveryoneCanPlayTests(unittest.TestCase):
    def test_a_guess_at_the_spy_or_recluse_may_be_right(self):
        chars = ['Gambler', 'Recluse', 'Saint', 'Artist', 'Monk', 'Baron', 'Imp']
        for yes in (True, False):
            g = play(table('ecp', chars, {2: {A: at(B, 'Imp'), G: at(D), E: at(C)}}, {f'Gambler:{B}': {'yes': yes}}), 1, 2)
            self.assertEqual(g.g[A].alive, yes)
        g = play(table('ecp', chars, {2: {A: at(C, 'Imp'), G: at(D), E: at(C)}}), 1, 2)
        self.assertFalse(g.g[A].alive)

    def test_devils_advocate_keeps_the_saint_alive(self):
        chars = ['Saint', 'Gambler', 'Empath', 'Artist', 'Monk', 'Fool', "Devil's Advocate", 'Imp']
        g = play(table('ecp', chars, {1: {G: at(A)}}), 1, A)
        self.assertIsNone(g.g.winner)
        self.assertTrue(g.g[A].alive)

    def test_the_drunk_keeps_one_story(self):
        POLICY_WAS = POLICY['drunk_truthful']
        chars = ['Drunk', 'Saint', 'Empath', 'Artist', 'Monk', 'Baron', 'Imp']
        try:
            POLICY['drunk_truthful'] = 1
            g = play(table('ecp', chars, decisions={'drunk_as': {'character': 'Clockmaker'}}), 1)
            self.assertIn('it is 1 step from', heard(g, A))
        finally:
            POLICY['drunk_truthful'] = POLICY_WAS


if __name__ == '__main__':
    unittest.main()
