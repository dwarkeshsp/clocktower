"""The texts a model with the logic tool reads: the prompt section of each team (clocktower/solver/prompt_sections.py)
and the tool descriptions (formula.ask_description, formula.tool_specs). They shape how the model uses the tool, so
each is pinned by its SHA-256 (a change must be deliberate: compute the new hash and say why in the commit). Beyond the
hashes: what the texts say and do not say (no ranking, no decision advice, nothing that makes the player trusting),
the order of the ask description (the call forms come first), every call and form it shows runs, and every
description reaches the model whole."""
import hashlib
import importlib.util
import json
import re
import unittest

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.game import ALL_NAMES
from clocktower.prompts import player_system
from clocktower.solver import formula as F
from clocktower.solver import prompt_sections as ps
from clocktower.solver import tracker as TR
from clocktower.solver.tool_server import MAX_CALLS

try:  # run by discover (tests/ on the path) or as tests.test_solver_prompt
    from solver_support import P7, P9, calls_in, dawn, tracker
except ImportError:  # pragma: no cover
    from tests.solver_support import P7, P9, calls_in, dawn, tracker

A, B, C, D, E, Fr, G, H, I = P9
NAMES = ('Alex', 'Blair', 'Casey', 'Drew', 'Ellis', 'Frankie', 'Gray', 'Harper', 'Indigo', 'Jordan', 'Kai', 'Lane')

# SHA-256 of each text. with_section_good_7 is the full system prompt of a good seat at seven players with the tool
# (its first twelve hex digits are the good_prompt_sha that config.json records for such a game)
TEXTS = {
    'GOOD': '3ab4727b04d7dcc8f637b10cc1d9b6ea925616d6ca292c2fe6ce7e315680b68a',
    'EVIL': 'bd89803f605917321de200b8600dd8846f4c62f7f4cd738fb263591b71dfd943',
    'with_section_good_7': 'f98d1fab9a4dbc26d8b77402124de87bef2fa0b28d8f3e822a167367c2bd1328',
    'with_section_evil_7': '47d95f527af70631648fd9b78037f375e4f466da1f1c1ce375eba00c591fbc94',
    'ask_description': 'fefe22e5c4fdaef8e37d6cc7f40a1724554c7d6c24c9f5d8c21dbd6300e77a3b',
    'tool_specs_7_Alex': 'f6ba3e130744dee068d3a9e640cf0e0b5d0f9f02c1698b1942bd53545ca2918a',
    'claim_tool_specs_7_Alex': 'b2133f221498f2de7134e2754fc25550bc00054f9f2535cfa07366c95425c0a5',
}

READ_PARAGRAPH = (
    "Then read what each answer rests on. holds_if and fails_if are not a score: they list what would have to be the "
    "case for each side, and the tracker does not know how likely any of it is. That judgment is yours, from "
    "everything else you know. When both sides need no switch, the tracker has no preference between them: the "
    "question then rests on whose claims carry weight, which the tracker cannot judge; it is settled by evidence the "
    "tracker does not have, or it stays open. The number of worlds, examples, teams or stories in which something "
    "holds is not a probability: the stories are not equally likely, the tracker does not know how likely each is, "
    "and the ones it shows are not a fair sample. The hypotheses you put into a question yourself (the if part, "
    "honest_if_good, assume_honest, and anything you suppose) never appear in fails_if: they are ways your reason can "
    "fail too, so two reasons checked under different hypotheses cannot be compared by their answers alone. If none "
    "of your options holds up, look for a better one before you decide. If you have already checked the same options "
    "and nothing has happened since, you need not do it again; a new claim, a death, an execution or a Slayer shot "
    "counts as something that happened.")

LOOK_AHEAD = ("When a reason depends on what happens next (your own next result, someone's next claim, an execution, a "
              "death at night), put those events in suppose and ask what follows then; \"each\" in place of a result's "
              "value shows what every possible value would mean, and a list of players in place of the one executed "
              "compares those executions, with how each could end the game.")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def again_sentence(text):
    """The sentence that asks the player to ask whenever a question of fact comes up (the decision paragraph's
    second-last sentence)."""
    return re.search(r'Asking is not only for the start of a turn: [^.]*\.', text)[0]


