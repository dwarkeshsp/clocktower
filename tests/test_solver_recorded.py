"""Recorded tool calls, replayed: a sample of what the seats' tool servers answered in a whole game played with the tool
(seven players, the good team with the tool), run again through tool_server.Server on each seat's files as they stood
when that server process started. Every answer must be the recorded one, character for character, refusals included,
and the claim lines the server writes must be the recorded ones: a change to the tool shows here as a difference from
what a model was really shown.

The sample (tests/data/solver/recorded_calls.json) holds, for each of a few server processes (one seat's turn), the
seat's character, its facts and claim lines when the process started, the calls in order with the recorded answers,
and the claim lines the process wrote. It covers every kind of call: possible and certain with their stories, which,
suppose with a death and its outcomes, a case split with "each", executions compared, the what-ifs (one answer with
note_on_what_ifs), add_claims, withdraw_claim for an admission ("admitted false"), and refused calls."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.solver.tool_server import Server

SAMPLE = Path(__file__).resolve().parent / 'data' / 'solver' / 'recorded_calls.json'


def load():
    return json.loads(SAMPLE.read_text())


def seat_files(folder, players, proc):
    """The seat's directory as it stood when the process started."""
    folder.mkdir(parents=True)
    (folder / 'seat.json').write_text(json.dumps({'me': proc['seat'], 'players': players,
                                                  'character': proc['character']}))
    (folder / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in proc['events']))
    (folder / 'claims.jsonl').write_text(''.join(json.dumps(o) + '\n' for o in proc['claims']))


def kinds(call):
    """What a recorded call shows (the coverage check names these)."""
    out = {call['tool'] + (' refused' if call['error'] else '')}
    args = call['arguments'] if isinstance(call['arguments'], dict) else {}
    if call['tool'] == 'withdraw_claim':
        out.add(f'withdraw_claim: {args.get("reason")}')
    if call['tool'] != 'ask' or call['error']:
        return out
    answer = json.loads(call['answer'])
    out.add(args['operator'])
    out |= {key for key in ('holds_if', 'fails_if', 'outcomes', 'case_split', 'compare', 'in_every_world',
                            'other_teams', 'note_on_what_ifs', 'shortened') if key in answer}
    for key in ('honest_if_good', 'assume_honest'):
        if args.get(key):
            out.add(key)
    for event in args.get('suppose') or []:
        out |= {f'suppose {k}' for k in event}
    return out


class RecordedCallTests(unittest.TestCase):
    def test_every_recorded_answer_comes_back_identical(self):
        sample = load()
        replayed = 0
        with tempfile.TemporaryDirectory() as tmp:
            for k, proc in enumerate(sample['processes']):
                # the server wants the folder named after the seat
                folder = Path(tmp) / f'process-{k + 1}' / proc['seat']
                seat_files(folder, sample['players'], proc)
                server = Server(folder, proc['seat'], sample['players'])
                for n, call in enumerate(proc['calls'], 1):
                    with self.subTest(seat=proc['seat'], process=k + 1, call=n, tool=call['tool']):
                        text, err = server.call(call['tool'], call['arguments'])
                        self.assertEqual(text, call['answer'])
                        self.assertEqual(err, call['error'])
                        replayed += 1
                lines = [json.loads(x) for x in (folder / 'claims.jsonl').read_text().splitlines()]
                written = [{key: v for key, v in o.items() if key != 'time'} for o in lines[len(proc['claims']):]]
                self.assertEqual(written, proc['written'], proc['seat'])
        self.assertEqual(replayed, sum(len(p['calls']) for p in sample['processes']))

    def test_the_sample_covers_every_kind_of_call(self):
        seen = set()
        for proc in load()['processes']:
            for call in proc['calls']:
                seen |= kinds(call)
        for kind in ('possible', 'certain', 'which', 'holds_if', 'fails_if', 'in_every_world', 'other_teams',
                     'suppose dies_at_night', 'outcomes', 'case_split', 'compare', 'shortened', 'honest_if_good',
                     'assume_honest', 'note_on_what_ifs', 'add_claims', 'withdraw_claim: admitted false',
                     'ask refused'):
            self.assertIn(kind, seen)

    def test_the_sample_holds_only_what_the_replay_needs(self):
        sample = load()
        self.assertEqual(set(sample), {'players', 'processes'})
        for proc in sample['processes']:
            self.assertEqual(set(proc), {'seat', 'character', 'events', 'claims', 'calls', 'written'})
            for call in proc['calls']:
                self.assertEqual(set(call), {'tool', 'arguments', 'error', 'answer'})
            for op in proc['claims'] + proc['written']:
                self.assertNotIn('time', op)
            for event in proc['events']:
                self.assertNotIn('src', event)


if __name__ == '__main__':
    unittest.main()
