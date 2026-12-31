"""Read games of your own in the website's replay viewer, games still being played included.

`serve([folder, ...])` shows every game below those folders at http://127.0.0.1:8800. The pages are the site's own
(site/src); only the data differs, and it is read from the logs on every request, so a running game grows as you watch.
"""
from __future__ import annotations

import re
import tempfile
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import export

LIVE_SECONDS = 900  # a game with no result is live if it wrote an event this recently (nights can be slow)


def find(roots):
    """{game id: folder} of every game below `roots` that has been dealt. With several roots, ids start with the root's path."""
    games = {}
    for root in map(Path, roots):
        for log in sorted(root.rglob('events.jsonl')):
            if '"kind": "setup"' in log.read_text() and (log.parent / 'config.json').exists():
                d = log.parent
                games[(d if len(roots) > 1 else d.relative_to(root) if d != root else Path(d.name)).as_posix().strip('/')] = d
    return games


def record(gid, d):
    game = export.export_game(d, gid, 'local')
    game['live'] = not (d / 'result.json').exists() and time.time() - (d / 'events.jsonl').stat().st_mtime < LIVE_SECONDS
    return game


def rows(games):
    newest = sorted(games, key=lambda gid: -(games[gid] / 'events.jsonl').stat().st_mtime)
    return [export.summary(record(gid, games[gid]), games) for gid in newest]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, roots, **kw):
        self.roots = roots
        super().__init__(*args, **kw)

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_GET(self):
        path = self.path.split('?')[0]
        m = re.fullmatch(r'/data/games/(.+)\.json\.gz', path)
        if path == '/' or path.endswith('.html') and path not in ('/games.html', '/game.html'):  # the rest is on the website
            self.send_response(302)
            self.send_header('Location', '/games.html' if path == '/' else f"https://{export.site_config()['domain']}{path}")
            return self.end_headers()
        if path == '/data/index.json':
            value = rows(find(self.roots))
        elif m:
            games = {export.safe_name(gid): (gid, d) for gid, d in find(self.roots).items()}
            if m[1] not in games:
                return self.send_error(404)
            value = record(*games[m[1]])
        else:
            return super().do_GET()
        body = export.dumps(value).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def pages(out):
    """The site's pages and everything but the games."""
    export.build_pages(export.SITE / 'src', out, export.site_config())
    for name, value in (('results', export.results([])), ('highlights', [])):
        (out / f'data/{name}.json').write_text(export.dumps(value))


def serve(roots, port=8800):
    with tempfile.TemporaryDirectory(prefix='clocktower-reader-') as out:
        pages(Path(out))
        with ThreadingHTTPServer(('127.0.0.1', port), partial(Handler, roots=roots, directory=out)) as server:
            print(f'Your games: http://127.0.0.1:{server.server_address[1]}/games.html (Ctrl+C to stop)', flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