class PinnedTests(unittest.TestCase):
    def test_every_text_is_pinned(self):
        base = player_system(7, 'reasoning', 6)
        seven = list(P7)
        texts = {'GOOD': ps.GOOD, 'EVIL': ps.EVIL, 'with_section_good_7': ps.with_section(base, 'good'),
                 'with_section_evil_7': ps.with_section(base, 'evil'), 'ask_description': F.ask_description(),
                 'tool_specs_7_Alex': json.dumps(F.tool_specs(seven, 'Alex')),
                 'claim_tool_specs_7_Alex': json.dumps(TR.claim_tool_specs(seven, 'Alex'))}
        for name, digest in TEXTS.items():
            self.assertEqual(sha(texts[name]), digest, name)

    def test_section_and_with_section(self):
        base = 'PLAYER PROMPT'
        self.assertEqual(ps.section('good'), ps.GOOD)
        self.assertEqual(ps.section('evil'), ps.EVIL)
        self.assertEqual(ps.with_section(base, 'good'), base + '\n\n' + ps.GOOD)
        self.assertEqual(ps.with_section(base, 'evil'), base + '\n\n' + ps.EVIL)
        for bad in ('neutral', 'off', None):
            with self.assertRaises(ValueError):
                ps.section(bad)
        # the tool's descriptions are the four tools the server offers, ask first
        self.assertEqual([s['name'] for s in F.tool_specs(P7, A)], list(F.TOOL_NAMES))
        self.assertEqual(F.tool_specs(P7, A)[1:], TR.claim_tool_specs(P7, A))
        self.assertEqual(F.tool_specs(P7, A)[0], F.ask_spec(P7, A))


