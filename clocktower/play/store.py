"""Tables and spending, kept across restarts."""
from __future__ import annotations
import json
import math
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ..llm import BudgetExceeded, Ledger


class Store:
    """Tables and spend in one SQLite file (stdlib). Everything goes through these few methods, so a
    Postgres version is the same class with another connection and placeholder style."""

    def __init__(self, path=':memory:'):
        if path != ':memory:':
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        with self.lock:
            if self.path != ':memory:':
                self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('CREATE TABLE IF NOT EXISTS tables (id TEXT PRIMARY KEY, data TEXT NOT NULL, updated REAL NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS spend (time REAL NOT NULL, table_id TEXT, game TEXT, '
                            'cost REAL NOT NULL, paid_by TEXT NOT NULL, label TEXT)')
            self.db.execute('CREATE INDEX IF NOT EXISTS spend_time ON spend (time)')
            if 'pending' not in {row[1] for row in self.db.execute('PRAGMA table_info(spend)')}:
                self.db.execute('ALTER TABLE spend ADD COLUMN pending INTEGER NOT NULL DEFAULT 0')

    def save_table(self, tid, data):
        with self.lock:
            self.db.execute('INSERT INTO tables (id, data, updated) VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE '
                            'SET data = excluded.data, updated = excluded.updated', (tid, json.dumps(data), time.time()))

    def load_tables(self):
        with self.lock:
            return [json.loads(d) for (d,) in self.db.execute('SELECT data FROM tables ORDER BY updated')]

    def delete_table(self, tid):
        with self.lock:
            self.db.execute('DELETE FROM tables WHERE id = ?', (tid,))

    def add_spend(self, table, game, cost, paid_by, label=None):
        with self.lock:
            self.db.execute('INSERT INTO spend (time, table_id, game, cost, paid_by, label) VALUES (?, ?, ?, ?, ?, ?)',
                            (time.time(), table, game, cost, paid_by, label))

    def spent(self, since=0.0, paid_by=None, game=None):
        q, args = 'SELECT COALESCE(SUM(cost), 0) FROM spend WHERE (time >= ? OR pending = 1)', [since]
        if paid_by:
            q, args = q + ' AND paid_by = ?', args + [paid_by]
        if game:
            q, args = q + ' AND game = ?', args + [game]
        with self.lock:
            return self.db.execute(q, args).fetchone()[0]

    def reserve(self, table, game, amount, daily_cap, game_cap, timezone, label, period='day'):
        """Charge the upper bound durably before sending; SQLite serializes competing games/processes.
        Uncertain requests remain pending across midnight/restarts until explicitly reconciled."""
        if not math.isfinite(amount) or amount <= 0:
            raise ValueError('Invalid request reservation')
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                daily = self.db.execute("SELECT COALESCE(SUM(cost), 0) FROM spend WHERE paid_by = 'house' "
                                        'AND (time >= ? OR pending = 1)', (today(timezone, period),)).fetchone()[0]
                game_spent = self.db.execute('SELECT COALESCE(SUM(cost), 0) FROM spend WHERE game = ?',
                                             (game,)).fetchone()[0]
                if daily + amount > daily_cap:
                    raise BudgetExceeded(f'The {period}ly AI budget has no room for this request and calls in progress.')
                if game_cap is not None and game_spent + amount > game_cap:
                    raise BudgetExceeded('The game AI budget has no room for this request and calls in progress.')
                cur = self.db.execute('INSERT INTO spend (time, table_id, game, cost, paid_by, label, pending) '
                                      "VALUES (?, ?, ?, ?, 'house', ?, 1)",
                                      (time.time(), table, game, amount, label))
                self.db.execute('COMMIT')
                return cur.lastrowid
            except BaseException:
                self.db.execute('ROLLBACK')
                raise

    def settle(self, reservation, amount):
        with self.lock:
            row = self.db.execute('SELECT cost FROM spend WHERE rowid = ? AND pending = 1', (reservation,)).fetchone()
            if not row or not math.isfinite(amount) or not 0 <= amount <= row[0]:
                raise BudgetExceeded('Cannot reconcile API cost safely; the request reservation remains held.')
            self.db.execute('UPDATE spend SET cost = ?, pending = 0, time = ? WHERE rowid = ?',
                            (amount, time.time(), reservation))


def today(timezone='UTC', period='day'):
    """Epoch seconds at the start of the current budget period (today, or the 1st of this month) at midnight
    in the configured budget timezone."""
    start = datetime.fromtimestamp(time.time(), ZoneInfo(timezone)).replace(hour=0, minute=0, second=0, microsecond=0)
    return (start.replace(day=1) if period == 'month' else start).timestamp()


class PlayLedger(Ledger):
    """Per-game accounting, with durable per-request reservations for house-paid OpenAI calls."""

    def __init__(self, table, game, paid_by, cap, store, daily_cap=None, timezone='UTC', period='day'):
        self.table, self.game, self.paid_by, self.cap, self.store = table, game, paid_by, cap, store
        self.path = None
        self.spent = store.spent(game=game) if store else 0.0  # a resumed game counts what it spent before
        self.daily_cap, self.timezone, self.period = daily_cap, timezone, period
        self.hard_budget = paid_by == 'house' and daily_cap is not None
        if self.hard_budget and store is None:
            raise ValueError('A house budget requires persistent accounting')

    def reserve(self, amount, label):
        return self.store.reserve(self.table, self.game, amount, self.daily_cap, self.cap, self.timezone, label, self.period)

    def check(self):
        if self.cap is not None and self.spent >= self.cap:
            raise BudgetExceeded(f'this game has spent ${self.spent:.2f} of its ${self.cap:.2f} cap')

    def add(self, amount, **meta):
        if self.hard_budget:
            if meta.get('reservation') is None:
                raise BudgetExceeded('House API calls must reserve their cost before sending.')
            self.store.settle(meta['reservation'], amount)
            self.spent = self.store.spent(game=self.game)
            return
        self.spent += amount
        if self.store:
            self.store.add_spend(self.table, self.game, amount, self.paid_by, meta.get('label'))
