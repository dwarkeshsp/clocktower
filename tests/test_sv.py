"""Sects & Violets: rule tests on forced setups, and random games as an engine check."""
import random
import re
import unittest
from unittest import mock
from collections import Counter

from clocktower.engine.agents import RandomSeat, ScriptedStoryteller
from clocktower.engine.characters import SV, TB, BMR
from clocktower.engine.game import ALL_NAMES, Game
from clocktower.llm import Reply
from clocktower.engine.prompts import player_system
from clocktower.engine.referee import ModelReferee, PatternReferee
from clocktower.engine.roles.sv import a_false_evil, vortox
from clocktower.engine.schema import player_schema
from clocktower.engine.state import random_setup, setup_error
from clocktower.engine.storyteller import POLICY
from test_bmr import Seat, Storyteller, alive, asked, heard, run

A, B, C, D, E, F, G, H = ALL_NAMES[:8]
FILL = ['Flowergirl', 'Town Crier', 'Oracle', 'Juggler']


def table(characters, nights=None, decisions=None, words=None, day=None):
    """A game with these characters in seating order. `nights` is {night: {name: action}}, `words` the choices
    of players whose death is announced, `day` {name: action} on every public turn."""
    names = ALL_NAMES[:len(characters)]
    blank = {'juggle': [], 'ask_storyteller': None}

    def policy(name, req):
        if req.kind == 'night':
            return {**blank, **(nights or {}).get(req.day, {}).get(name, {})}
        if req.kind == 'last_words' and name in (words or {}):
            return {'targets': [words[name]]}
        if req.kind in ('beat', 'comment'):
            return {**blank, **(day or {}).get(name, {})}

    log = []
    g = Game({n: Seat(n, policy, log) for n in names}, Storyteller(decisions), names=names, characters=characters, seed=7,
             probes=False, script='sv', private_beats=1, public_beats=1)
    g.log = log
    return g


def play(g, *steps):
    """Setup, then: an int plays that night, a name executes that player, ('nominate', x, y) nominates, and
    'day' plays the whole day."""
    async def go():
        await g.setup()
        for s in steps:
            if isinstance(s, int):
                await g.night(s)
            elif s == 'day':
                await g.daytime(g.day)
            elif isinstance(s, tuple):
                g.phase = 'nominations'
                g.nominated(*s[1:])
            else:
                g.phase, g.executed_today = 'nominations', False
                g.execute(s)
                if not g.g.winner:
                    await g.last_words(g.died_today)
    run(go())
    return g


def at(target, character=None):
    return {'targets': [target], 'character': character}


def seven(first, minion, demon):
    return [first, *FILL, minion, demon]


class SetupTests(unittest.TestCase):
    def test_setup_prompt_and_schema(self):
        self.assertIsNone(setup_error(seven('Sage', 'Witch', 'Vortox'), SV))
        self.assertIsNone(setup_error(['Mutant', *FILL, 'Witch', 'Fang Gu'], SV))
        self.assertIn('Outsiders', setup_error(seven('Sage', 'Witch', 'Fang Gu'), SV))
        for seed in range(200):
            r = random.Random(seed)
            self.assertIsNone(setup_error(random_setup(r, players=r.randint(5, 15), script=SV), SV), seed)
        text = player_system(10, script=SV)
        for c in SV.all:
            self.assertIn(f'- {c}:', text)
        for c in [c for c in TB.all + BMR.all if c != 'Drunk'] + ['{TEAMS', '{{']:
            self.assertNotIn(c, text)
        self.assertLessEqual({'character', 'juggle', 'ask_storyteller'}, set(player_schema([A, B], SV)['properties']))

    def test_random_games_finish_and_swaps_never_lose_a_character(self):
        done = 0
        for seed in range(66):
            names = ALL_NAMES[:5 + seed % 11]
            rng = random.Random(seed)
            g = Game({n: RandomSeat(n, random.Random(rng.random()), names, SV) for n in names},
                     ScriptedStoryteller(random.Random(seed)), names=names, seed=seed, max_days=15, probes=False,
                     script='sv', demon=SV.demons[seed % 4])
            result = run(g.run())
            self.assertFalse(result['errors'], result['errors'])
            done += result['winner'] is not None
        self.assertGreater(done, 50)


