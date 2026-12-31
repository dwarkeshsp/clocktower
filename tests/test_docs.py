"""The docs match the code: the published player prompt is the real one, and links between files work.

`python tests/test_docs.py` writes the prompt into docs/player-prompt.md again after a change to it."""
import re
import unittest
from pathlib import Path

from clocktower.engine.prompts import player_system

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / 'docs' / 'player-prompt.md'
PROMPT = re.compile(r'(<!-- prompt -->\n```text\n).*?(\n```\n<!-- /prompt -->)', re.S)
SKIP = ('games', 'site', '.venv', 'node_modules')


def with_current_prompt(page):
    return PROMPT.sub(lambda m: m[1] + player_system(12) + m[2], page)


class DocsTest(unittest.TestCase):
    def test_the_published_prompt_is_the_one_players_get(self):
        page = PAGE.read_text()
        self.assertRegex(page, PROMPT)
        self.assertEqual(page, with_current_prompt(page), 'run python tests/test_docs.py')

    def test_links_between_files_work(self):
        broken = []
        for page in ROOT.rglob('*.md'):
            if page.relative_to(ROOT).parts[0] in SKIP:
                continue
            text = re.sub(r'```.*?```', '', page.read_text(), flags=re.S)
            for link in re.findall(r'\]\(([^)\s#]+)(?:#[^)]*)?\)', text):
                if not re.match(r'[a-z]+:', link) and not (page.parent / link).exists():
                    broken.append(f'{page.relative_to(ROOT)}: {link}')
        self.assertEqual(broken, [])


if __name__ == '__main__':
    PAGE.write_text(with_current_prompt(PAGE.read_text()))
