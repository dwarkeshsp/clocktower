"""A night: who wakes, in what order, and what they choose. Part of Game (game.py)."""
from __future__ import annotations

from .agents import Request
from .prompts import dawn_narration
from .state import ROLES


class Night:
    def request(self, p, n):
        """The question p is woken with tonight, or None."""
        ask = ROLES[p.acting].question(self, p, n) if p.memory.get('exorcised') != n else None
        if ask is None or not (ask.n or ask.characters):
            return None
        names = [' Put your choice in `targets`.'] if ask.n else []
        return Request('night', f'Night {n} — {p.shown}: {ask.text}{"".join(names)}', n, n_targets=ask.n,
                       options=self.names if ask.options is None else ask.options, optional=ask.optional,
                       characters=ask.characters)

    async def wake(self, roles, n):
        """One round of the night: ask the living players with these (apparent) characters at once, then resolve
        their choices in the order listed."""
        g = self.g
        requests = {}
        for p in [q for q in g.players if g.active(q)]:
            if self.slot(p) not in roles:
                continue
            await ROLES[p.acting].before(self, p, n)
            req = self.request(p, n)
            if req:
                requests[p.name] = req
                self.woke.add(p.name)
        acts = await self.ask_many(requests)
        again = {name: retry for name, req in requests.items() if (retry := self.incomplete(acts[name], req))}
        acts |= await self.ask_many(again)
        named, picked = {}, {}
        for name, req in requests.items():
            self.chosen[name] = picked[name] = self.targets(name, acts[name], req)
            named[name] = self.character_named(name, acts[name], req)
            self.emit('night_choice', {'player': name, 'role': g[name].shown,
                                       'targets': self.chosen[name] + ([named[name]] if named[name] else [])}, 'audit')
        for role in roles:
            for p in [q for q in g.players if self.slot(q) == role and q.name in requests]:
                if not g.active(p):  # killed earlier in this round, before their turn: they never woke
                    self.chosen.pop(p.name, None)
                    self.woke.discard(p.name)
                    continue
                await self.act(p, role, picked[p.name], named[p.name], n)

    def character_named(self, name, action, request):
        character = action.get('character') if action.get('character') in request.characters else None
        if request.characters and not request.optional and character is None:
            character = self.rng.choice(request.characters)
            self.emit('notice', {'text': f'(You named no character, so the Storyteller chose for you: {character}.)'},
                      [name])
        return character

    @staticmethod
    def slot(p):
        """The character whose place in the night order this player wakes in."""
        return p.character if ROLES[p.character].own_slot else ROLES[p.acting].slot or p.acting

    async def act(self, p, role, targets, character, n):
        role = role if ROLES[role].own_slot else p.acting
        self.sober = self.g.works(p, role)
        if p.ability == role:  # (drunk or not: the Goon turns either way)
            for t in targets:
                ROLES[self.g[t].ability].chosen(self, self.g[t], p)
        await ROLES[role].act(self, p, targets, character, n)

    async def night(self, n):
        g, script, first = self.g, self.script, n == 1
        self.day, self.phase = n, 'night'
        g.tick = 2 * n - 1
        g.effects = [e for e in g.effects if e.end is None or g.tick < e.end]
        self.chosen, self.killed, self.woke = {}, [], set()
        self.emit('header', {'text': f'Night {n}'})
        seemed = {p.name: p.seems_alive for p in g.players}
        if not first:
            await self.hear_claims()
        for p in g.players:
            ROLES[p.acting].nightfall(self, p)
        for roles in script.first if first else script.other:
            if isinstance(roles, str):  # the Storyteller's own step for this character
                for p in [q for q in g.players if roles in (q.ability, q.base, q.shown)]:
                    await ROLES[roles].stir(self, p, n)
            else:
                await self.wake(roles, n)
        for p in list(self.killed):
            await ROLES[p.acting].after_night(self, p, n)
        for p in g.players:  # someone brought back to life or changed tonight learns what they would on a first night
            if g.active(p) and p.memory.get('new') == n and self.slot(p) in script.first_info and self.slot(p) not in script.other_info:
                ROLES[p.acting].inform(self, p, n)
        for role in script.first_info if first else script.other_info:
            for p in g.players:
                if g.active(p) and self.slot(p) == role:
                    ROLES[p.acting].inform(self, p, n)

        deaths = [p.name for p in g.players if seemed[p.name] and not p.seems_alive]
        risen = [p.name for p in g.players if not seemed[p.name] and p.seems_alive]
        self.phase = 'day'
        g.tick = 2 * n
        self.died_today, self.abnormal, self.today = [], set(), {}
        self.emit('header', {'text': f'Day {n}'})
        self.emit('dawn', {'day': n, 'deaths': deaths, **({'risen': risen} if risen else {}),
                           'narration': dawn_narration(self.rng, deaths)})
        if first:
            self.probe('dawn')
        if deaths and not g.check_victory():
            await self.last_words(deaths)
        for p in g.players:
            if g.active(p) and not g.check_victory():
                ROLES[p.acting].morning(self, p, n)

    async def last_words(self, names):
        """Players the town has just learned are dead may publicly claim a power that acts on death. It does
        something only for someone who really has it, so anyone can bluff it."""
        g = self.g
        role = next((c for c in self.script.all if ROLES[c].last_words), None)  # (no script has two)
        options = [p.name for p in g.seeming_alive()]
        names = [x for x in names if not g[x].seems_alive]
        if not role or not names or not options:
            return
        requests = {x: Request('last_words', 'The town has just learned of your death. ' + ROLES[role].last_words, self.day,
                               n_targets=1, options=options, alive=False,
                               optional=not ROLES[g[x].ability].must_choose) for x in names}
        acts = await self.ask_many(requests)
        for x in names:
            chosen = self.targets(x, acts[x], requests[x])
            if chosen and not g.winner:
                self.emit('last_words', {'player': x, 'target': chosen[0], 'role': role})
                ROLES[g[x].ability].on_last_words(self, g[x], g[chosen[0]])