class InformationTests(unittest.TestCase):
    def test_clockmaker_flowergirl_town_crier_and_oracle(self):
        chars = ['Town Crier', 'Clockmaker', 'Flowergirl', 'Oracle', 'Witch', 'Sage', 'Vigormortis']
        g = play(table(chars, {1: {E: at(A)}, 2: {E: at(A), G: at(F)}}), 1)
        self.assertIn('it is 2 steps from', heard(g, B))
        g.today = {'demon_voted': True, 'minion_nominated': False}
        play_on = [('execute', E), ('night', 2)]

        async def go():
            for what, x in play_on:
                g.execute(x) if what == 'execute' else await g.night(x)
        run(go())
        self.assertIn('a Demon voted today', heard(g, C))
        self.assertIn('a Minion did not nominate today', heard(g, A))
        self.assertIn('1 of the dead players is evil', heard(g, D))

    def test_no_dashii_poisons_its_townsfolk_neighbours_past_others(self):
        g = play(table(['Sage', 'Oracle', 'Juggler', 'Seamstress', 'Artist', 'Witch', 'No Dashii']), 1)
        self.assertEqual({p.name for p in g.g.players if g.g.is_poisoned(p)}, {A, E})  # Alex, and Ellis past the Witch
        g.g.die(g.g[A])
        self.assertIn(A, g.g.impaired_names())  # the dead still count
        g.g.die(g.g[G])
        self.assertEqual(g.g.impaired_names(), set())

    def test_vortox_makes_townsfolk_information_false_and_punishes_a_day_without_an_execution(self):
        for seed in range(30):
            g = table(['Clockmaker', 'Dreamer', 'Town Crier', 'Oracle', 'Mathematician', 'Witch', 'Vortox'], {1: {B: at(G)}})
            g.st.rng = random.Random(seed)
            play(g, 1)
            self.assertTrue(vortox(g.g))
            self.assertNotIn('it is 1 step from', heard(g, A))
            self.assertNotIn('Vortox.', heard(g, B).split('Dreamer:')[-1])
        g = play(table(seven('Sage', 'Witch', 'Vortox')), 1, 'day')
        self.assertEqual(g.g.winner, 'evil')
        g = play(table(seven('Sage', 'Witch', 'Vortox')), 1, A)
        self.assertIsNone(g.g.winner)

    def test_savant_hears_one_truth_and_one_lie_every_day(self):
        g = play(table(seven('Savant', 'Witch', 'Vigormortis'), {2: {G: at(B)}, 3: {G: at(C)}}), 1, 2, 3)
        self.assertEqual(heard(g, A).count('tells you two things'), 3)
        self.assertEqual(len(set(g.g[A].memory['said'])), 6)

    def test_juggler_counts_first_day_guesses(self):
        right = [{'player': G, 'character': 'Vigormortis'}, {'player': F, 'character': 'Witch'}, {'player': A, 'character': 'Klutz'}]
        g = play(table(seven('Sage', 'Witch', 'Vigormortis'), {2: {G: at(B)}}, day={E: {'juggle': right}, A: {'juggle': right}}),
                 1, 'day', 2)
        self.assertIn('you got 2 of your 3 guesses right', heard(g, E))
        self.assertNotIn('you got', heard(g, A))
        self.assertEqual(sum(e['kind'] == 'juggle' for e in g.events), 2)

    def test_sage_and_seamstress_and_artist(self):
        g = play(table(['Sage', 'Seamstress', 'Artist', 'Oracle', 'Dreamer', 'Witch', 'Vigormortis'],
                       {1: {B: {'targets': [F, G]}}, 2: {G: at(A), E: at(F)}},
                       day={C: {'ask_storyteller': f'{G} is evil'}, D: {'ask_storyteller': f'{G} is evil'}}), 1, 'day', 2)
        self.assertIn(G, heard(g, A).split('it is either')[1])
        self.assertIn('are on the same team', heard(g, B))
        self.assertIn('The Storyteller says: YES', heard(g, C))
        self.assertNotIn('The Storyteller says', heard(g, D))
        self.assertIn('or the Witch.', heard(g, E))

    def test_mathematician_counts_what_went_wrong(self):
        g = play(table(['Mathematician', 'Snake Charmer', 'Sage', 'Oracle', 'Juggler', 'Witch', 'Vigormortis'],
                       {1: {B: at(A)}}), 1)
        self.assertIn("0 players' abilities have", heard(g, A))
        g = table(['Mathematician', 'Snake Charmer', 'Sage', 'Oracle', 'Juggler', 'Witch', 'Vigormortis'], {2: {B: at(G), G: at(C)}})

        async def go():
            await g.setup()
            await g.night(1)
            g.g.add_effect('drunk', B)
            await g.night(2)
        run(go())
        self.assertIn("1 player's ability has", heard(g, A))
        self.assertEqual(g.g[G].character, 'Vigormortis')

    def test_a_poisoned_flowergirl_is_not_told_of_votes_nobody_cast(self):
        for seed in range(30):
            g = table(['Flowergirl', 'Oracle', 'Town Crier', 'Sage', 'Artist', 'Witch', 'Vigormortis'], {2: {G: at(D)}})
            g.st = ScriptedStoryteller(random.Random(seed))
            play(g, 1)
            g.g.add_effect('poisoned', A)
            run(g.night(2))
            self.assertIn('a Demon did not vote today', heard(g, A))
            self.assertIn('a Minion did not nominate today', heard(g, C))

    def test_the_dreamer_is_shown_what_an_evil_player_claims(self):
        shown = 0
        for seed in range(40):
            g = table(['Dreamer', 'Oracle', 'Town Crier', 'Sage', 'Artist', 'Witch', 'Vigormortis'], {2: {A: at(G), G: at(D)}},
                      day={G: {'say': "I'm the Juggler"}})
            g.st = ScriptedStoryteller(random.Random(seed))
            play(g, 1, 'day', 2)
            shown += 'Gray is either the Juggler or the Vigormortis' in heard(g, A)
        self.assertTrue(30 <= shown <= 40, shown)  # (0.95 of the time: POLICY['lie_backs_evil'])

    def test_a_lie_backs_up_who_evil_players_claim_to_be(self):
        """Three guesses are right; had the evil players been who they claim, five would have been."""
        told = []
        for seed in range(40):
            g = table(['Juggler', 'Oracle', 'Town Crier', 'Sage', 'Artist', 'Witch', 'Vigormortis'], {2: {G: at(D)}},
                      day={A: {'juggle': [{'player': B, 'character': 'Oracle'}, {'player': C, 'character': 'Town Crier'},
                                          {'player': E, 'character': 'Artist'}, {'player': F, 'character': 'Dreamer'},
                                          {'player': G, 'character': 'Flowergirl'}]},
                           F: {'say': "I'm the Dreamer"}, G: {'say': "I'm the Flowergirl"}})
            g.st = ScriptedStoryteller(random.Random(seed))
            play(g, 1, 'day')
            g.g.add_effect('poisoned', A)
            real = [(p.character, p.team) for p in g.g.players]
            run(g.night(2))
            self.assertEqual([(p.character, p.team) for p in g.g.players], real)  # the false world was only imagined
            self.assertEqual({F: g.g.covers[F], G: g.g.covers[G]}, {F: 'Dreamer', G: 'Flowergirl'})
            told.append(int(re.search(r'Night 2 — Juggler: .*?(\d)', heard(g, A))[1]))
        self.assertGreaterEqual(sum(k > 3 for k in told), 20, told)


    def test_the_sage_is_not_shown_a_dead_player_beside_the_demon(self):
        for seed in range(20):
            g = table(['Sage', 'Oracle', 'Town Crier', 'Juggler', 'Artist', 'Witch', 'Vigormortis'], {2: {G: at(A)}})
            g.st = ScriptedStoryteller(random.Random(seed))

            async def go():
                await g.setup()
                await g.night(1)
                for x in (B, C, D):
                    g.g[x].alive = False
                await g.night(2)
            run(go())
            told = next(t for t in heard(g, A).split('\n') if 'the Demon killed you' in t)
            self.assertIn(E, told)
            self.assertIn(G, told)

    def test_asking_about_the_same_player_again_gets_the_same_lie(self):
        for seed in range(20):
            g = table(['Dreamer', 'Oracle', 'Town Crier', 'Sage', 'Artist', 'Witch', 'Vigormortis'],
                      {1: {A: at(B)}, 2: {A: at(B), G: at(D)}, 3: {A: at(B), G: at(E)}})
            g.st = ScriptedStoryteller(random.Random(seed))
            lies = []
            learn = g.learn
            g.learn = lambda p, choice, *a, **kw: (lies.append(learn(p, choice, *a, **kw)) if p.name == A else learn(p, choice, *a, **kw)) or lies[-1]
            with mock.patch.dict(POLICY, poisoned_false=1):
                async def go():
                    await g.setup()
                    g.g.add_effect('poisoned', A)
                    for n in (1, 2, 3):
                        await g.night(n)
                run(go())
            self.assertEqual(len(lies), 3)
            self.assertEqual(lies[0], lies[1])
            self.assertEqual(lies[1], lies[2])


