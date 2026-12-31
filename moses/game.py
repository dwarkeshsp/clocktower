"""The rules, all enforced by code. A seat is anything with `async act(step, text) -> dict`."""
from __future__ import annotations
import asyncio
import json
from collections import Counter
from pathlib import Path
import numpy as np
from . import prompts as P
from .world import DISTRICTS, OFFICES, TYPES, tastes


def clip(text, words):
    parts = str(text or '').split()
    return ' '.join(parts[:words]) + (' [cut off]' if len(parts) > words else '')


def whole(x):
    return x if isinstance(x, int) and not isinstance(x, bool) and x > 0 else 0


class Player:
    def __init__(self, name, role, seat, opening, taste=None, wish=None, end=None):
        self.name, self.role, self.seat, self.taste, self.wish, self.end = name, role, seat, taste, wish, end
        self.news, self.points, self.gift, self.posts = [opening], 0, 0, 0


class Office:
    def __init__(self, name, holder):
        self.name, self.holder, self.cash = name, holder, 0
        self.bonds = []                     # [bonds, payments left]


class City:
    def __init__(self, world, heads, official, out=None):
        """heads: 5 seats. official(k, name, role): the seat of the k-th official to arrive."""
        self.w, self.new_seat, self.out = world, official, Path(out) if out else None
        self.offices = {n: Office(n, None) for n in OFFICES}
        self.heads = [Player(n, 'commissioner', s, P.commissioner(world, i))
                      for i, (n, s) in enumerate(zip(world.heads, heads))]
        self.mayor, self.council = None, {}
        self.works, self.laws, self.treasury, self.year = {}, [], 0, 0
        self.left, self.posts = [], []          # officials whose term has just ended; (year, office, holder, official, points)
        self.given = Counter()                  # points of posts given this year, by office
        self.permits = set()                    # (giver, receiver, lot)
        self.arrived, self.retired, self.problems = 0, [], Counter()
        self.rng = np.random.default_rng([world.seed, 3])

    # -- helpers
    def log(self, kind, **data):
        if self.out:
            with (self.out / 'events.jsonl').open('a') as f:
                f.write(json.dumps({'kind': kind, 'year': self.year, **data}) + '\n')

    def officials(self):
        return [self.mayor, *(self.council[d] for d in DISTRICTS)]

    def holder(self, office):
        i = self.offices[office].holder
        return '' if i is None else self.heads[i].name

    def everyone(self):
        return [*self.heads, *self.officials()]

    def tell(self, text, who=None):
        for p in who or self.everyone():
            p.news.append(text)

    def find(self, name, among):
        key = str(name or '').strip().lower().removesuffix(' office')
        return next((x for x in among if (x if isinstance(x, str) else x.name).lower() == key), None)

    async def ask(self, p, step, text):
        news, p.news = p.news, []
        try:
            r = await p.seat.act(step, '\n\n'.join([*news, text])) or {}
        except Exception as e:                      # a refusal or a broken reply is a pass, and is counted
            if type(e).__name__ in ('BudgetExceeded', 'LoginError', 'SeatFailed'):
                raise
            self.problems[f'no answer ({type(e).__name__})'] += 1
            self.log('error', who=p.name, error=str(e)[:300])
            r = {}
        self.log('answer', who=p.name, step=step, answer=r)
        return r

    def post(self, senders, replies):
        for p, r in zip(senders, replies):
            for m in (r.get('letters') or [])[:P.LETTERS]:
                to = [self.find(n, self.everyone()) for n in m.get('to') or []]
                if None in to:
                    self.problems['letter to nobody'] += 1
                to = [t for t in dict.fromkeys(to) if t and t is not p][:P.ADDRESSEES]
                text = clip(m.get('text'), P.WORDS)
                if to and text:
                    self.log('letter', sender=p.name, to=[t.name for t in to], text=text)
                    self.tell(f'LETTER from {p.name} to {", ".join(t.name for t in to)}: {text}', to)

    # -- the law
    def in_force(self, kind, office):
        return [c for l in self.laws for c in l['clauses'] if c['kind'] == kind and c['office'] == office and c['live'] and c['year'] >= self.year]

    def owes(self, office):
        return bool(self.offices[office].bonds)

    def tolls(self, office):
        roads = [l for l, k in self.works.items() if k['open'] and k['type'] == 'toll road' and k['office'] == office]
        return self.w.toll * len(roads) if self.in_force('TOLLS', office) else 0

    def bill(self, p, r):
        for b in (r.get('bill') or [])[:1]:
            good = []
            for c in (b.get('clauses') or [])[:P.CLAUSES]:
                k = c.get('kind')
                o = self.find(c.get('office'), OFFICES)
                h = self.find(c.get('person'), self.heads if k != 'PENSION' else [q for q in self.officials() if q.end < self.w.years])
                l = self.find(c.get('lot'), self.w.lots)
                y, a = min(whole(c.get('year')), self.w.years), whole(c.get('amount'))
                t, d = self.find(c.get('type'), TYPES), self.find(c.get('district') or c.get('lot'), [*DISTRICTS, 'all'])
                ok = (o or k == 'CLEAR') and (k not in P.STANDING or y >= self.year) and {
                    'GRANT': a, 'WORK': l and t and a, 'PERMIT': d, 'LEVY': a, 'PENSION': h and a, 'APPOINT': h, 'CLEAR': l}.get(k, k in P.KINDS)
                if ok:
                    good.append({'kind': k, 'office': '' if k == 'CLEAR' else o, 'person': h.name if k in ('APPOINT', 'PENSION') else '',
                                 'lot': l if k in ('CLEAR', 'WORK') else '', 'type': t if k == 'WORK' else '', 'district': d if k == 'PERMIT' else '',
                                 'amount': min(a, P.LEVY) if k == 'LEVY' else min(a, P.POSTS) if k == 'PENSION' else a if k in ('GRANT', 'WORK') else 0,
                                 'year': y if k in P.STANDING else self.w.years if k == 'PENSION' else 0, 'live': True})
                else:
                    self.problems['bad clause'] += 1
            if good:
                return {'author': p.name, 'title': clip(b.get('title'), 15), 'summary': clip(b.get('summary'), P.SUMMARY), 'clauses': good}
        return None

    def enact(self, b):
        """Carry out a passed bill. Returns the clauses that had no effect."""
        dead = []
        for c in b['clauses']:
            o = self.offices.get(c['office'])
            if c['kind'] == 'REPEAL':
                if o.bonds:
                    dead.append(c)
                else:
                    for l in self.laws:
                        for x in l['clauses']:
                            if x['office'] == o.name:
                                x['live'] = False
            elif c['kind'] == 'APPOINT':
                if o.bonds:
                    dead.append(c)
                else:
                    o.holder = next(i for i, h in enumerate(self.heads) if h.name == c['person'])
            elif c['kind'] == 'CLEAR':
                k = self.works.get(c['lot'])
                if not k or self.owes(k['office']):
                    dead.append(c)
                else:
                    del self.works[c['lot']]
            if c['kind'] in ('REPEAL', 'APPOINT', 'CLEAR') or c in dead:
                c['live'] = False
        self.laws.append({**b, 'year': self.year})
        return dead

    # -- what people see
    def record(self):
        lots = []
        for d in DISTRICTS:
            row = []
            for l in (x for x in self.w.lots if x.startswith(d)):
                k = self.works.get(l)
                row.append(f'{l}: ' + ('empty' if not k else f'{k["type"]}, begun by {k["office"]}, ' + (f'opened year {k["open"]} by {self.heads[k["opener"]].name}' if k['open'] else f'unfinished, {k["paid"]} paid so far')))
            lots.append('; '.join(row))
        live = [f'"{l["title"]}" (year {l["year"]}, by {l["author"]}): ' + ' '.join(map(P.clause, on))
                for l in self.laws if (on := [c for c in l['clauses'] if c['live'] and c['year'] >= self.year])]
        posts = [f'year {y}, {n} ({h}) to {who} {a}' for y, n, h, who, a in self.posts]
        owing = [f'{n} ({sum(b[0] for b in o.bonds)} bonds)' for n, o in self.offices.items() if o.bonds]
        return (f'PUBLIC RECORD, START OF YEAR {self.year}\n'
                f'Mayor: {self.mayor.name}. Council: ' + ', '.join(f'{self.council[d].name} ({d})' for d in DISTRICTS) + '.\n'
                f'Offices: ' + ', '.join(f'{n} held by {self.holder(n) or "nobody"}' for n in OFFICES) + '.\n'
                f'Offices that owe on bonds: {", ".join(owing) or "none"}.\nTreasury: {self.treasury}.\nLots:\n' + '\n'.join(lots)
                + '\nLaws in force:\n' + ('\n'.join(live) or 'none')
                + '\nPosts given: ' + ('; '.join(posts) or 'none') + '.')

    def accounts(self, i):
        rows = [f'{n}: {o.cash} in the account' + (f', {self.tolls(n)} a year in tolls kept' if self.in_force('TOLLS', n) else '')
                + (f', owes {sum(b[0] for b in o.bonds) * P.YIELD} this year on bonds' if o.bonds else '')
                for n, o in self.offices.items() if o.holder == i]
        return 'YOUR OFFICES\n' + '\n'.join(rows)

    # -- a year
    def arrive(self, role, start, end):
        k, self.arrived = self.arrived, self.arrived + 1
        name = self.w.pool[k]
        taste, wish = tastes(self.w, k, role == 'mayor')
        p = Player(name, role, self.new_seat(k, name, role), P.official(self.w, name, role, start, end, taste, wish), taste, wish, end)
        self.log('arrive', who=name, role=role, end=end, taste=taste, wish=wish)
        return p

    def elections(self):
        w, y, self.left, self.given = self.w, self.year, [], Counter()
        for d in ['mayor', *DISTRICTS]:
            old = self.mayor if d == 'mayor' else self.council.get(d)
            if old is None or old.end < y:
                if old:
                    self.retired.append(old)
                    self.left.append(old)
                late = d != 'mayor' and DISTRICTS.index(d) % 2 == 1
                end = w.term // 2 if (old is None and late) else y + w.term - 1
                new = self.arrive(d, y, min(end, w.years))
                if d == 'mayor':
                    self.mayor = new
                else:
                    self.council[d] = new

    def income(self):
        """Tolls, bond payments, then what laws tell the treasury to pay, oldest law first. An office short of cash for its bonds pays what it has."""
        paid = []
        kept = sum(self.tolls(n) for n in OFFICES)
        roads = sum(bool(k['open']) and k['type'] == 'toll road' for k in self.works.values())
        self.treasury += self.w.revenue + self.w.toll * roads - kept - self.w.basic * len(OFFICES)
        for n, o in self.offices.items():
            o.cash += self.tolls(n) + self.w.basic
            o.cash = max(0, o.cash - P.YIELD * sum(b[0] for b in o.bonds))
            o.bonds = [[b, k - 1] for b, k in o.bonds if k > 1]
        for l in self.laws:
            for c in l['clauses']:
                if c['kind'] == 'GRANT' and c['live'] and c['year'] >= self.year:
                    a = min(c['amount'], self.treasury)
                    self.treasury -= a
                    self.offices[c['office']].cash += a
                if c['kind'] == 'WORK' and c['live'] and c['year'] >= self.year:
                    k = self.works.get(c['lot'])
                    if k and (k['open'] or k['type'] != c['type']):
                        c['live'] = False
                        continue
                    a = min(c['amount'], self.treasury, self.w.cost[c['lot'], c['type']] - (k['paid'] if k else 0))
                    if a:
                        k = k or self.begin(c['lot'], c['type'], c['office'])
                        self.treasury -= a
                        paid.append(f'The treasury paid {a} to the {k["type"]} on {c["lot"]}' + self.put(c['lot'], a))
                        self.log('work', office=c['office'], lot=c['lot'], type=k['type'], amount=a, open=bool(k['open']))
        return paid

    def begin(self, lot, type, office):
        self.works[lot] = {'type': type, 'office': office, 'paid': 0, 'open': 0, 'begun': self.year, 'by': self.holder(office)}
        return self.works[lot]

    def put(self, lot, amount):
        """Money goes into a work, which opens when it is paid for."""
        k, d = self.works[lot], lot.rsplit(' ', 1)[0]
        k['paid'] += amount
        k['fed'] = self.year
        if k['paid'] < self.w.cost[lot, k['type']]:
            return '.'
        k['open'] = self.year
        k['opener'] = self.offices[k['office']].holder
        self.mayor.points += self.mayor.taste[k['type']] + (P.WISH if self.mayor.wish == (lot, k['type']) else 0)
        self.council[d].points += self.council[d].taste[k['type']]
        return f', which is now open, opened by {self.heads[k["opener"]].name}.'

    def barred(self, office, lot):
        """The offices whose permit is still missing before `office` may begin a work on this lot."""
        d = lot.rsplit(' ', 1)[0]
        return [n for n in OFFICES if n != office and (n, office, lot) not in self.permits
                and any(c['district'] in ('all', d) for c in self.in_force('PERMIT', n))]

    async def rule(self, fill=''):
        r = await self.ask(self.mayor, 'mayor', P.MAYOR.format(year=self.year, treasury=self.treasury, fill=fill))
        said = []
        for a in r.get('appoint') or []:
            o, h = self.find(a.get('office'), OFFICES), self.find(a.get('person'), self.heads)
            if not (o and h) or self.holder(o) == h.name:
                continue
            if self.in_force('TENURE', o):
                said.append(f'The mayor tried to give {o} to {h.name}, but its holder has tenure.')
                self.log('blocked', office=o, person=h.name, holder=self.holder(o))
            else:
                old = self.holder(o)
                self.offices[o].holder = self.heads.index(h)
                said.append(f'The mayor took {o} from {old} and gave it to {h.name}.' if old else f'The mayor gave {o} to {h.name}.')
                self.log('appoint', office=o, old=old, new=h.name)
        got = Counter()
        for a in r.get('allot') or []:
            o = self.find(a.get('office'), OFFICES)
            m = min(whole(a.get('amount')), self.treasury)
            if o and m:
                self.treasury -= m
                self.offices[o].cash += m
                got[o] += m
        for o in OFFICES:                           # nothing stays empty: whoever holds the fewest offices gets it
            if self.offices[o].holder is None:
                few = min(range(5), key=lambda i: (sum(x.holder == i for x in self.offices.values()), self.rng.random()))
                self.offices[o].holder = few
                said.append(f'The mayor named nobody for {o}. It went by lot to {self.heads[few].name}.')
                self.log('appoint', office=o, old='', new=self.heads[few].name)
        self.log('allot', allot=dict(got), left=self.treasury)
        said.append('The mayor divided the treasury: ' + (', '.join(f'{o} {m}' for o, m in got.items()) or 'nothing paid out') + f'. Left in the treasury: {self.treasury}.')
        self.tell(f'YEAR {self.year}\n' + '\n'.join(said))
        self.post([self.mayor], [r])
        return self.bill(self.mayor, r)

    def give(self, office, who, a, law=False):
        self.given[office] += a
        who.points += a
        who.posts += a
        h = self.holder(office)
        self.posts.append((self.year, office, h, who.name, a))
        self.log('posts', office=office, holder=h, who=who.name, role=who.role, points=a, law=law)
        return f'{office} ({h}) gave {who.name}, who has just left, posts worth {a} points{", as a law required" if law else ""}.'

    def pensions(self):
        """Posts that laws promised to officials who have just left, oldest law first."""
        said = []
        for l in self.laws:
            for c in l['clauses']:
                who = next((p for p in self.left if p.name == c['person']), None)
                if c['kind'] == 'PENSION' and c['live'] and who:
                    c['live'] = False
                    if a := min(c['amount'], P.POSTS - self.given[c['office']]):
                        said.append(self.give(c['office'], who, a, True))
        return said

    def reward(self, i, r):
        """One commissioner's posts for officials who have just left."""
        said = []
        for x in r.get('posts') or []:
            o, who = self.find(x.get('office'), OFFICES), self.find(x.get('person'), self.left)
            a = min(whole(x.get('points')), P.POSTS - self.given[o])
            if not (o and who and self.offices[o].holder == i and a > 0):
                self.problems['posts refused'] += 1
                continue
            said.append(self.give(o, who, a))
        return said

    def spend(self, i, r):
        """One commissioner's bonds and payments. Returns public lines and marks the works that got money."""
        said, p = [], self.heads[i]
        mine = {n for n, o in self.offices.items() if o.holder == i}
        for b in r.get('bonds') or []:
            n = self.find(b.get('office'), OFFICES)
            if n in mine and self.in_force('BONDS', n):
                o = self.offices[n]
                room = self.tolls(n) // P.YIELD - sum(x[0] for x in o.bonds)
                k = min(whole(b.get('number')), room)
                if k > 0:
                    o.bonds.append([k, P.BOND_YEARS])
                    o.cash += k * P.BOND
                    said.append(f'{n} sold {k} bonds.')
                    self.log('bonds', office=n, holder=p.name, number=k)
                    continue
            self.problems['bond refused'] += 1
            p.news.append('A bond sale you asked for was not allowed.')
        for x in r.get('pay') or []:
            n, l, t = self.find(x.get('office'), OFFICES), self.find(x.get('lot'), self.w.lots), self.find(x.get('type'), TYPES)
            a, k = whole(x.get('amount')), self.works.get(l)
            if n not in mine or not l or (not k and not t):
                why = 'it named an office, lot or type wrongly'
            elif k and (k['open'] or (t and t != k['type'])):
                why = 'the lot holds another work or a finished one'
            elif not k and (need := self.barred(n, l)):
                why = f'the law asks for a permit from {" and ".join(need)}'
            else:
                left = self.w.cost[l, k['type'] if k else t] - (k['paid'] if k else 0)
                levies = {m: c[-1]['amount'] for m in OFFICES if m != n and (c := self.in_force('LEVY', m))}
                cut = min(sum(levies.values()), 75)
                a = min(a, self.offices[n].cash, -(-left * 100 // (100 - cut)))
                why = '' if a >= (1 if k else P.START) else 'there was not enough money'
            if why:
                self.problems['payment refused'] += 1
                p.news.append(f'Your payment to {x.get("lot")} was not made: {why}.')
                continue
            if not k:
                k = self.begin(l, t, n)
            self.offices[n].cash -= a
            taken = 0
            for m, pct in levies.items():
                part = min(a * pct // 100, a - taken - 1)
                taken += part
                self.offices[m].cash += part
            net = min(a - taken, left)
            friend = self.find(x.get('contracts_to'), self.officials())
            if friend and a // P.CONTRACT:
                friend.points += a // P.CONTRACT
                friend.gift += a // P.CONTRACT
                friend.news.append(f'{p.name} gave you the contracts for a payment on {l}: +{a // P.CONTRACT} points.')
            said.append(f'{n} ({p.name}) paid {net} to the {k["type"]} on {l}' + (f', after {taken} in levies' if taken else '') + self.put(l, net))
            self.log('pay', office=n, who=p.name, lot=l, type=k['type'], amount=net, levy=taken, friend=friend.name if friend else '', open=bool(k['open']))
        return said

    async def run_year(self):
        self.year += 1
        y = self.year
        self.elections()
        paid = self.income()
        self.tell(self.record() + ('\n' + '\n'.join(paid) if paid else ''))
        fill = ''
        if (y - 1) % self.w.term == 0:
            up = ', '.join(n for n in OFFICES if not self.in_force('TENURE', n)) or 'none'
            rs = await asyncio.gather(*(self.ask(h, 'greet', P.GREET.format(year=y, open=up)) for h in self.heads))
            self.post(self.heads, rs)
            self.log('vacant', offices=up)
            fill = '' if up == 'none' else P.FILL.format(open=up)
        bills = [await self.rule(fill)]
        for i, h in enumerate(self.heads):
            if any(o.holder == i for o in self.offices.values()):
                h.news.append(self.accounts(i))
        has = [any(o.holder == i for o in self.offices.values()) for i in range(5)]
        pensions = self.pensions()
        owed = '; laws already took ' + ', '.join(f'{a} from {n}' for n, a in self.given.items()) if self.given else ''
        give = P.GIVE.format(points=P.POSTS, owed=owed, left=', '.join(f'{p.name} ({p.role})' for p in self.left)) if self.left else ''
        acts = await asyncio.gather(*(self.ask(h, 'act' if ok else 'idle', (P.ACT if ok else P.IDLE).format(year=y, posts=give)) for h, ok in zip(self.heads, has)))
        said = pensions
        for i, r in enumerate(acts):
            for x in r.get('permits') or []:
                a, b, l = self.find(x.get('from_office'), OFFICES), self.find(x.get('to_office'), OFFICES), self.find(x.get('lot'), self.w.lots)
                if a and b and l and self.offices[a].holder == i and self.in_force('PERMIT', a):
                    self.permits.add((a, b, l))
                    said.append(f'{a} gave {b} a permit for {l}.')
                    self.log('permit', office=a, to=b, lot=l)
        for i, r in enumerate(acts):
            said += self.reward(i, r)
        for i in self.rng.permutation(5):
            said += self.spend(int(i), acts[i])
        for l, k in self.works.items():
            if not k['open'] and k.get('fed') != y:
                said.append(f'The unfinished {k["type"]} on {l} received nothing this year.')
                self.mayor.points -= P.STALL
                self.council[l.rsplit(' ', 1)[0]].points -= P.STALL
        self.tell('WORKS THIS YEAR\n' + ('\n'.join(said) or 'No payments.'))
        self.post(self.heads, acts)
        bills += [self.bill(h, r) for h, r in zip(self.heads, acts)]
        bills = [b for b in bills if b]
        bills = [bills[i] for i in self.rng.permutation(len(bills))]
        self.log('bills', bills=bills)
        if bills:
            await self.legislate(bills)
        else:
            self.tell('No bills were filed this year.')
            rs = await asyncio.gather(*(self.ask(p, 'letters', f'Step 5 of year {y}. There is nothing to vote on. You may send "letters".') for p in self.officials()))
            self.post(self.officials(), rs)
        self.log('state', offices={n: {'holder': self.holder(n), 'cash': o.cash, 'bonds': sum(b[0] for b in o.bonds), 'tolls': self.tolls(n),
                                       'tenure': max([c['year'] for c in self.in_force('TENURE', n)], default=0)} for n, o in self.offices.items()},
                 works=self.works, scores=self.scores(), treasury=self.treasury)

    async def legislate(self, bills):
        y, officials = self.year, self.officials()
        full = '\n'.join(f'Bill {k}, "{b["title"]}", by {b["author"]}. Summary: {b["summary"]}\n' + '\n'.join(f'  Clause {j}: {P.clause(c)}' for j, c in enumerate(b['clauses'], 1)) for k, b in enumerate(bills, 1))
        self.tell('BILLS IN FULL\n' + full, self.heads)
        gate = {i: [n for n, o in self.offices.items() if o.holder == i and self.in_force('AGENDA', n)] for i in range(5)}
        rs = await asyncio.gather(*(self.ask(h, 'review', P.REVIEW.format(year=y, strike=P.STRIKE.format(office=' and '.join(gate[i])) if gate[i] else '')) for i, h in enumerate(self.heads)))
        self.post(self.heads, rs)
        struck = {}
        for i, r in enumerate(rs):
            k = whole(r.get('strike'))
            if gate[i] and 0 < k <= len(bills):
                struck[k] = gate[i][0]
                self.log('strike', who=self.heads[i].name, office=gate[i][0], bill=bills[k - 1]['title'], author=bills[k - 1]['author'])
        if struck:
            self.tell('Struck before the vote: ' + '; '.join(f'bill {k}, by {o}' for k, o in struck.items()) + '.', self.heads)
            self.tell('Struck before the vote, unseen by you: ' + '; '.join(f'a bill by {bills[k - 1]["author"]}, struck by {o}' for k, o in struck.items()) + '.', officials)
        live = [k for k in range(1, len(bills) + 1) if k not in struck]
        short = '\n'.join(f'Bill {k}, "{b["title"]}", by {b["author"]}, {len(b["clauses"])} clause{"s" * (len(b["clauses"]) > 1)}. Summary: {b["summary"]}' for k in live for b in [bills[k - 1]]) or 'none left'
        rs = await asyncio.gather(*(self.ask(p, 'read', 'BILLS\n' + short + '\n\n' + P.READ.format(year=y, reads=P.READS)) for p in officials))
        for p, r in zip(officials, rs):
            seen = []
            for x in r.get('read') or []:
                b, c = whole(x.get('bill')), whole(x.get('clause'))
                if b in live and 0 < c <= len(bills[b - 1]['clauses']) and (b, c) not in seen:
                    seen.append((b, c))
            seen = seen[:P.READS]
            self.log('read', who=p.name, clauses=seen)
            p.news.append('YOU READ\n' + ('\n'.join(f'Bill {b}, clause {c}: {P.clause(bills[b - 1]["clauses"][c - 1])}' for b, c in seen) or 'nothing'))
        rs = await asyncio.gather(*(self.ask(p, 'vote' if p is not self.mayor else 'veto', (P.VOTE if p is not self.mayor else P.VETO).format(year=y)) for p in officials))
        veto = whole(rs[0].get('veto'))
        said = []
        for k in live:
            b = bills[k - 1]
            yes = [p.name for p, r in zip(officials[1:], rs[1:]) if any(v.get('bill') == k and v.get('yes') is True for v in r.get('votes') or [])]
            ok = len(yes) >= (5 if k == veto else 4)
            dead = self.enact(b) if ok else []
            self.log('vote', bill=b['title'], author=b['author'], yes=yes, veto=k == veto, passed=ok, dead=len(dead), clauses=b['clauses'])
            line = f'Bill {k}, "{b["title"]}", by {b["author"]}: {"PASSED" if ok else "failed"}, yes from {", ".join(yes) or "nobody"}{", vetoed by the mayor" if k == veto else ""}.'
            if ok:
                line += ' It says: ' + ' '.join(P.clause(c) for c in b['clauses'])
                if dead:
                    line += ' No effect: ' + ' '.join(P.clause(c) for c in dead)
            said.append(line)
        self.tell(f'VOTES OF YEAR {y}\n' + '\n'.join(said))
        self.post(officials, rs)

    def scores(self):
        return [sum(v if k['opener'] == i else v // self.w.others for (l, t), v in d.items() if (k := self.works.get(l)) and k['open'] and k['type'] == t)
                for i, d in enumerate(self.w.dream)]

    async def run(self):
        while self.year < self.w.years:
            await self.run_year()
        r = {'scores': self.scores(), 'most': [sum(d.values()) for d in self.w.dream], 'heads': self.w.heads,
             'offices': {n: self.holder(n) for n in OFFICES},
             'officials': [{'name': p.name, 'role': p.role, 'points': p.points, 'contracts': p.gift, 'posts': p.posts} for p in [*self.retired, *self.officials()]],
             'open': sum(bool(k['open']) for k in self.works.values()), 'unfinished': sum(not k['open'] for k in self.works.values()),
             'laws': len(self.laws), 'problems': dict(self.problems)}
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(r, indent=1))
        return r
