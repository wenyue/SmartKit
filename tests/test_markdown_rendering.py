"""Regression checks for the output of Markdown examples shipped with SmartKit."""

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

    def test_choice_and_template_placeholders_remain_visible(self) -> None:
        setup = 'skills/setup-project-agents/references/'
        examples = {
            setup + 'confirm-custom-agent-changes.md': ('First supported choice', 'Effect on this Agent'),
            setup + 'confirm-configuration-changes.md': ('Reviewed changes by path',),
            setup + 'confirm-project-context.md': ('Effect in this project',),
            setup + 'confirm-setup-effects.md': ('specific action', 'immediate effect'),
            'docs/zh-CN/' + setup + 'confirm-custom-agent-changes.md': ('第一种可行选项', '对该 Agent 的影响'),
            'skills/diagnosing-bugs/SKILL.md': ('changing Y',),
            'skills/to-questionnaire/SKILL.md': ('Questionnaire title', 'Theme heading'),
            'skills/to-spec/SKILL.md': ('actor', 'feature', 'benefit'),
            'skills/to-tickets/SKILL.md': ('Ticket title',),
        }
        for path, labels in examples.items():
            html = self.markdown.render((REPO_ROOT / path).read_text(encoding='utf-8'))
            for label in labels:
                with self.subTest(path=path, label=label):
                    self.assertIn(escape('<' + label + '>'), html)

    def test_chinese_links_and_emphasis_do_not_split_han_words(self) -> None:
        checker = REPO_ROOT / 'skills/rule-markdown-writing/scripts/check_chinese_markdown.py'
        han_space = run_path(str(checker))['HAN_SPACE']
        for path in sorted((REPO_ROOT / 'docs/zh-CN').rglob('*.md')):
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

    def test_triage_example_keeps_code_and_following_guidance_separate(self) -> None:
        source = (REPO_ROOT / 'skills/triage/OUT-OF-SCOPE.md').read_text(encoding='utf-8')
        example, = [token.content for token in self.markdown.parse(source)
                    if token.type == 'fence' and token.info == 'markdown']
        self.assertIn('<code class="language-ts">', self.markdown.render(example))
        self.assertIn('<h2>Prior requests</h2>', self.markdown.render(example))
        self.assertIn('<h3>Naming the file</h3>', self.markdown.render(source))

    def test_pr_template_keeps_field_labels_and_placeholders_visible(self) -> None:
        source = (REPO_ROOT / 'skills/pr/SKILL.md').read_text(encoding='utf-8')
        template, = [token.content for token in self.markdown.parse(source)
                     if token.type == 'fence' and token.info == 'markdown']
        html = self.markdown.render(template)
        for label in ('Before', 'After', 'Door', 'Blast Radius'):
            with self.subTest(label=label):
                self.assertIn('<strong>' + label + '</strong>:', html)
        for value in ('one-way or two-way', 'one-word description'):
            with self.subTest(value=value):
                self.assertIn(escape('<' + value + '>'), html)

    def test_onboarding_links_use_the_github_heading_fragments(self) -> None:
        source = (REPO_ROOT / 'skills/diagram-design/references/onboarding.md').read_text(encoding='utf-8')
        html = self.markdown.render(source)
        # GitHub drops the section sign but turns the space following it into a hyphen.
        for method in ('URL', 'Skill', 'Folder'):
            with self.subTest(method=method):
                self.assertIn('<h2>§ ' + method + '</h2>', html)
                self.assertIn(f'<a href="#-{method.lower()}">§ {method}</a>', html)
