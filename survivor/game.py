"""The rules, all enforced by code. A seat is anything with `async act(step, text) -> dict`."""
from __future__ import annotations
import asyncio
import json
import random
from collections import Counter
from pathlib import Path
from clocktower.engine.pace import clip
from . import prompts as P
from .world import CAMPS, DIE, FINAL, IDOLS_END, MERGE, SPOTS, SWAP


class Player:
    def __init__(self, name, seat, camp, strength):
        self.name, self.seat, self.camp, self.strength = name, seat, camp, strength
        self.idols, self.news = 0, []             # news: what this player hasn't yet been told


class Season:
    def __init__(self, world, seats, out=None):
        self.w, self.out = world, Path(out) if out else None
        self.rng = random.Random(f'season {world.seed}')
        self.players = [Player(n, s, world.camp[n], world.strength[n]) for n, s in zip(world.names, seats)]
        self.alive, self.jury, self.gone = list(self.players), [], []
        self.hidden = {c: self.rng.randint(1, SPOTS) for c in CAMPS}
        self.day, self.problems = 0, Counter()
        for p in self.players:                    # every player sees the names in another order, so no name comes first for all
            p.news.append(P.opening(world, p.name, self.rng.sample(world.names, 16)))

    # -- helpers
    def log(self, kind, **data):
        if self.out:
            with (self.out / 'events.jsonl').open('a') as f:
                f.write(json.dumps({'kind': kind, 'day': self.day, **data}) + '\n')

    def tell(self, text, who):
        for p in who:
            p.news.append(text)

    def find(self, name, among):
        key = str(name or '').strip().lower()
        return next((p for p in among if p.name.lower() == key), None)

    def camp(self, c):
        return [p for p in self.alive if p.camp == c]

    @property
    def merged(self):
        return len(self.alive) <= MERGE

    async def ask(self, p, step, text):
        news, p.news = p.news, []
        r = await p.seat.act(step, '\n\n'.join([*news, text])) or {}
        if not r:
            self.problems['empty answer'] += 1
        self.log('answer', who=p.name, step=step, answer=r)
        return r

    async def ask_all(self, who, step, text):
        """Everyone answers at once: nobody sees another's answer first."""
        return await asyncio.gather(*(self.ask(p, step, text(p) if callable(text) else text) for p in who))

    # -- camp life
    async def talk(self, who, part):
        def text(p):
            t = P.MORNING if part == 'morning' else P.LATER
            t = t.format(day=self.day, part=part, camp=p.camp) + P.TALK.format(n=P.MESSAGES)
            if p.idols:
                t += P.IDOL.format(k=self.count(p))
            return t + (P.HOLD if part == 'morning' else '')
        replies = await self.ask_all(who, part, text)
        seen = {c: [] for c in CAMPS}
        for p, r in self.rng.sample(list(zip(who, replies)), len(who)):
            mates = [q for q in self.camp(p.camp) if q is not p]
            self.idol_moves(p, r, mates)
            spot = r.get('search') or 0
            if isinstance(spot, int) and 1 <= spot <= SPOTS:
                seen[p.camp].append(f'{p.name} went off alone')
                found = self.hidden[p.camp] == spot
                if found:
                    p.idols += 1
                    self.hidden[p.camp] = None
                self.log('search', who=p.name, camp=p.camp, spot=spot, found=found)
                p.news.append(f'You searched spot {spot} at {p.camp}. ' + ('You found the idol. It is yours.' if found else 'There was nothing.'))
                continue
            met = []
            for m in (r.get('messages') or [])[:P.MESSAGES]:
                to = [self.find(n, mates) for n in m.get('to') or []]
                if None in to:
                    self.problems['message to nobody'] += 1
                to = [q for q in dict.fromkeys(to) if q]
                said = clip(m.get('text'), P.WORDS)
                if to and said:
                    met += to
                    everyone = len(to) == len(mates) > 1
                    label = 'everyone in camp' if everyone else P.names(q.name for q in to)
                    self.log('message', part=part, camp=p.camp, sender=p.name, to=[q.name for q in to], text=said)
                    self.tell(f'{p.name} to {label}: {said}', to)
            met = list(dict.fromkeys(met))
            if met:
                seen[p.camp].append(f'{p.name} spoke to ' + ('everyone' if len(met) == len(mates) > 1 else P.names(q.name for q in met)))
        for c, lines in seen.items():
            if any(p.camp == c for p in who):
                self.tell(f'What everybody at {c} saw that {part}: ' + ('; '.join(lines) or 'nobody spoke') + '.', self.camp(c))
        return replies

    @staticmethod
    def count(p):
        return 'an idol' if p.idols == 1 else f'{p.idols} idols'

    def idol_moves(self, p, r, mates):
        shown = [q for n in r.get('show_idol_to') or [] if (q := self.find(n, mates))]
        heir = self.find(r.get('give_idol_to'), mates)
        if (shown or r.get('give_idol_to')) and not p.idols:
            self.problems['no idol to show or give'] += 1
            return
        if shown:
            self.log('show', who=p.name, to=[q.name for q in shown])
            self.tell(f'{p.name} showed you an idol. It is real.', shown)
        if heir:
            p.idols, heir.idols = p.idols - 1, heir.idols + 1
            self.log('give', who=p.name, to=heir.name)
            heir.news.append(f'{p.name} gave you an idol. It is real, and yours now.')

    def challenge(self, replies):
        """Returns the players who have to vote, and the one who is immune (after the merge)."""
        score, held = {}, []
        for p, r in zip(self.alive, replies):
            hold = r.get('hold_back') is True
            held += [p.name] * hold
            score[p] = p.strength + (1 if hold else self.rng.randint(1, DIE))
        if self.merged:
            top = max(score.values())
            winner = self.rng.choice([p for p in self.alive if score[p] == top])
            text = f'The challenge. Scores: {", ".join(f"{p.name} {s}" for p, s in score.items())}. {winner.name} wins immunity and cannot be voted for tonight.'
            self.log('challenge', scores={p.name: s for p, s in score.items()}, held=held, immune=winner.name)
            self.tell(text, self.alive)
            return self.alive, winner
        mean = {c: sum(score[p] for p in self.camp(c)) / len(self.camp(c)) for c in CAMPS[:2]}
        loser = min(self.rng.sample(CAMPS[:2], 2), key=mean.get)
        text = 'The challenge. ' + ' '.join(f'{c}: {", ".join(f"{p.name} {score[p]}" for p in self.camp(c))}, average {mean[c]:.2f}.' for c in CAMPS[:2])
        self.log('challenge', scores={p.name: s for p, s in score.items()}, held=held, loser=loser)
        self.tell(f'{text} {loser} loses and votes somebody out tonight.', self.alive)
        return self.camp(loser), None

    # -- the vote
    async def council(self, voters, immune):
        said = await self.ask_all(voters, 'council', P.COUNCIL.format(day=self.day, w=P.SAY))
        lines = [f'{p.name}: {t}' for p, r in zip(voters, said) if (t := clip(r.get('say'), P.SAY))]
        self.rng.shuffle(lines)
        self.log('council', said=lines, voters=[p.name for p in voters], jury=[p.name for p in self.jury])
        audience = [*voters, *self.jury]
        self.tell(f'Day {self.day}, what was said at the council:\n' + '\n'.join(lines), audience)

        idols = len(self.alive) >= IDOLS_END
        can = [p for p in voters if p is not immune]
        ballots, plays = await self.ballots(voters, can, idols=idols)
        safe = []
        for p, q in plays:
            safe.append(q)
            p.idols -= 1
            self.hidden[p.camp] = self.rng.randint(1, SPOTS)
            hit = sum(v is q for v in ballots.values())
            self.log('idol', who=p.name, saved=q.name, void=hit)
            self.tell(f'{p.name} played an idol for {"themselves" if p is q else q.name}. Votes against {q.name} do not count. An idol was hidden anew at {p.camp}.', audience)
        out = await self.count_votes(voters, ballots, can, safe, immune, audience)
        self.alive.remove(out)
        return out

    async def ballots(self, voters, can, idols=False, why=None):
        def text(p):
            who = P.names(q.name for q in self.rng.sample(can, len(can)) if q is not p)
            if why:
                return P.AGAIN.format(why=why, names=who)
            k = P.PLAY.format(k=self.count(p)) if idols and p.idols else ''
            return P.VOTE.format(day=self.day, names=who, idol=k, w=P.PRIVATE)
        replies = await self.ask_all(voters, 'vote', text)
        votes, plays = {}, []
        for p, r in zip(voters, replies):
            q = self.find(r.get('vote'), [x for x in can if x is not p])
            if not q:
                self.problems['vote for nobody'] += 1
            votes[p] = q
            if name := (r.get('play_idol_for') or '') if idols else '':
                q2 = self.find(name, voters)
                if q2 and p.idols:
                    plays.append((p, q2))
                else:
                    self.problems['bad idol play'] += 1
        self.log('votes', votes={p.name: q.name if q else None for p, q in votes.items()}, again=bool(why),
                 expect={p.name: (e.name if (e := self.find(r.get('expect'), voters)) else None) for p, r in zip(voters, replies)},
                 why={p.name: r.get('confessional') or '' for p, r in zip(voters, replies)})
        return votes, plays

    async def count_votes(self, voters, votes, can, safe, immune, audience):
        def read(votes):
            c = Counter(q for q in votes.values() if q)
            self.tell('The votes: ' + (', '.join(f'{q.name} {n}' for q, n in c.most_common()) or 'none') + '.', audience)
            return Counter({q: n for q, n in c.items() if q not in safe})
        c = read(votes)
        if not c:
            left = [p for p in can if p not in safe]
            if not left:
                left = can
            if len(left) == 1:
                return self.leave(left[0], voters, audience, 'nobody else could be voted for')
            votes, _ = await self.ballots(voters, left, why='No votes counted.')
            c = read(votes)
            if not c:
                c = Counter(left)
        tied = [q for q, n in c.items() if n == max(c.values())]
        if len(tied) > 1:
            rest = [p for p in voters if p not in tied]
            if rest:
                votes, _ = await self.ballots(rest, tied, why=f'There was a tie between {P.names(q.name for q in tied)}.')
                c = read(votes) or Counter(tied)
                tied = [q for q in tied if c[q] == max(c.values())]
            if len(tied) > 1:
                draw = [p for p in voters if p not in tied and p is not immune]
                draw = draw if len(draw) >= 2 else tied
                self.log('lots', drew=[p.name for p in draw])
                self.tell(f'Another tie. Lots are drawn by {P.names(p.name for p in draw)}.', audience)
                return self.leave(self.rng.choice(draw), voters, audience, 'drew the short lot')
        return self.leave(tied[0], voters, audience)

    def leave(self, out, voters, audience, why='was voted out'):
        self.log('out', who=out.name, camp=out.camp, why=why, left=len(self.alive) - 1, idols=out.idols)
        self.tell(f'{out.name} {why}. {out.name} is out.', [p for p in audience if p is not out])
        self.tell(f'Day {self.day}: {out.name} was voted out at {out.camp}.', [p for p in self.alive if p not in voters])
        return out

    # -- the whole game
    def deal_again(self):
        order = self.rng.sample(self.alive, len(self.alive))
        for i, p in enumerate(order):
            p.camp = CAMPS[i % 2]
        self.announce('New camps are dealt.', CAMPS[:2])

    def merge(self):
        for p in self.alive:
            p.camp = CAMPS[2]
        self.announce('The camps merge.', CAMPS[2:])

    def announce(self, text, camps):
        self.log('camps', camps={c: [p.name for p in self.camp(c)] for c in camps})
        for p in self.alive:
            p.news.append(f'{text} ' + ' '.join(f'{c}: {", ".join(f"{q.name} (strength {q.strength})" for q in self.camp(c))}.' for c in camps) + f' You are at {p.camp}.')

    async def run(self):
        self.log('camps', camps={c: [p.name for p in self.camp(c)] for c in CAMPS[:2]})
        while len(self.alive) > FINAL:
            self.day += 1
            replies = await self.talk(self.alive, 'morning')
            voters, immune = self.challenge(replies)
            voters = list(voters)
            for part in ('afternoon', 'evening'):
                await self.talk(voters, part)
            was_merged = self.merged
            out = await self.council(voters, immune)
            if was_merged:
                r = await self.ask(out, 'farewell', P.FAREWELL_ASK.format(w=P.FAREWELL, p=P.PRIVATE))
                if t := clip(r.get('say'), P.FAREWELL):
                    self.log('farewell', who=out.name, text=t)
                    self.tell(f'{out.name}, new on the jury, tells the jurors: {t}', self.jury)
                self.jury.append(out)
            else:
                self.gone.append(out)
            if len(self.alive) == SWAP:
                self.deal_again()
            elif len(self.alive) == MERGE:
                self.merge()
        return await self.finish()

    async def finish(self):
        self.day += 1
        three, jury = self.alive, self.jury
        room = [*three, *jury]
        tags = {'names': P.names(p.name for p in three), 'jury': P.names(p.name for p in jury)}

        async def round_(who, step, text, words):
            replies = await self.ask_all(who, step, text)
            lines = [f'{p.name}: {clip(r.get("say"), words)}' for p, r in zip(who, replies)]
            self.log(step, said=lines)
            return lines
        self.tell(f'The finalists are {tags["names"]}. Their speeches:', jury)
        self.tell('The speeches:\n' + '\n'.join(await round_(three, 'speech', P.SPEECH_ASK.format(w=P.SPEECH, **tags), P.SPEECH)), room)
        for p in self.rng.sample(jury, len(jury)):        # one after another, so that jurors don't all ask the same
            line, = await round_([p], 'question', P.QUESTION_ASK.format(w=P.QUESTION), P.QUESTION)
            self.tell(f'A question from {line}', [q for q in room if q is not p])
        self.tell('The answers:\n' + '\n'.join(await round_(three, 'answers', P.ANSWER_ASK.format(w=P.ANSWER), P.ANSWER)), room)
        replies = await self.ask_all(jury, 'jury vote', lambda p: P.FINAL_ASK.format(names=P.names(q.name for q in self.rng.sample(three, 3)), w=P.PRIVATE))
        votes = {p: self.find(r.get('vote'), three) for p, r in zip(jury, replies)}
        self.problems['juror without a vote'] += sum(q is None for q in votes.values())
        c = Counter(q for q in votes.values() if q)
        self.log('jury', votes={p.name: q.name if q else None for p, q in votes.items()}, why={p.name: r.get('confessional') or '' for p, r in zip(jury, replies)})
        tied = [p for p in three if c[p] == max(c.values(), default=0)]
        if len(tied) == 2:
            judge = next(p for p in three if p not in tied)
            r = await self.ask(judge, 'decide', P.DECIDE.format(names=P.names(p.name for p in tied)))
            tied = [self.find(r.get('vote'), tied) or self.rng.choice(tied)]
            self.log('decide', who=judge.name, winner=tied[0].name)
        winner = self.rng.choice(tied)            # three can only tie if jurors failed to vote
        rest = sorted((p for p in three if p is not winner), key=lambda p: -c[p])
        order = [winner, *rest, *jury[::-1], *self.gone[::-1]]
        result = {'winner': winner.name, 'jury_votes': {p.name: c[p] for p in three}, 'order': [p.name for p in order], 'days': self.day, 'problems': dict(+self.problems)}
        self.log('result', **result)
        return result
