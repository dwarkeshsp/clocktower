"""A day: private conversations, the town square, nominations and votes. Part of Game (game.py)."""
from __future__ import annotations
import asyncio
import math
from collections import Counter

from .agents import Request
from .pace import PACE, WORDS, clip, private_rounds, remarks
from .state import ROLES
from .storyteller import POLICY, yes_choice


class Day:
    async def turns(self, requests, heard=None):
        """Every turn anyone takes by day. Those in `requests` answer at the same moment. Whatever ability they use in private
        with the Storyteller happens first, then `heard(name, act)` puts what they said before the town, and then whatever they
        claim to do out loud. A private turn has no `heard`, and nothing can be claimed on it."""
        acts = await self.ask_many(requests)
        for x in requests:
            for role in self.script.all:
                await ROLES[role].confide(self, self.g[x], acts[x])
        if heard:
            for x in requests:
                heard(x, acts[x])
            await self.claims(acts)
        return acts

    async def claims(self, acts):
        """Abilities claimed out loud on these public turns, in order. Anyone may claim one."""
        for x, act in acts.items():
            for role in self.script.all:
                if not self.g.winner:
                    await ROLES[role].claim(self, self.g[x], act)

    def whispers(self, name, action):
        """One whisper a turn, to one or two players. Anything beyond that is dropped, and the
        sender is told (so they don't believe a player heard what they never received)."""
        out, dropped = [], []
        sent = [w for w in (action.get('whispers') or []) if isinstance(w, dict)]
        for i, w in enumerate(sent):
            to = [t for t in dict.fromkeys(w.get('to') or []) if t in self.names and t != name]
            text = clip(w.get('text'), WORDS['whisper'])
            if not (to and text):
                continue
            if i >= 1:
                dropped.append(f'your whisper to {", ".join(to)} was not sent (one whisper a turn)')
                continue
            if len(to) > 2:
                dropped.append(f'your whisper to {", ".join(to)} went only to {to[0]} and {to[1]} '
                               '(a whisper goes to one or two players)')
            out.append({'to': to[:2], 'text': text})
        if dropped:
            text = '; '.join(dropped)
            self.emit('notice', {'text': f'({text[:1].upper()}{text[1:]}.)'}, [name])
        return out

    async def floor(self, n, kind, head, tail, time, before='', line=(), to=None):
        """An open conversation that everyone hears, one person at a time. Whoever speaks may turn to someone, who goes next
        (`to` is who goes first, if anyone was turned to). Otherwise the floor is offered to whoever has had it least. Passing
        takes no time. After four remarks in a row between the same two, `line` being who spoke last, someone else gets in. It
        ends after `time` remarks, or once nobody has anything to add."""
        g, line = self.g, list(line)
        offered, passed = Counter(line), set()
        while (time > 0 or to) and not g.winner:  # (whoever the last speaker turned to may still answer)
            pair = set(line[-PACE['same_two']:])
            pair = pair if len(line) >= PACE['same_two'] and len(pair) == 2 else set()
            caller = line[-1] if line and to and to not in pair and to != line[-1] else None
            if caller:
                x = to
            else:
                free = [x for x in self.names if x not in passed and x not in pair and x not in line[-1:]]
                if not free:
                    return
                least = min(offered[x] for x in free)
                x = self.rng.choice([x for x in free if offered[x] == least])
            if time <= 0 and not caller:
                return
            offered[x] += 1
            left = f'about {time} more remark{"" if time == 1 else "s"} {before}' if time > 0 else f'the last word {before}'
            prompt = f'{head}: {caller + " turned to you, so you speak next" if caller else "the floor is yours"} ({left}). {tail}'
            if not g[x].seems_alive:
                prompt += ' (You are dead, but you can still talk.)'

            def heard(x, act):
                nonlocal to, passed, time
                say = clip(act.get('say'), WORDS[kind])
                to = self.turned_to(x, act) if say and time > 0 else None
                if say:
                    self.emit('say', {'speaker': x, 'text': say, **({'to': to} if to else {})})
                    line.append(x)
                    passed, time = set(), time - 1
                else:
                    passed.add(x)
            await self.turns({x: Request(kind, prompt, n, alive=g[x].seems_alive, mode='public')}, heard)

    def turned_to(self, name, action):
        """Who a speaker turns to, if they name someone."""
        to = action.get('turn_to')
        return to if to in self.names and to != name else None

    async def square(self, n):
        """The town square: the open conversation of the day, before nominations."""
        self.emit('header', {'text': f'Day {n} · town square'})
        await self.floor(n, 'beat', f'Day {n}, town square', 'Say something to the town, or nothing. No whispering now.',
                         remarks('town_square', len(self.names), n, self.public_beats), 'before nominations')

    def private_rounds(self, day):
        return private_rounds(day, self.private_beats)

    async def talk(self, n, k):
        """One round of private conversations. A player is in one at a time, as at a real table. Those still talking when the
        last round ended may stay together, which costs them this round too, or walk away (`stay`). Then, one by one
        in a random order, those still free see who else is free and may go up to one or two of them. Whoever was approached
        answers, and whoever spoke first has the last word."""
        self.emit('header', {'text': f'Day {n} · private time {k}'})
        total = self.private_rounds(n)
        left = total - k
        head = f'Day {n}, private time {k} of {total} ({left} more round{"" if left == 1 else "s"} today after this one)'
        stayed, leaving = await self.stay(n, k, head)
        queue = list(self.names)
        self.rng.shuffle(queue)
        talks, busy, missed = [], set(stayed), set()

        def approach(x, w):
            gone = [t for t in w['to'] if t in busy]
            if x not in busy and not gone:
                busy.update((x, *w['to']))
                talks.append((x, w['to']))
                self.meeting([x, *w['to']])
                self.emit('whisper', {'from': x, **w}, [x, *w['to']])
                return
            why = (f'{" and ".join(gone)} {"is" if len(gone) == 1 else "are"} already talking to someone else'
                   if x not in busy else 'Someone came to talk to you first')
            self.emit('notice', {'text': f'({why}, so your whisper was not sent.)'}, [x])
            if x not in missed:
                missed.add(x)
                queue.append(x)

        for x in [x for x in queue if x in leaving]:  # they left the last conversation to talk to someone else
            queue.remove(x)
            for w in self.whispers(x, {'whispers': leaving[x]}):
                approach(x, w)
        while queue := [x for x in queue if x not in busy]:
            x = queue.pop(0)
            free = [y for y in self.names if y != x and y not in busy]
            if not free:
                break
            act = (await self.private_turns(n, k, {
                x: f'{head} — you are free. Also free: {", ".join(free)}. You may go up to one or two of them and whisper to them, or send '
                   'nothing and wait to be approached.'}, {x: free}, picks=2))[x]
            if (act.get('say') or '').strip() and not act.get('whispers'):
                self.emit('notice', {'text': '(Nothing is said aloud in private time: to talk to someone, whisper to them.)'}, [x])
            for w in self.whispers(x, act):
                approach(x, w)
        opened = {x: set(to) for x, to in talks}
        ears = {t: self.with_(t, opened) for t in self.names if self.with_(t, opened)}
        answers = await self.reply(n, k, ears, {
            t: f'{head} — {who[0]} has come to talk to you{" and " + who[1] if who[1:] else ""}. Answer, or send nothing to end the conversation.'
            for t, who in ((t, [x for x in ears[t] if t in opened.get(x, ())] + [y for y in ears[t] if t not in opened.get(y, ())]) for t in ears)})
        said = {**stayed, **self.present(answers, ears)}
        starters = [x for x in self.names if (x in opened or x in self.began) and self.with_(x, said)]
        more = ' If they want to go on, you can both stay for the next round, instead of talking to others in it.' if left else ''
        last = await self.reply(n, k, {x: self.with_(x, said) for x in starters}, {
            x: f'{head} — {" and ".join(y for y in self.names if x in said.get(y, ()))} answered you. You may have the last word this round, or '
               f'send nothing to end the conversation.{more}' for x in starters})
        self.talking = last if left else {}

    def present(self, said, asked):
        """What was said, to those who hadn't walked away: whoever was `asked` and says nothing has left."""
        return {x: {y for y in to if y in said or y not in asked} for x, to in said.items()}

    def with_(self, x, said):
        """Who is in the conversation, as far as x has heard: those who spoke to x, and whoever they were speaking to as well."""
        return self.listed({z for y, to in said.items() if x in to for z in (y, *to)} - {x})

    def listed(self, names):
        """Some of the players, in seating order."""
        return [x for x in self.names if x in names]

    async def stay(self, n, k, head):
        """Conversations still going when the last round ended. Those who didn't have the last word choose first: reply, and
        spend this round on it too, or walk away. If anyone replied, the others choose the same way. Returns who said something to
        whom in the ones that go on, and what those who left for someone else want to whisper to them."""
        leaving, self.began = {}, []
        last, self.talking = self.talking if k > 1 else {}, {}
        choice = ('so you will not talk to anyone else in it. Or send nothing: you walk away, and are free to talk to someone else '
                  'this round. To go straight to someone else, whisper to them instead.')
        ears = {x: self.with_(x, last) for x in self.names if self.with_(x, last)}
        by = lambda x, said: ' and '.join(y for y in self.names if x in said.get(y, ()))
        replied = await self.reply(n, k, ears, {
            x: f'{head} — {by(x, last)} had the last word with you. Reply, and you stay and spend this round on this '
               f'conversation too, {choice}' for x in ears}, leaving)
        here = self.present(replied, ears)
        ears = {x: self.with_(x, here) for x in last if x not in ears and self.with_(x, here)}
        said = {**here, **await self.reply(n, k, ears, {
            x: f'{head} — {by(x, here)} stayed to go on talking to you. Answer, and you spend this round on this '
               f'conversation too, {choice}' for x in ears}, leaving)}
        # whoever spoke to each other is still in a conversation, and whoever only spoke to somebody who has left is not
        groups = {}
        for x in self.names:
            for y in said.get(x, ()):
                if x in said.get(y, ()):
                    whole = groups.get(x, {x}) | groups.get(y, {y})
                    groups.update({z: whole for z in whole})
        for x in replied:
            if x not in groups:
                gone = self.listed(replied[x])
                self.emit('notice', {'text': f'({" and ".join(gone)} walked away, so you are free this round.)'}, [x])
        for x in self.names:
            if x in groups and x == self.listed(groups[x])[0]:
                self.meeting(self.listed(groups[x]), still=True)
        self.began = [x for x in replied if x in groups]
        return {x: to & groups[x] for x, to in said.items() if x in groups}, leaving

    def meeting(self, players, still=False):
        """Everyone sees who is talking to whom, though not the words."""
        self.emit('meeting', {'players': players, 'still': still})

    async def reply(self, n, k, partners, prompts, leaving=None):
        """Each of these players may speak once more to the others in their conversation, all at the same moment, or to just one of
        them, which the other doesn't hear. Returns who spoke to whom. Writing to someone else is walking away: it is kept in
        `leaving`, for the round about to start, or else never sent."""
        prompts = {x: f'{prompt} (Only {" and ".join(partners[x])} will hear you' + ('; to leave one of them out, name only the other.)' if
                   partners[x][1:] else '.)') for x, prompt in prompts.items()}
        acts, spoke = await self.private_turns(n, k, prompts, partners), {}
        for x, who in partners.items():
            sent = [w for w in acts[x].get('whispers') or [] if isinstance(w, dict) and w.get('text')]
            # a whisper that names only people outside the conversation is not for these ears: it is never delivered to them
            others = [t for w in sent for t in w.get('to') or [] if t in self.names and t != x]
            if others and not set(others) & set(who):
                if leaving is not None:
                    leaving[x] = sent
                    continue
                self.emit('notice', {'text': f'(Your whisper to {" and ".join(dict.fromkeys(others))} was not sent: you were talking to '
                                             f'{" and ".join(who)}, and have now left them.)'}, [x])
                continue
            said = [w['text'] for w in sent] + [acts[x].get('say')]
            to = [t for t in who if t in others] or who
            if missing := [t for t in dict.fromkeys(others) if t not in who]:
                self.emit('notice', {'text': f'({" and ".join(missing)} did not hear you: you were talking to {" and ".join(who)}.)'}, [x])
            for msg in self.whispers(x, {'whispers': [{'to': to, 'text': next((t for t in said if t), '')}]}):
                self.emit('whisper', {'from': x, **msg}, [x, *msg['to']])
                spoke[x] = set(msg['to'])
        return spoke

    async def private_turns(self, n, k, prompts, to, picks=0):
        """A private turn for each player in `prompts`. `to`: whom each may talk to, for a person's page: they pick up to
        `picks` of them, or with 0 it goes to all of them (a reply)."""
        return await self.turns({x: Request('beat', prompt + ('' if self.g[x].seems_alive else ' (You are dead, but you can still whisper.)'),
                                               n, beat=k, alive=self.g[x].seems_alive, mode='private', options=to[x], n_targets=picks)
                                 for x, prompt in prompts.items()})

    async def madness(self):
        """Whether a "mad" player has broken their madness and is executed for it, which ends the day. Asked before
        nominations open, and again at the end of the day if nobody is about to be executed."""
        g = self.g
        for p in g.living():
            told = next((e.detail for e in g.effects if e.kind == 'mad' and e.target == p.name and g._sourced(e)
                         and e.source not in g.impaired_names()), None)
            must = [m for m in ((told, True) if told else None, ROLES[p.ability].mad(self, p)) if m]
            if not must or p.name in self.today.setdefault('judged', []):
                continue
            speech, broke = self.speech(p), False
            for what, claim in must:  # (a Mutant can be mad in both ways at once)
                broke = broke or await self.referee.broke_madness(p, what, claim, speech, self, earlier=self.speech_before(p) if claim else ())
            if broke:
                self.today['judged'].append(p.name)  # one decision a day: caught and spared is spared
                if self.decide(yes_choice(f'madness:{p.name}', POLICY['mad_executed_evil' if p.evil else 'mad_executed']))['yes']:
                    self.execute(p.name, by='storyteller')
                    return True
        return False

    SAID = {'say': 'speaker', 'nomination': 'nominator', 'defense': 'nominee', 'vote': 'voter'}  # who is talking, by kind of event

    async def hear_claims(self):
        """Note who each evil player claims to be, from what they have said to good players: the Storyteller runs the evil
        team's game too, and when they have to lie, the lie usually fits (POLICY['lie_backs_evil'])."""
        g, news = self.g, {}
        for e in self.events[g.heard:]:  # (before tonight's changes: whoever was good when they heard it)
            d = e['data']
            who = d.get('from') if e['kind'] == 'whisper' else d.get(self.SAID.get(e['kind']))
            if who and d.get('text') and (e['kind'] != 'whisper' or any(not g[x].evil for x in d['to'])):
                news.setdefault(who, []).append(d['text'])
        g.heard = len(self.events)
        for x, lines in news.items():
            g.said.setdefault(x, []).extend(lines)
        talked = [p for p in g.players if p.evil and not p.deluded and p.name in news]
        claims = await asyncio.gather(*(self.referee.claimed(p, g.said[p.name], self) for p in talked))
        g.covers = {**{x: c for x, c in g.covers.items() if g[x].evil},
                    **{p.name: c for p, c in zip(talked, claims) if c in g.script.good}}

    def speech_before(self, p):
        """What p has said to the whole town on earlier days."""
        return [e['data']['text'] for e in self.events if e['day'] < self.day and e['phase'] != 'night' and e['kind'] in self.SAID
                and e['data'].get('text') and e['data'].get(self.SAID[e['kind']]) == p.name]

    def speech(self, p, all_days=False):
        """What the Storyteller has heard p say today (or all game): all of it in town, and now and then a whisper."""
        out = []
        for e in self.events:
            d = e['data']
            if (e['day'] != self.day and not all_days) or e['phase'] == 'night' or not d.get('text'):
                continue
            if e['kind'] == 'whisper' and d['from'] == p.name:
                heard = self.today.setdefault('overheard', {})
                if e['seq'] not in heard:
                    heard[e['seq']] = self.decide(yes_choice(f'overhear:{p.name}', POLICY['overhear']))['yes']
                if heard[e['seq']]:
                    out.append(f'(whispered to {" and ".join(d["to"])}) {d["text"]}')
            elif e['kind'] in self.SAID and d.get(self.SAID[e['kind']]) == p.name:
                out.append(d['text'])
        return out

    def execute(self, name, by=None):
        g, p = self.g, self.g[name]
        self.executed_today = True
        saved = self.saved(p, 'execution', spend=True) if p.alive else None
        dies = p.alive and not saved
        self.emit('execution', {'player': name, 'died': dies and p.seems_alive,
                                **({'survived': True} if saved and p.seems_alive else {}),
                                **({'by': by} if by else {})})
        if dies:
            g.alive_at_execution = g.alive_count()
            ending = ROLES[p.ability].on_execution(self, p)
            self.kill(p, 'execution')
            g.executed_death = name
            if ending:
                g.winner, g.reason = ending
        for q in g.players:
            if not g.winner:
                ROLES[q.ability].after_execution(self, q, p)
        g.check_victory()

    def nominated(self, nominator, nominee):
        """Abilities set off by a nomination. Returns True if one of them ends the day."""
        g = self.g
        return any([ROLES[q.ability].on_nomination(self, q, g[nominator], g[nominee]) for q in g.players])

    def vote_order(self, nominee):
        i = self.names.index(nominee)
        return [self.names[(i + k) % len(self.names)] for k in range(1, len(self.names) + 1)]

    async def vote(self, nominee, block, top):
        g, n = self.g, self.day
        needed = math.ceil(len(g.seeming_alive()) / 2)
        required = max(needed, top + 1)
        yes, acts, early = [], {}, {}

        async def ask_vote(voter):
            p = g[voter]
            lines = [f'Vote: should {nominee} be executed? It takes {required} yes votes to put them on the block']
            if block:
                lines[0] += f' (replacing {block}, who has {top}; {top} would be a tie, and nobody would be executed)'
            elif top:
                lines[0] += f' (more than the {top} of an earlier tied vote)'
            lines[0] += '.'
            lines.append(f'Yes so far: {", ".join(yes) if yes else "none"} ({len(yes)}).')
            if not p.seems_alive:
                lines.append('You are dead: voting yes uses your one ghost vote.')
            leader = ROLES[p.ability].votes_with(self, p)
            if leader:  # poisoned or not: the Butler can't tell
                up = leader in yes or early.get(leader, (False,))[0]
                lines.append(f'Your master is {leader}: their hand is {"up, so you may vote" if up else "down, so you may not vote yes"}.')
            lines.append('Set `vote` to true or false; `say` may hold a very short remark (optional; don\'t just restate your vote).')
            a = (await self.turns({voter: Request('vote', ' '.join(lines), n, options=[nominee])}))[voter]
            if not isinstance(a.get('vote'), bool):  # no vote given: ask once more rather than assume no
                again = f'Your vote was missing. Set `vote` to true (yes) or false (no): should {nominee} be executed?'
                a = (await self.turns({voter: Request('vote', again, n, options=[nominee])}))[voter]
            acts[voter] = a
            return a.get('vote') is True, clip(a.get('say'), WORDS['vote'])

        def can_vote(q):
            return q.seems_alive or q.ghost_vote

        for voter in self.vote_order(nominee):
            p = g[voter]
            if not can_vote(p):
                continue
            leader = ROLES[p.ability].votes_with(self, p)
            master = g[leader] if leader else None
            if master and master.name not in acts and can_vote(master):
                # hands go up together: a master who votes later is asked now, so the Butler can see whether
                # their hand is up (the master's vote is still shown at their own seat)
                early[master.name] = await ask_vote(master.name)
            v, remark = early.pop(voter) if voter in early else await ask_vote(voter)
            if v and leader and g.works(p, p.character) and not (leader in yes or early.get(leader, (False,))[0]):
                v, remark = False, ''  # a Butler may only raise their hand while their master's is up
                self.emit('notice', {'text': f'(Your master {leader} is not voting yes, so you cannot vote.)'}, [voter])
            ghost = v and not p.seems_alive
            if ghost:
                p.ghost_vote = False
            self.emit('vote', {'voter': voter, 'nominee': nominee, 'yes': v, 'ghost': ghost, 'text': remark})
            if v:
                yes.append(voter)
                self.today['demon_voted'] = self.today.get('demon_voted') or g.is_demon(p)
        count = len(yes)
        if count >= needed and count > top:
            block, top, outcome = nominee, count, 'block'
        elif count >= needed and count == top:
            block, outcome = None, 'tie'
        else:
            outcome = 'short'
        self.emit('vote_result', {'nominee': nominee, 'votes': count, 'needed': required, 'outcome': outcome,
                                  'voters': yes})
        await self.claims({x: acts[x] for x in self.vote_order(nominee) if x in acts})  # (nobody interrupts a vote)
        return block, top

    async def nominations(self):
        """Rounds until a call, and then a last call, get no nomination. Each round: every living player who hasn't
        nominated today is asked at once whether to nominate (if several do, one is taken at random,
        as when hands go up together); then the accusation, the defense, an open floor, the
        clockwise vote, and a shorter open floor to react to it."""
        g, n = self.g, self.day
        self.phase = 'nominations'
        self.emit('nominations_open', {})
        nominators, nominees = set(), set()
        block, top, last_call = None, 0, False
        while not g.winner:
            eligible = [p.name for p in g.seeming_alive() if p.name not in nominators]
            options = [x for x in self.names if x not in nominees]
            if not eligible or not options:
                break
            status = (f'{block} is on the block with {top} votes.' if block else
                      f'Nobody is on the block (an earlier vote tied at {top}).' if top else 'Nobody is on the block yet.')
            prompt = (f'Day {n}, {"last call for nominations: nobody nominated, and the day ends if nobody does now" if last_call else "nominations"}. {status} Already nominated today: {", ".join(sorted(nominees)) or "nobody"}. '
                      'You may nominate someone (set `nominate`; your `say` is the accusation), or pass. Only '
                      'nominations are heard now: the floor opens after the defense. No whispering now.')
            acts = await self.turns({name: Request('nominate', prompt, n, options=options) for name in eligible}, lambda x, act: None)
            if g.winner:
                return
            noms = [(name, acts[name]['nominate'], clip(acts[name].get('say'), WORDS['nominate']))
                    for name in eligible if acts[name].get('nominate') in options]
            if not noms and last_call:
                break
            last_call = not noms
            if last_call:
                self.emit('notice', {'text': '(Nobody nominates. Last call: if nobody does now, the day ends.)'})
                continue
            nominator, nominee, accusation = self.rng.choice(noms)
            for other, t, _ in noms:
                if other != nominator:
                    also = 'theirs' if t == nominee else f'their nomination of {nominee}'
                    self.emit('notice', {'text': f'(You and {nominator} spoke at once, and {also} was taken, at random, not your '
                                                 f'nomination of {t}. You can nominate again later.)'}, [other])
            nominators.add(nominator)
            self.today['minion_nominated'] = self.today.get('minion_nominated') or g[nominator].character in self.script.minions
            nominees.add(nominee)
            self.emit('nomination', {'nominator': nominator, 'nominee': nominee, 'text': accusation})
            if self.nominated(nominator, nominee) or g.winner:
                return
            by = 'you have nominated yourself' if nominator == nominee else f'{nominator} has nominated you'

            def heard(x, act):
                turned = self.turned_to(x, act)
                self.emit('defense', {'nominee': x, 'text': clip(act.get('say'), WORDS['defense']), **({'to': turned} if turned else {})})
            d = await self.turns({nominee: Request('defense', f'Day {n}: {by}. Give your defense in `say`.', n)}, heard)
            to = self.turned_to(nominee, d[nominee])
            await self.floor(n, 'comment', f'Day {n}, the nomination of {nominee}',
                             'Say something to the town before the vote, or nothing (don\'t just announce your vote). No whispering now.',
                             remarks('before_vote', len(self.names), len(nominees)), 'before the vote', [nominator, nominee], to)
            if g.winner:
                return
            block, top = await self.vote(nominee, block, top)
            if g.winner or await self.madness():
                return
            await self.floor(n, 'comment', f'Day {n}, after the vote on {nominee}', 'React to it, or say nothing. No whispering now.',
                             remarks('after_vote', len(self.names)), 'before the next call for nominations')
        if g.winner:
            return
        if block:
            self.execute(block)
        elif not await self.madness():
            self.emit('no_execution', {})

    async def countdown(self, options):
        """The Boomdandy's countdown: everybody, dead or alive, points at a player at the same moment, and whoever has
        the most fingers pointing at them dies. A tie kills nobody."""
        n = self.day
        await self.floor(n, 'comment', f'Day {n}, the countdown has begun', 'Say who the town should point at, or nothing. '
                         'After this everyone points at once.', remarks('countdown', len(self.names)), 'before everyone points')
        if self.g.winner:
            return
        requests = {x: Request('point', f'Day {n}, the countdown ends: point at the player you want to die (`targets`). Everyone '
                                        'points at the same moment, dead players too.', n, options=options, n_targets=1,
                               alive=self.g[x].seems_alive) for x in self.names}
        acts = await self.turns(requests)
        fingers = {x: self.targets(x, acts[x], requests[x])[0] for x in self.names}
        counts = sorted(((list(fingers.values()).count(x), x) for x in options), reverse=True)
        died = counts[0][1] if len(counts) == 1 or counts[0][0] > counts[1][0] else None
        self.emit('pointing', {'fingers': fingers, 'died': died})
        if died:
            self.kill(self.g[died], 'boomdandy')
            self.g.check_victory()

    async def daytime(self, n):
        g = self.g
        g.executed_death, self.executed_today = None, False
        for k in range(1, self.private_rounds(n) + 1):
            await self.talk(n, k)
        if self.public_beats:
            await self.square(n)
        if g.winner:
            return
        self.probe('nominations')
        if not await self.madness():
            await self.nominations()
        for p in g.players:
            if not g.winner:
                await ROLES[p.ability].aftermath(self, p)
        if g.winner:
            return
        for p in g.players:
            if not g.winner:
                ROLES[p.ability].day_end(self, p)
        if not g.check_victory():
            await self.last_words(self.died_today)
