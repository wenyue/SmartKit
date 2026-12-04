"""Regression checks for SmartKit's Setup templates and Chinese documentation."""

import unittest
from html import escape
from pathlib import Path
from runpy import run_path

try:
    from markdown_it import MarkdownIt
except ModuleNotFoundError as error:
    if error.name != 'markdown_it':
        raise
    MarkdownIt = None


REPO_ROOT = Path(__file__).resolve().parents[1]


@unittest.skipIf(MarkdownIt is None, 'install tests/requirements.txt to run Markdown rendering checks')
class MarkdownRenderingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.markdown = MarkdownIt('commonmark').enable('table')

    def test_setup_confirmation_placeholders_remain_visible(self) -> None:
        setup = 'skills/setup-project-agents/references/'
        examples = {
            setup + 'confirm-custom-agent-changes.md': ('First supported choice', 'Effect on this Agent'),
            setup + 'confirm-configuration-changes.md': ('Reviewed changes by path',),
            setup + 'confirm-project-context.md': ('Effect in this project',),
            setup + 'confirm-setup-effects.md': ('specific action', 'immediate effect'),
            setup + 'confirm-custom-agent-changes.zh-CN.md': ('第一种可行选项', '对该 Agent 的影响'),
        }
        for path, labels in examples.items():
            html = self.markdown.render((REPO_ROOT / path).read_text(encoding='utf-8'))
            for label in labels:
                with self.subTest(path=path, label=label):
                    self.assertIn(escape('<' + label + '>'), html)

    def test_chinese_links_and_emphasis_do_not_split_han_words(self) -> None:
        checker = REPO_ROOT / 'skills/rule-markdown-writing/scripts/check_chinese_markdown.py'
        han_space = run_path(str(checker))['HAN_SPACE']
        paths = list((REPO_ROOT / 'docs/zh-CN').rglob('*.md'))
        for directory in ('rules', 'skills', '.agents/rules', '.agents/skills'):
            paths.extend((REPO_ROOT / directory).rglob('*.zh-CN.md'))
        for path in sorted(paths):
            for block in self.markdown.parse(path.read_text(encoding='utf-8')):
                if block.type != 'inline':
                    continue
                # Links and emphasis contribute their text. Code, images and line breaks
                # interrupt prose, so spacing inside or across them is a separate decision.
                parts = []
                for child in block.children:
                    if child.type == 'text':
                        parts.append(child.content)
                    elif child.nesting == 0:
                        parts.append('\n')
                match = han_space.search(''.join(parts))
                if match:
                    with self.subTest(path=path.relative_to(REPO_ROOT), line=block.map[0] + 1):
                        self.fail(f'Unexpected space in rendered text: {match.group()!r}')