class ChangeTests(unittest.TestCase):
    def test_snake_charmer_swaps_with_the_demon(self):
        g = play(table(seven('Snake Charmer', 'Witch', 'Vigormortis'), {1: {A: at(G)}, 2: {A: at(B)}}), 1, 2)
        self.assertEqual((g.g[A].character, g.g[A].evil), ('Vigormortis', True))
        self.assertEqual((g.g[G].character, g.g[G].evil), ('Snake Charmer', False))
        self.assertIn(G, g.g.impaired_names())
        self.assertNotIn(B, alive(g))  # the new Demon kills on night 2
        self.assertIn('You are now on the EVIL team', heard(g, A))
        self.assertEqual({c['cause'] for c in g.changes}, {'snake charmer'})

    def test_fang_gu_jumps_to_the_first_outsider_only(self):
        g = play(table(['Klutz', *FILL, 'Witch', 'Fang Gu'], {2: {G: at(A)}, 3: {A: at(B)}}), 1, 2, 3)
        self.assertEqual((g.g[A].character, g.g[A].evil), ('Fang Gu', True))
        self.assertEqual(alive(g), {A, C, D, E, F})
        self.assertIsNone(g.g.winner)

    def test_pit_hag_changes_character_but_not_team(self):
        g = play(table(seven('Sage', 'Pit-Hag', 'Vigormortis'), {2: {F: at(A, 'Dreamer'), G: at(B)}, 3: {A: at(C), F: at(C, 'Dreamer')}}), 1, 2, 3)
        self.assertEqual((g.g[A].character, g.g[A].evil, g.g[C].character), ('Dreamer', False, 'Town Crier'))
        self.assertEqual(len(asked(g, A, 3)), 1)

    def test_pit_hag_demon_makes_deaths_the_storytellers(self):
        for seed in range(30):
            g = table(seven('Sage', 'Pit-Hag', 'Vigormortis'), {2: {F: at(F, 'Vortox'), G: at(A)}})
            g.st.rng = random.Random(seed)
            play(g, 1, 2)
            self.assertIsNone(g.g.winner)
            self.assertTrue(g.g[F].evil)
            self.assertGreaterEqual(sum(p.alive for p in g.g.players), 5)
            self.assertFalse([e for e in g.events if e['kind'] == 'death' and e['data']['cause'] == 'demon'])

    def test_barber_lets_the_demon_swap_two_characters(self):
        chars = ['Barber', *FILL, 'Witch', 'Fang Gu']
        nights = {2: {G: {'targets': [F, G]}}}
        g = play(table(chars, nights), 1, A, 2)
        self.assertEqual((g.g[F].character, g.g[G].character), ('Fang Gu', 'Witch'))
        self.assertTrue(g.g[F].evil and g.g[G].evil)

    def test_philosopher_gains_an_ability_and_makes_its_owner_drunk(self):
        chars = ['Philosopher', 'Oracle', 'Town Crier', 'Flowergirl', 'Juggler', 'Witch', 'Vigormortis']
        g = play(table(chars, {1: {A: {'character': 'Clockmaker'}}}), 1)
        self.assertIn('Night 1 — Clockmaker: it is 1 step', heard(g, A))
        g = play(table(chars, {1: {A: {'character': 'Oracle'}}, 2: {G: at(C)}, 3: {G: at(A)}}), 1, 2)
        self.assertIn(B, g.g.impaired_names())
        self.assertIn('Oracle: 0 of the dead', heard(g, A))
        run(g.night(3))
        self.assertNotIn(B, g.g.impaired_names())  # sober again once the Philosopher dies

    def test_vigormortis_minion_keeps_its_ability(self):
        g = play(table(seven('Sage', 'Witch', 'Vigormortis'), {2: {G: at(F), F: at(A)}, 3: {F: at(B), G: at(C)}},
                       {'Vigormortis:Frankie': {'players': [E]}}), 1, 2, 3, ('nominate', B, G))
        self.assertIn(E, g.g.impaired_names())
        self.assertEqual(len(asked(g, F, 3)), 1)
        self.assertNotIn(B, alive(g))  # cursed by the dead Witch
        g.g.die(g.g[G])
        self.assertFalse(g.g.active(g.g[F]))
        self.assertNotIn(E, g.g.impaired_names())


