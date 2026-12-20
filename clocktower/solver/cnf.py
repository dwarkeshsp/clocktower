"""A small incremental CNF builder on top of python-sat.

Literals are ints (pysat style). The Python constants True and False may appear wherever a literal
is expected: gates fold them away, so rules written for the general case shrink automatically when a
fact is public (a dead player, a known alive count). Every clause goes straight into one live SAT
solver, so queries are assumption-based calls on a formula that only grows.

Temporary clauses (a query's blocking clauses) hang on an activation literal: `act = new_act()`, add
clauses that contain `-act`, solve with `act` among the assumptions, then `retire(act)`. Retiring adds
the unit `-act`, which switches those clauses off for good, but they stay in the solver and slow it
down. So every clause is also kept in a log, and once the switched-off clauses pass a threshold the
solver is rebuilt from the clauses still in force (same variable numbers, so every literal held
elsewhere stays valid). The retired activation numbers appear in no clause of the rebuilt solver, so
new_act() hands them out again: the number of variables stays bounded too.
"""
from __future__ import annotations

try:
    from pysat.card import CardEnc, EncType
    from pysat.solvers import Solver
except ImportError as e:  # an optional dependency: only games with the logic tool need it
    raise ImportError('the logic tool needs python-sat: pip install python-sat (or pip install -e \'.[solver]\')') from e

REBUILD_MIN = 2000    # switched-off clauses before a rebuild is considered...
REBUILD_RATIO = 0.25  # ...and at least this share of the clauses still in force


def neg(x):
    return (not x) if isinstance(x, bool) else -x


class CNF:
    def __init__(self, solver='g4'):
        self.name = solver
        self.top = 0
        self.clauses = 0          # clauses ever added (switched-off ones included)
        self.sat = Solver(name=solver)
        self._gates = {}
        self.model = None
        self.log = []             # every clause in the current solver, in order
        self._open = {}           # activation literal in use -> clauses it guards
        self._retired = set()     # retired activation literals (their clauses are off)
        self._free = []           # activation numbers free for reuse (in no clause any more)
        self.dead = 0             # switched-off clauses (and their units) in the current solver
        self.rebuilds = 0
        self.rebuild_min, self.rebuild_ratio = REBUILD_MIN, REBUILD_RATIO

    def new(self):
        self.top += 1
        return self.top

    # ---- clauses --------------------------------------------------------------------------
    def _put(self, cl):
        if self._open:
            for x in cl:
                if x < 0 and -x in self._open:
                    self._open[-x] += 1
                    break
        self.log.append(cl)
        self.sat.add_clause(cl)
        self.clauses += 1

    def add(self, lits):
        out = []
        for x in lits:
            if x is True:
                return
            if x is False:
                continue
            out.append(x)
        if not out:  # the empty clause: the formula is now unsatisfiable
            v = self.new()
            self._put([v])
            self._put([-v])
            return
        self._put(out)

    # ---- temporary clauses ----------------------------------------------------------------
    def new_act(self):
        """An activation literal for temporary clauses (each must contain -act); retire(act) after use."""
        v = self._free.pop() if self._free else self.new()
        self._open[v] = 0
        return v

    def retire(self, act):
        """Switch off for good every clause guarded by act; rebuild the solver when enough are off."""
        self.dead += self._open.pop(act) + 1
        self.sat.add_clause([-act])
        self._retired.add(act)
        if not self._open and self.dead >= max(self.rebuild_min, self.rebuild_ratio * (len(self.log) - self.dead)):
            self.rebuild()

    def rebuild(self):
        """A fresh solver holding only the clauses still in force (learnt clauses are dropped too)."""
        if self._open:
            raise RuntimeError('cannot rebuild while an activation literal is in use')
        off = self._retired
        keep = [cl for cl in self.log if not any(x < 0 and -x in off for x in cl)]
        self.sat.delete()
        self.sat = Solver(name=self.name, bootstrap_with=keep)
        self.log = keep
        self._free.extend(sorted(off, reverse=True))
        self._retired = set()
        self.dead = 0
        self.rebuilds += 1
        self.model = None

    def require(self, x):
        self.add([x])

    def implies(self, a, b):
        self.add([neg(a), b])

    def iff(self, a, b):
        self.add([neg(a), b])
        self.add([a, neg(b)])

    # ---- gates (Tseitin, with constant folding and sharing) -------------------------------
    def AND(self, *xs):
        lits = set()
        for x in _flat(xs):
            if x is False:
                return False
            if x is True:
                continue
            if -x in lits:
                return False
            lits.add(x)
        if not lits:
            return True
        if len(lits) == 1:
            return next(iter(lits))
        key = frozenset(lits)
        v = self._gates.get(key)
        if v is None:
            v = self._gates[key] = self.new()
            for x in lits:
                self.add([-v, x])
            self.add([v] + [-x for x in lits])
        return v

    def OR(self, *xs):
        return neg(self.AND(*[neg(x) for x in _flat(xs)]))

    # ---- cardinality ----------------------------------------------------------------------
    def at_most_one(self, lits):
        lits = [x for x in lits if x is not False]
        if sum(1 for x in lits if x is True) > 1:
            self.add([])
            return
        for i in range(len(lits)):
            for j in range(i + 1, len(lits)):
                self.add([neg(lits[i]), neg(lits[j])])

    def exactly_one(self, lits):
        self.add(list(lits))
        self.at_most_one(lits)

    def exactly_one_if(self, lits, cond):
        """cond -> exactly one of lits; not cond -> none of them."""
        self.add([neg(cond)] + list(lits))
        self.at_most_one(lits)
        for x in lits:
            self.add([cond, neg(x)])

    def card_equals(self, lits, k, guard=True):
        """guard -> exactly k of lits are true."""
        if guard is False:
            return
        lits = list(lits)
        k -= sum(1 for x in lits if x is True)
        lits = [x for x in lits if not isinstance(x, bool)]
        if k < 0 or k > len(lits):
            self.add([neg(guard)])
            return
        if k == 0 or k == len(lits):
            for x in lits:
                self.add([neg(guard), x if k else -x])
            return
        enc = CardEnc.equals(lits=lits, bound=k, top_id=self.top, encoding=EncType.seqcounter)
        self.top = max(self.top, enc.nv)
        for cl in enc.clauses:
            self.add(list(cl) + [neg(guard)])

    # ---- solving --------------------------------------------------------------------------
    def solve(self, assumptions=()):
        lits = []
        for x in assumptions:
            if x is False:
                self.model = None
                return False
            if x is True:
                continue
            lits.append(x)
        ok = self.sat.solve(assumptions=lits)
        self.model = self.sat.get_model() if ok else None
        return ok

    def true(self, x, model=None):
        """Whether literal x holds in the last model (or `model`)."""
        if isinstance(x, bool):
            return x
        m = model if model is not None else self.model
        v = abs(x)
        if v > len(m):  # a variable created after that model was found: unconstrained there
            return False
        return (m[v - 1] > 0) == (x > 0)


def _flat(xs):
    for x in xs:
        if isinstance(x, (list, tuple, set, frozenset)):
            yield from _flat(x)
        else:
            yield x
