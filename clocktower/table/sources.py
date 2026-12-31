"""The official material people learn the game from: wiki pages and the quizzes at quiz.bloodontheclocktower.com.

It belongs to The Pandemonium Institute, so it is downloaded to `~/.clocktower/official`, not kept in this repo.
The quiz site is a page that reads its questions from a spreadsheet, so the quizzes are read with a browser (quiz.js).
"""
from __future__ import annotations
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from ..engine.characters import SCRIPTS

HOME = Path.home() / '.clocktower' / 'official'
WIKI = 'https://wiki.bloodontheclocktower.com/api.php?action=parse&prop=wikitext&redirects=1&format=json&page='
PAGES = ['Storyteller Advice', 'Rules Explanation', 'Player Strategy', 'States', 'Abilities']
QUIZZES = {'tb': ['TB Easy', 'TB Intermediate'], 'bmr': ['BMR Easy', 'BMR Intermediate'], 'sv': ['SAV Easy', 'SAV Intermediate']}


def fetch():
    (HOME / 'wiki').mkdir(parents=True, exist_ok=True)
    for page in PAGES + sorted({c for s in SCRIPTS.values() for c in s.all}):
        path = HOME / 'wiki' / f'{page}.txt'
        if not path.exists():
            request = urllib.request.Request(WIKI + urllib.parse.quote(page.replace(' ', '_')), headers={'User-Agent': 'clocktower-bench'})
            path.write_text(json.load(urllib.request.urlopen(request, timeout=60))['parse']['wikitext']['*'])
            print(page)
    if not (HOME / 'quizzes.json').exists():
        subprocess.run(['node', str(Path(__file__).with_name('quiz.js')), str(HOME / 'quizzes.json')], check=True)


def plain(text):
    """Wikitext as plain text."""
    text = re.sub(r'<!--.*?-->|__NOTOC__|\[\[Category:[^\]]*\]\]|\[\[File:[^\]]*\]\]', '', text, flags=re.S)
    text = re.sub(r'\{\{(?:Good|Evil|Fabled|Traveller|Loric)\|([^}|]*)[^}]*\}\}', r'\1', text)
    text = re.sub(r'\[\[(?:[^\]|]*\|)?([^\]]*)\]\]', r'\1', text)
    text = re.sub(r'\[https?://\S+ ([^\]]*)\]', r'\1', text)
    text = re.sub(r'<[^>]+>', '', text).replace("'''", '').replace("''", '')
    text = re.sub(r'^[ \t]+', '', text, flags=re.M)
    return re.sub(r'\n{3,}', '\n\n', text).strip()


def page(name):
    path = HOME / 'wiki' / f'{name}.txt'
    if not path.exists():
        raise SystemExit('The official pages are not here yet: run python -m clocktower.table.sources')
    return path.read_text()


def sections(text):
    """{heading: text} of a wiki page, by its == headings ==."""
    parts = re.split(r'^[ \t]*==[ ]*([^=\n].*?)[ ]*==[ \t]*$', text, flags=re.M)
    return {h: plain(body) for h, body in zip(parts[1::2], parts[2::2])}


def character(name, *headings):
    """These parts of a character's own page."""
    s = sections(page(name))
    find = lambda want: next((v for h, v in s.items() if h.lower().startswith(want.lower())), None)
    return '\n\n'.join(f'{h}:\n{body}' for h in headings if (body := find(h)))


def quiz(name):
    """[{question, table, answers, correct, why}] of one quiz. `table` is the Grimoire the question shows."""
    out, q = [], None
    for row in json.loads((HOME / 'quizzes.json').read_text())[name]:
        key, *rest = row or ['']
        value = rest[0] if rest else ''
        if key.startswith('Question ') and value:
            q = {'question': value, 'table': [], 'answers': [], 'correct': None, 'why': ''}
            out.append(q)
        elif q is None:
            continue
        elif re.fullmatch(r'\d+', key) and value:
            _, who, token, *more = row + [''] * 4
            tags = [t for t in more[:2] if t] + (['dead'] if 'TRUE' in more else [])
            q['table'].append(f'{who}: {token}' + (f' [{"; ".join(tags)}]' if tags else ''))
        elif re.fullmatch(r'Answer \d+', key) and value:
            q['answers'].append(value)
        elif key == 'Correct Answer':
            q['correct'] = int(value)
        elif key == 'Answer Text':
            q['why'] = value
    return [q for q in out if q['correct'] and q['answers']]


def quizzes(script):
    """The quizzes for a script. A script of our own mixes characters from all three, so it gets all three."""
    names = QUIZZES.get(script) or [n for group in QUIZZES.values() for n in group]
    return [q for name in ['Fundamentals Easy', *names] for q in quiz(name)]


if __name__ == '__main__':
    fetch()
    print({name: len(quiz(name)) for name in json.loads((HOME / 'quizzes.json').read_text())})
    sys.exit()