class SectionTests(unittest.TestCase):
    def test_what_each_section_says(self):
        words = {5: 'five', 8: 'eight', 10: 'ten'}
        for text in (ps.GOOD, ps.EVIL):
            self.assertTrue(text.startswith('YOUR WORLD TRACKER\n'))
            self.assertIn('add_claims', text)
            self.assertIn(f'up to {words.get(MAX_CALLS, MAX_CALLS)} tool calls', text)
            self.assertTrue(text.endswith('You can make up to eight tool calls in a turn; your reply is still the JSON '
                                          'object.'))
            self.assertIn('with one tool, ask,', text)
            self.assertIn(READ_PARAGRAPH, text)
            self.assertIn(LOOK_AHEAD + ' ' + again_sentence(text), text)  # at the end of the decision paragraph
            for name in ('overview', 'naive_warnings', 'demon_candidates', 'assume"'):
                self.assertNotIn(name, text)
            self.assertLess(len(text.split()), 2000)
        self.assertNotIn('cover', ps.EVIL)  # cover stories are not built: nothing is promised
        # the two sections share the introduction, the description of the tool's questions and of its answers, and how
        # to read them; the evil section adds what the tool knows from the evil team's point of view
        g, e = ps.GOOD.split('\n'), ps.EVIL.split('\n')
        self.assertEqual(len(e), len(g) + 1)
        self.assertEqual(g[:2], e[:2])
        self.assertEqual(g[4:6], e[4:6])
        self.assertTrue(e[6].startswith('Because it knows who is evil, it answers from your point of view'))
        self.assertEqual(g[6:9], e[7:10])
        self.assertEqual(g[10], e[11])

    def test_the_decision_paragraph_and_no_advice(self):
        for text in (ps.GOOD, ps.EVIL):
            for gone in ('stronger', 'cost', 'Prefer the option', 'least likely', 'weigh what', 'nothing went wrong',
                         'gone wrong', 'smallest', 'weigh your options', 'postpon', 'safer'):
                self.assertNotIn(gone, text)
            self.assertIn('check your options', text)
            self.assertIn('is not a probability', text)
            self.assertIn('If none of your options holds up, look for a better one before you decide.', text)
            self.assertIn('If you have already checked the same options and nothing has happened since', text)
            self.assertIn("claims carry no weight, however many there are", text)
            for part in ('list every story under which it is true', 'what is forced in every world of it',
                         'With the operator which', 'With suppose', 'dealt to some player at the start',
                         'in_every_world, shown with any verdict', 'holds_if and fails_if list every story',
                         "a good player's bluff in a given claim", 'A story allows its side and does not force it'):
                self.assertIn(part, text)
            self.assertNotIn('the Baron is in play', text)
        self.assertIn('Before you nominate, vote, shoot or choose a night target, check your options', ps.GOOD)
        self.assertIn('Your decisions are your own', ps.GOOD)
        self.assertIn('Before you nominate, vote or choose a night target, check your options', ps.EVIL)
        self.assertNotIn('shoot', ps.EVIL.replace('Slayer shot', ''))
        self.assertNotIn('serves the town', ps.EVIL)
        self.assertIn('which characters were dealt to nobody at the start', ps.EVIL)

    def test_the_ask_again_sentence(self):
        for text in (ps.GOOD, ps.EVIL):
            again = again_sentence(text)
            self.assertIn('not only for the start of a turn', again)
            for gone in ('nominate', 'execute', 'vote', 'Saint', 'Demon is', 'should', 'likelier'):
                self.assertNotIn(gone, again.replace('can still be the Demon', ''))
            self.assertIn('The tracker does not judge how likely anything is or how people will behave', text)

    def test_no_example_names_a_claimant_or_a_player_taken_as_honest(self):
        # the names are the same in every game: the seat named in such an example could not enter that claim. In the
        # texts names occur only as the subjects of statements
        for text in (ps.GOOD, ps.EVIL):
            for who in NAMES:
                for pattern in (f'{who} says', f'{who} told', f'{who} and ', f"{who}'s claims", f'trust {who}',
                                f'"{who} was sober'):
                    self.assertNotIn(pattern, text, pattern)
        self.assertIn('another player says they are the Empath', ps.GOOD)

    def test_nothing_in_the_texts_makes_the_player_trusting(self):
        texts = {'GOOD': ps.GOOD, 'EVIL': ps.EVIL, 'ask': F.ask_description(),
                 'tools': json.dumps(F.tool_specs(list(P7), 'Alex'))}
        for name, text in texts.items():
            text = text.replace('Enter what was said, not what you believe.', '')
            text = text.replace('the character they believe they are', '')  # the Drunk's belief, another notion
            for word in ('trust', 'believe', 'Whom to', 'truthful', 'true report', 'taken as true', 'no claim counts',
                         'usual reading', 'nothing went wrong', 'smallest set', 'likelier', 'more likely'):
                self.assertNotIn(word, text, (name, word))
        for text in (F.WHICH_SUMMARY, F.WHICH_DROPPED, F.WHICH_TOO_LONG):
            self.assertNotRegex(text, r'\b(likelier|more likely|stronger|weaker|probab)')
        self.assertIn('not how often or how likely', F.WHICH_SUMMARY)


