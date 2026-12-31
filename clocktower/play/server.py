"""Every table on one server: the limits on opening them, the HTTP API and the page."""
from __future__ import annotations
import json
import os
import re
import shutil
import socket
import threading
import time
import traceback
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ..store import GAMES
from .settings import BODY_LEN, HOME, MODELS, Settings, check_key
from .store import Store, today
from .table import NotFound, RateLimited, Table

PAGE = Path(__file__).with_name('page')
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
         '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml',
         '.woff': 'font/woff', '.woff2': 'font/woff2'}  # the page's self-hosted fonts (page/fonts)


def lan_address():
    """This machine's address on the local network (for friends' phones), or None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('10.255.255.255', 1))
            return s.getsockname()[0]
    except OSError:
        return None


class Bucket:
    """A token bucket per key (an IP): `rate` per second, bursts up to `burst`."""

    def __init__(self, rate, burst):
        self.rate, self.burst, self.state, self.lock = rate, burst, {}, threading.Lock()

    def allow(self, key, now=None):
        now = now or time.monotonic()
        with self.lock:
            tokens, last = self.state.get(key, (self.burst, now))
            tokens = min(self.burst, tokens + (now - last) * self.rate)
            if len(self.state) > 50_000:
                self.state.clear()
            if tokens < 1:
                self.state[key] = (tokens, now)
                return False
            self.state[key] = (tokens - 1, now)
            return True


class Hub:
    """Every table on this server, the limits on making them, and what the house has spent."""

    def __init__(self, args, settings=None, store=None, runner=None, check_key=check_key):
        self.args = args
        self.settings = settings or Settings()
        d = self.settings.data_dir
        self.store = store or Store(d / 'play.db' if d else ':memory:')
        self.runner, self.check_key = runner, check_key
        self.tables = {}
        self.lock = threading.RLock()
        self.made = {}                       # ip -> deque of table creation times
        self.gets, self.posts = Bucket(40, 80), Bucket(15, 30)
        self.links = {}

    # ---- tables ---------------------------------------------------------------------------------------
    def create(self, ip='local'):
        with self.lock:
            now = time.time()
            times = self.made.setdefault(ip, deque())
            while times and now - times[0] > 3600:
                times.popleft()
            if len(times) >= self.settings.tables_per_hour:
                raise RateLimited('You have opened several tables in the last hour: use one of those, or try later.')
            # Capacity is checked when a game starts/resumes; retained tables do not use game slots.
            times.append(now)
            t = Table(self.args, self.runner, self)
            t.links = self.links
            self.tables[t.id] = t
        t.save()
        return t

    def get(self, tid):
        t = self.tables.get(tid or '')
        if not t:
            raise NotFound('This table does not exist or has closed.')
        return t

    def running(self):
        return [t for t in self.tables.values() if t.status in ('playing',)]

    def spent_today(self):
        return self.store.spent(today(self.settings.budget_timezone, self.settings.budget_period), 'house')

    def admit(self, table, paid_by):
        """Whether one more game can start: the cap on games at once, and for free games the daily budget,
        reserving each running free game's whole per-game cap so the day's spend can't pass the cap."""
        s = self.settings
        with self.lock:
            others = [t for t in self.running() if t is not table]
            if len(others) >= s.max_games:
                raise ValueError(f'All {s.max_games} game slots on this server are in use. Try again in a few minutes.')
            if paid_by != 'house':
                return
            spent = self.spent_today()
            if spent >= s.daily_cap:
                when = 'on the 1st of next month' if s.budget_period == 'month' else 'at midnight'
                period = 'This month' if s.budget_period == 'month' else 'Today'
                raise ValueError(f"{period}'s free AI budget (${s.daily_cap:g}) is used up; it resets {when} {s.budget_timezone}. "
                                 'You can still play against practice bots, or with your own API key.')
            reserved = sum(max(0.0, s.game_cap - t.ledger_spent()) for t in others if t.paid_by == 'house')
            if spent + reserved + s.game_cap > s.daily_cap:
                raise ValueError('The free AI budget is fully booked by games in progress. Try again in a little '
                                 'while, play against practice bots, or use your own API key.')

    def info(self):
        s = self.settings
        names = {m[0]: m[1] for m in MODELS}
        spent = self.spent_today()
        return {'games': len(self.running()), 'max_games': s.max_games, 'home': HOME,
                'free': {'models': [names.get(m, m) for m in s.free_models if s.free(m)], 'daily_cap': s.daily_cap,
                         'budget_timezone': s.budget_timezone, 'budget_period': s.budget_period,
                         'game_cap': s.game_cap, 'left_today': round(max(0.0, s.daily_cap - spent), 2),
                         'open': spent < s.daily_cap and any(s.free(m) for m in s.free_models)}}

    # ---- restart and upkeep --------------------------------------------------------------------------
    def restore(self):
        """Load every saved table; games that were running continue from their last dusk (a game on a
        player's own key waits for the host to paste it again)."""
        for data in self.store.load_tables():
            try:
                t = Table.from_snapshot(self.args, data, self, self.runner)
            except Exception:
                traceback.print_exc()
                continue
            t.links = self.links
            self.tables[t.id] = t
            if t.status == 'playing':
                if t.paid_by == 'player':
                    t.status, t.error = 'paused', 'The server restarted. The host needs to paste their API key again to continue.'
                    t.save()
                else:
                    t.run += 1
                    t.save()
                    t.launch()
        return self

    def sweep(self, now=None):
        """Close what nobody is using: idle lobbies go, idle games end (so they stop spending), and
        finished tables are deleted with their logs after `keep_days`."""
        now = now or time.time()
        idle = self.settings.idle_minutes * 60
        for t in list(self.tables.values()):
            last = max([t.active, *[t.seen.get(tok, 0) for tok in (t.dealt or t.people)]])
            try:
                if t.keep:
                    continue
                if t.status == 'lobby' and now - last > idle:
                    self.drop(t)
                elif t.status in ('playing', 'paused') and now - last > idle:
                    t.end(why='idle')
                elif t.status == 'over':
                    if self.settings.keep_days and now - (t.finished or t.created) > self.settings.keep_days * 86400:
                        self.drop(t, logs=True)
                    elif now - last > max(idle, 6 * 3600):  # nobody came back to the reveal
                        t.keys.clear()
            except ValueError:
                pass

    def drop(self, t, logs=False):
        with self.lock:
            self.tables.pop(t.id, None)
        t.keys.clear()
        self.store.delete_table(t.id)
        if logs:
            for d in t.games:
                shutil.rmtree(d, ignore_errors=True)

    def shutdown(self):
        """The process is stopping (a redeploy): running games resume from their checkpoints next time."""
        for t in list(self.tables.values()):
            if t.status == 'playing':
                with t.lock:
                    t.status = 'shutdown'
                data = t.snapshot()
                data['status'] = 'playing'
                self.store.save_table(t.id, data)