class DayTests(unittest.TestCase):
    TWINS = {'Evil Twin:Frankie': {'players': [A]}}

    def test_evil_twin(self):
        chars = seven('Sage', 'Evil Twin', 'Vigormortis')
        g = play(table(chars, decisions=self.TWINS), 1, A)
        self.assertEqual(g.g.winner, 'evil')
        g = play(table(chars, decisions=self.TWINS), 1, G)
        self.assertIsNone(g.g.winner)  # good can't win while both live
        g = play(table(chars, decisions=self.TWINS), 1, G, 2, F)
        self.assertEqual(g.g.winner, 'good')
        self.assertIn('is the Evil Twin, and you are their twin', heard(g, A))
        self.assertIn(f'Your twin is {A}, the Sage', heard(g, F))

    def test_witch_curse_kills_a_nominator_until_three_live(self):
        g = play(table(seven('Sage', 'Witch', 'Vigormortis'), {1: {F: at(B)}}), 1, ('nominate', A, C), ('nominate', B, C))
        self.assertEqual(alive(g), {A, C, D, E, F, G})
        self.assertIn(f'{B} drops dead', '\n'.join(g.buf[A]))

    def test_klutz(self):
        chars = ['Klutz', *FILL, 'Witch', 'Fang Gu']
        self.assertEqual(play(table(chars, words={A: F}), 1, A).g.winner, 'evil')
        self.assertIsNone(play(table(chars, words={A: B}), 1, A).g.winner)
        self.assertIsNone(play(table(chars, words={B: F}), 1, B).g.winner)  # a false Klutz
        self.assertIn('chooses', '\n'.join(play(table(chars), 1, A).buf[B]))  # the real one can't refuse

    def test_cerenovus_and_mutant_madness(self):
        yes = {'madness:Alex': {'yes': True}}
        chars = seven('Sage', 'Cerenovus', 'Vigormortis')
        mad = {1: {F: at(A, 'Dreamer')}}
        broke = play(table(chars, mad, yes, day={A: {'say': "I'm the Sage, honest."}}), 1, 'day')
        self.assertNotIn(A, alive(broke))
        self.assertIn('The Storyteller executes Alex', '\n'.join(broke.buf[B]))
        self.assertFalse([e for e in broke.events if e['kind'] == 'nominations_open'])
        kept = play(table(chars, mad, yes, day={A: {'say': "I'm the Dreamer, honest."}}), 1, 'day')
        self.assertIn(A, alive(kept))
        self.assertIn('you are "mad" that you are the Dreamer', heard(kept, A))
        mutant = ['Mutant', *FILL, 'Witch', 'Fang Gu']
        for say, lives in (("I'm the Klutz.", False), ("I'm the Sage.", True)):
            g = play(table(mutant, decisions=yes, day={A: {'say': say}}), 1, 'day')
            self.assertEqual(A in alive(g), lives, say)

    def test_the_dreamers_wrong_evil_character_is_usually_in_play(self):
        started, shown = play(table(seven('Dreamer', 'Witch', 'Vigormortis')), 1), Counter()
        for seed in range(300):
            g = started.g
            r = random.Random(seed)
            shown[a_false_evil(g, g[B], r)] += 1
            self.assertNotEqual(a_false_evil(g, g[F], r), 'Witch')  # never what they really are
        self.assertEqual(set(shown), set(g.script.evil))  # any is possible
        self.assertGreater(shown['Witch'] + shown['Vigormortis'], 230)
        self.assertGreater(shown['Vigormortis'], 90)  # so the Demon's own character proves nothing

    def test_sweetheart_leaves_someone_drunk_for_good(self):
        g = play(table(['Sweetheart', *FILL, 'Witch', 'Fang Gu'], decisions={'Sweetheart:Alex': {'players': [B]}}), 1, A, 2, 3)
        self.assertEqual(g.g.impaired_names(), {B})

    def test_model_referee_madness_question(self):
        asked_ = []

        class Conversation:
            async def send(self, text, meta):
                asked_.append(text)
                return Reply({'say': 'r', 'verdict': 'broke'})

        g = play(table(seven('Sage', 'Witch', 'Vigormortis')), 1)
        systems = []
        ref = ModelReferee(lambda system, schema: systems.append(system) or Conversation())
        self.assertTrue(run(ref.broke_madness(g.g[A], 'Dreamer', True, ['I am the Sage'], g)))
        self.assertIn('that they are the Dreamer', systems[0])
        self.assertNotIn('Vigormortis (evil', asked_[0])  # it judges the words, and isn't told who is who
        self.assertEqual(POLICY['overhear'], 0.25)
        run(ref.broke_madness(g.g[A], 'Dreamer', True, ['I vote yes'], g, earlier=['I am the Dreamer']))
        self.assertIn('earlier days:\n- I am the Dreamer', asked_[1])  # a claim already made still stands

    def test_a_claim_from_an_earlier_day_is_shown_to_the_referee(self):
        class Watch(PatternReferee):
            seen = []

            async def broke_madness(self, p, what, must, speech, game, all_days=False, earlier=()):
                self.seen.append((game.day, list(speech), list(earlier)))
                return False

        g = table(seven('Sage', 'Cerenovus', 'Vigormortis'), {1: {F: at(A, 'Dreamer')}, 2: {F: at(A, 'Dreamer')}},
                  day={A: {'say': "I'm the Dreamer, honest."}})
        g.referee = Watch()
        play(g, 1, 'day', 2, 'day')
        self.assertEqual([e for d, _, e in Watch.seen if d == 1][0], [])
        self.assertIn("I'm the Dreamer, honest.", [e for d, _, e in Watch.seen if d == 2][0])


if __name__ == '__main__':
    unittest.main()