class DescriptionTests(unittest.TestCase):
    PARTS = ('Ask a question written as a logical formula', '"formula" is JSON', 'With "operator": "which"',
             '"suppose" (any operator)', 'Examples:\n', 'What-ifs, set in the call', 'Reading an answer.',
             'For a formula that is possible but not certain', 'Limits.')

    def test_the_call_forms_come_first_and_end_before_4000_characters(self):
        for n in range(5, 16):
            players = ALL_NAMES[:n]
            for me in players:
                d = F.ask_spec(players, me)['description']
                at = [d.find(p) for p in self.PARTS]
                self.assertEqual(at, sorted(at), (n, me))
                self.assertNotIn(-1, at, (n, me))
                self.assertLess(d.index('What-ifs, set in the call'), 4000, (n, me))
                self.assertLess(len(d), 20000)
                for form in ('{"executed": X}', '{"no_execution": true}', '{"my_info": {...}}',
                             '{"dies_at_night": X}', '{"nobody_dies_at_night": true}', '{"claim": {"seat": X, ...}}',
                             '{"game_goes_on": true}', '[{"seat": "each", "alignment": "evil"}]',
                             '"each living"', '"each Minion"', '"honest_if_good" (names, or "all")',
                             '"each" as one value of a my_info or claimed result', '{"executed": [X, Y, "nobody"]}',
                             '{"executed": "each"}', '"outcomes"', 'unless game_goes_on comes next',
                             'one "each" or list per question'):
                    self.assertLess(d.index(form), d.index('What-ifs, set in the call'), (n, me, form))
                example = next(c for c in calls_in(d) if 'suppose' in c)  # the look-ahead example is a case split
                self.assertEqual(example['suppose'][2], {'my_info': {'number': 'each'}})
                self.assertLess(d.index(json.dumps(example)), d.index('What-ifs, set in the call'))

    def test_every_rule_is_stated(self):
        d = F.ask_description()
        for rule in ('not certain does not mean impossible', 'one world, chosen in a fixed order, not a typical one',
                     'If that world is not what you meant, the formula says something else',
                     'A story allows that side and does not force it', 'none ranked above another',
                     'cannot all be as you assumed', 'at most 24', 'above 200, only their number',
                     'more than 8 stories', 'more than 3', 'at most 8 events', 'sober and healthy that night',
                     'rule bluffs or lies out for the players they name',
                     'a player who claims a good character is then good', 'one per night', 'how today ends',
                     'which ends the night', 'unless game_goes_on comes next',
                     # the case split, outcomes and comparisons
                     '"without_the_result" is the answer without that result', '"case_split" groups the values',
                     'every summary starts with "shortened"', 'and one "each"', 'not_computed',
                     'A side that needs a switch is still possible', 'says nothing about how likely it is',
                     'registering as what they are not where a result could not have been shown otherwise',
                     'red herring where a yes needed it', '"note_on_what_ifs"', '"compare" gives each option',
                     'keep their state with other stories', 'or list of executions',
                     # the evil teams, in_every_world, the what-ifs stated, impaired reports
                     '"other_teams"', '(teams_now_...)', 'in_every_world says once what every world needs',
                     '"possible with no switch beyond in_every_world"', '"none" when not given',
                     'true in all, some or none of its worlds', 'every combination is listed',
                     'the rows of your question in which the game ends there', 'more than 60 evil teams',
                     # in_play is about the characters dealt
                     'C was dealt to some player at the start'):
            self.assertIn(rule, d.replace('Not certain', 'not certain').replace('At most', 'at most'), rule)
        for word in ('likely team', 'should', 'recommend', 'best option'):
            self.assertNotIn(word, d)

    def test_the_description_ranks_nothing_and_says_a_story_allows(self):
        for text in (F.ask_description(), F.ask_spec(P9, A)['description'], F.tool_specs(P9, A)[0]['description']):
            self.assertIn('A story allows that side and does not force it (a poisoned player may still have been '
                          'shown the truth).', text)
            self.assertIn("An evil player's lie is no switch: an evil player's claims carry no weight, however many "
                          'there are.', text)
            self.assertIn('"holds_if" and "fails_if"', text)
            self.assertIn('"with no bluff, drunkenness, poisoning, misregistration or red herring"', text)
            self.assertIn('none ranked above another', text)
            for word in ('nothing went wrong', 'smallest', 'stronger', 'likelier', 'better story'):
                self.assertNotIn(word, text)

    def test_every_call_in_the_description_runs(self):
        for players in (P7, P9, ALL_NAMES[:12]):
            for me in players:
                d = F.ask_spec(players, me)['description']
                calls = calls_in(d)
                self.assertEqual(len(calls), 5, me)  # possible, certain, which, suppose, and the what-if example
                self.assertEqual([c['operator'] for c in calls], ['possible', 'certain', 'which', 'which', 'certain'])
                self.assertTrue(any('suppose' in c for c in calls))
                # the seat as an Empath on day 2 (the look-ahead example supposes its Empath number)
                t = tracker(me, 'Empath', players=players, events=[dawn(1), {'type': 'no_execution'}, dawn(2)])
                for call in calls:
                    self.assertNotIn(me, call.get('assume_honest', []))
                    out = F.run_ask(t, call)
                    each = 'each' in json.dumps(call.get('suppose', []))  # the look-ahead example is a case split
                    self.assertIn('case_split' if each else 'combinations' if call['operator'] == 'which'
                                  else call['operator'], out, call)
                    self.assertIn('Example of a valid', F.ask_text(t, {**call, 'suppose': [{'party': True}]}))
        self.assertEqual(calls_in(F.ask_description()), [a for _, a in F.ASK_EXAMPLES])

    def test_every_inline_form_in_the_description_is_valid(self):
        d = F.ask_spec(P7, D)['description']
        t = tracker(D, 'Empath', players=P7, events=[dawn(1)])
        # the which templates
        templates = re.findall(r'\[\{"seat": [^\]]*\}\]',
                               d[d.index('With "operator": "which"'):d.index('"suppose" (any operator)')])
        self.assertEqual(len(templates), 2)
        for x in templates:
            out = F.run_ask(t, {'purpose': 't', 'operator': 'which', 'which': json.loads(x)})
            self.assertIn('combinations', out, x)
        # the atoms (X a player, C a character, n a night), each with false in place of true too
        vocab = d[d.index('"formula" is JSON'):d.index('With "operator": "which"')]
        atoms = re.findall(r'\{"(?:seat|in_play)": [^{}]*\}', vocab)
        self.assertGreaterEqual(len(atoms), 9)
        sub = {'X': '"Blair"', 'C': '"Chef"', 'n': '1'}
        for x in atoms:
            x = re.sub(r'\b([XCn])\b(?!")', lambda m: sub[m.group(1)], x)
            for v in (x, x.replace('true', 'false'), x.rstrip('}') + ', "value": false}' if 'in_play' in x else x):
                F.parse(json.loads(v), P7, 1)
        # the connectives, with F and G atoms, k a number and [...] a list
        conns = re.findall(r'\{"(?:and|or|not|implies|iff|at_least|at_most|exactly)": [^{}]*\}', vocab)
        self.assertEqual(len(conns), 8)
        for x in conns:
            x = x.replace('[F, ...]', '[F, G]').replace('[...]', '[F, G]').replace(': k,', ': 1,')
            x = re.sub(r'\b[FG]\b', '{"seat": "Blair", "demon": true}', x)
            for op in ('possible', 'certain'):
                self.assertIn('verdict', F.run_ask(t, {'purpose': 't', 'operator': op, 'formula': json.loads(x)}), x)
        # the suppose events, in an order the description allows, the seat an Empath (my_info's example)
        events = re.findall(r'\{"(?:executed|no_execution|my_info|dies_at_night|nobody_dies_at_night|claim|'
                            r'game_goes_on)": [^;()]*?\}(?=[ ;,).]| or)',
                            d[d.index('"suppose" (any operator)'):d.index('Examples:')])
        kinds = {next(iter(json.loads(re.sub(r'\bY\b', '"Casey"', re.sub(r'\bX\b', '"Blair"', e))
                                      .replace('{...}', '{"number": 1}')
                                      .replace(', ...}', ', "character": "Chef"}')))) for e in events}
        self.assertEqual(kinds, {'executed', 'no_execution', 'my_info', 'dies_at_night', 'nobody_dies_at_night',
                                 'claim', 'game_goes_on'})
        for suppose in ([{'executed': B}, {'game_goes_on': True}, {'my_info': {'number': 1}}, {'dies_at_night': C},
                         {'claim': {'seat': E, 'character': 'Chef'}}, {'game_goes_on': True}],
                        [{'no_execution': True}, {'nobody_dies_at_night': True}]):
            out = F.run_ask(t, {'purpose': 't', 'operator': 'possible', 'formula': {'seat': E, 'demon': True},
                                'suppose': suppose})
            self.assertEqual(len(out['supposed']), len(suppose))
        # the parameters' examples (honest_if_good, assume_honest)
        spec = F.ask_spec(P7, D)['input_schema']['properties']
        for key in ('honest_if_good', 'assume_honest'):
            names = json.loads(re.search(r'Example: (\[.*?\])', spec[key]['description']).group(1))
            out = F.run_ask(t, {'purpose': 't', 'operator': 'possible', 'formula': {'seat': E, 'demon': True},
                                key: names})
            self.assertIn('verdict', out)


if __name__ == '__main__':
    unittest.main()