# ---- HTTP ---------------------------------------------------------------------------------------------
# The page's fonts are served from page/fonts, so nothing loads from another host; no inline styles either.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
API = re.compile(r'^/api/t/([A-Za-z0-9_\-]{6,32})/([a-z]+)$')


def serve(hub: Hub, host='0.0.0.0', port=8765, sweep_every=60):
    s = hub.settings

    class Handler(BaseHTTPRequestHandler):
        server_version = 'clocktower'
        sys_version = ''

        def log_message(self, *a):
            pass

        def ip(self):
            # Fly's edge can append its own address to X-Forwarded-For, so counting hops there lumps
            # everyone behind one edge together; Fly-Client-IP is set (and overwritten) by Fly itself.
            if s.ip_header and (h := (self.headers.get(s.ip_header) or '').strip()):
                return h
            fwd = [x.strip() for x in (self.headers.get('X-Forwarded-For') or '').split(',') if x.strip()]
            if s.proxy_hops and len(fwd) >= s.proxy_hops:
                return fwd[-s.proxy_hops]
            return self.client_address[0]

        def send(self, code, body, ctype='application/json', extra=None):
            data = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Frame-Options', 'DENY')
            if ctype.startswith('text/html'):
                self.send_header('Content-Security-Policy', CSP)
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def reply(self, fn):
            try:
                out = fn()
            except PermissionError as e:
                return self.send(403, json.dumps({'error': str(e)}))
            except NotFound as e:
                return self.send(404, json.dumps({'error': str(e)}))
            except RateLimited as e:
                return self.send(429, json.dumps({'error': str(e)}))
            except (ValueError, KeyError, TypeError) as e:
                return self.send(400, json.dumps({'error': str(e)}))
            if isinstance(out, str):
                return self.send(200, out, 'text/plain; charset=utf-8')
            self.send(200, json.dumps(out if out is not None else {'ok': True}))

        def base(self):
            if s.public_url:
                return s.public_url
            host = self.headers.get('X-Forwarded-Host') or self.headers.get('Host') or ''
            proto = self.headers.get('X-Forwarded-Proto') or 'http'
            if not host or host.split(':')[0] in ('localhost', '127.0.0.1'):
                return hub.links.get('friends')
            return f'{proto}://{host}'

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if not hub.gets.allow(self.ip()):
                return self.send(429, '{"error": "Too many requests: slow down."}', extra={'Retry-After': '2'})
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            token = self.headers.get('X-Token') or q.get('token')
            if url.path == '/healthz':
                return self.send(200, json.dumps({'ok': True, 'games': len(hub.running()), 'tables': len(hub.tables)}))
            if url.path == '/api/info':
                return self.reply(hub.info)
            m = API.match(url.path)
            if m:
                tid, what = m.groups()
                routes = {
                    'lobby': lambda t: t.lobby(token, self.base()),
                    'state': lambda t: t.state(token, max(0, int(q.get('since', 0)))),
                    'rules': lambda t: t.rules(),
                    'transcript': lambda t: t.transcript(token),
                }
                if what not in routes:
                    return self.send(404, '{}')
                return self.reply(lambda: routes[what](hub.get(tid)))
            name = 'index.html' if url.path in ('/', '/index.html') or re.match(r'^/t/[A-Za-z0-9_\-]+/?$', url.path) \
                else url.path.lstrip('/')
            f = (PAGE / name).resolve()
            if PAGE.resolve() in f.parents and f.is_file() and f.suffix in TYPES:
                return self.send(200, f.read_bytes(), TYPES[f.suffix])
            self.send(404, '{}')

        def origin_ok(self):
            origin = (self.headers.get('Origin') or '').rstrip('/')
            if not origin:
                return True  # not a browser's cross-site request
            allowed = set(s.allowed_origins) | ({s.public_url} if s.public_url else set())
            if origin in allowed:
                return True
            host = self.headers.get('X-Forwarded-Host') or self.headers.get('Host') or ''
            return urlparse(origin).netloc == host

        def do_POST(self):
            ip = self.ip()
            if not hub.posts.allow(ip):
                return self.send(429, '{"error": "Too many requests: slow down."}', extra={'Retry-After': '2'})
            if not self.origin_ok():
                return self.send(403, '{"error": "Cross-site request refused."}')
            try:
                n = int(self.headers.get('Content-Length', 0))
            except ValueError:
                return self.send(400, '{"error": "bad length"}')
            if n > BODY_LEN:
                return self.send(413, '{"error": "Too long."}')
            try:
                body = json.loads(self.rfile.read(n) or b'{}')
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self.send(400, '{"error": "bad JSON"}')
            url = urlparse(self.path)
            token = self.headers.get('X-Token') or body.get('token')
            if url.path == '/api/new':
                return self.reply(lambda: {'table': (t := hub.create(ip)).id, 'host_key': t.host_key})
            m = API.match(url.path)
            if not m:
                return self.send(404, '{}')
            tid, what = m.groups()
            routes = {
                'join': lambda t: {'token': t.join(body.get('name'), body.get('team'), body.get('host'))},
                'me': lambda t: t.update_me(token, body.get('name'), body.get('team')),
                'host': lambda t: t.claim_host(token, body.get('key')),
                'config': lambda t: t.set_config(token, body),
                'key': lambda t: t.set_key(token, body.get('provider'), body.get('key')),
                'kick': lambda t: t.kick(token, body.get('target')),
                'start': lambda t: t.start(token),
                'resume': lambda t: t.resume(token),
                'reset': lambda t: t.reset(token),
                'act': lambda t: t.act(token, body),
                'end': lambda t: t.end(token),
            }
            if what not in routes:
                return self.send(404, '{}')
            self.reply(lambda: routes[what](hub.get(tid)))

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    lan = lan_address()
    local = f'http://localhost:{port}'
    hub.links.update({'friends': s.public_url or (f'http://{lan}:{port}' if lan and host in ('0.0.0.0', '') else local)})

    def upkeep():
        while True:
            time.sleep(sweep_every)
            try:
                hub.sweep()
            except Exception:
                traceback.print_exc()
    threading.Thread(target=upkeep, daemon=True, name='sweep').start()
    return server


def main(args):
    """`python -m clocktower play`: a server for many tables. Run on a laptop, it also opens one table
    and prints its links; hosted (PLAY_PUBLIC_URL set), people open tables from the home page."""
    import signal
    settings = Settings.from_env(data_dir=getattr(args, 'data', None) or GAMES / 'play')
    hub = Hub(args, settings).restore()
    server = serve(hub, args.host, args.port)

    def stop(*_):  # everything is already saved; exit at once (in-flight API calls would hold the exit)
        hub.shutdown()
        os._exit(0)
    signal.signal(signal.SIGTERM, stop)
    if settings.public_url:
        print(f'\n  Clocktower tables at {settings.public_url} (port {args.port}); data in {settings.data_dir}\n', flush=True)
    else:
        t = hub.create('local')
        t.keep = True
        local = f'http://localhost:{args.port}/t/{t.id}'
        print(f'\n  Clocktower table is open.\n'
              f'  You (the host):  {local}#host={t.host_key}\n'
              f'  Friends:         {hub.links["friends"]}/t/{t.id}   (same Wi-Fi; or share a tunnel URL, see README)\n'
              f'  Free AI models:  {", ".join(m for m in settings.free_models)} (PLAY_FREE_MODELS=all for every model with a key)\n',
              flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        hub.shutdown()
