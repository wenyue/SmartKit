import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECKER = (Path(__file__).resolve().parents[1] / 'skills' / 'rule-markdown-writing'
           / 'scripts' / 'check_chinese_markdown.py')


class ChineseMarkdownTests(unittest.TestCase):
    def setUp(self) -> None:
        caller = tempfile.TemporaryDirectory(prefix='markdown caller ')
        self.addCleanup(caller.cleanup)
        self.caller = Path(caller.name)

    def check(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, '-B', str(CHECKER), *args], cwd=self.caller,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8',
        )

    def test_prose_and_literals_remain_byte_identical(self) -> None:
        report = self.caller / '报告.md'
        original = '\r\n'.join([
            '请先**保存**，然后选择**退出**。',
            '**结果**：文件已保存。',
            '命令输出是 `**待核实。**用户名`，示例源码如下。',
            r'字面标记为 \*\*待核实。\*\*用户名。',
            '> ~~~python',
            '> value = "**待核实。**用户名"',
            '> ~~~',
            '````markdown',
            '本次检查**通过**。',
            '```text',
            '**待核实。**用户名',
            '```',
            '````',
        ]).encode('utf-8')
        report.write_bytes(original)
        result = self.check(report.name)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(report.read_bytes(), original)

    def test_chinese_prose_spacing_respects_emphasis_and_markdown_syntax(self) -> None:
        report = self.caller / 'spacing.md'
        rows = [
            '点此提 交。',
            '请 *保存*后退出。',
            '请*保存* 后退出。',
            '请*保存*后退出。',
            '* 保存文档',
            '打开 SDK 2 的文档，执行 `提 交`。',
            '[文档](<目录/提 交.md>)',
            '请 *SDK* 维护者确认。',
            '```text',
            '保 留 源 文。',
            '```',
            '> 请先保 存。',
            '[说明][参考 文档]，![示例图][图 像]。',
            '[说 明][参考 文档]。',
            '',
            '[参考 文档]: target.md',
            '[图 像]: picture.png',
            '[说明][参考 文档][下 一步](next.md)',
        ]
        report.write_text('\n'.join(rows), encoding='utf-8')
        result = self.check(report.name)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(
            [line.split(':', 2)[:2] for line in result.stdout.splitlines()],
            [[report.name, str(n)] for n in (1, 2, 3, 12, 14, 18)],
        )

    def test_all_files_report_original_lines_including_markdown_examples(self) -> None:
        documents = {
            '结果.md': '## 结果\n\n**连接失败。**请重试。\n',
            '下一步.md': '> ~~~md\n> 请**（重试）** 后继续。\n> ~~~\n',
        }
        for name, body in documents.items():
            (self.caller / name).write_bytes(body.encode('utf-8'))
        result = self.check(*documents)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('结果.md:3:', result.stdout)
        self.assertIn('下一步.md:2:', result.stdout)
        for name, body in documents.items():
            self.assertEqual((self.caller / name).read_bytes(), body.encode('utf-8'))

    def test_spacing_at_visible_inline_boundaries(self) -> None:
        cases = [
            ('返回 **受阻**并说明。', True),
            ('返回**受阻** 并说明。', True),
            ('返回 __受阻__ 并说明。', True),
            ('价格用 * 表示，必须*确认* 操作。', True),
            ('阅读 [操作](<文 件.md> "原 标题")。', True),
            ('[说明](auto.md "版本 (alpha") 后文。', True),
            ('[**操作**][参考 文档] 结束。', True),
            ('核对[选项][] 后继续。', True),
            ('回复**沿用** ，或说明原因。', True),
            ('**A** 、 **B**', True),
            ('需要迁移； SmartKit 会提示。', True),
            ('表格 | 项目， **继续** |', True),
            ('查看[操作](<文 件.md> "原 标题")后继续。', False),
            ('[文档](<目录(1， 原件.md>)。', False),
            ('先按 [开][关] 按钮。', False),
            ('先按 [开][] 按钮。', False),
            ('| **项目** | [类型][参考 文档] | ，示例 |', False),
            ('**精简呈现。** 后文引用 `保 留 ， 原文`。', False),
            ('请在 https://example.org/文档 后填写 `项 目`。', False),
            ('The **Save** and *Quit* actions use the label “保存”.', False),
            ('The dictionary lists ’tis alongside 中文.', False),
            ('请保留_字面_ 记号。', False),
            ('Use 、 between the entries in Chinese.', False),
            ('Use 、 (顿号) to separate list items.', False),
            ('English | use 、 here | 中文', False),
            ('## ，开头的标题', False),
            ('- 、开头的列表项', False),
        ]
        report = self.caller / 'visible.md'
        report.write_text('\n'.join(row for row, _ in cases) + '\n\n[参考 文档]: reference.md\n[选项]: /choices',
                          encoding='utf-8')
        result = self.check(report.name)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual([line.split(':')[1] for line in result.stdout.splitlines()],
                         [str(n) for n, (_, invalid) in enumerate(cases, 1) if invalid])

    def test_only_valid_block_reference_definitions_hide_their_ids(self) -> None:
        report = self.caller / 'references.md'
        rows = [
            '[参 考]:target.md',
            '[图 像]:',
            '  <目录/图 像.png> "图 像"',
            '[说 明][参 考]，![图 示][图 像]。',
            '',
            '[普 通]: target.md 跟随正文。',
            '',
            '[缺 失]:',
            '这 是正文。',
            '',
            '段落仍在继续。',
            '[可 见]:target.md',
            '',
            '> [引 用]:',
            '>   target(1).md',
            '> 请在此处保 存。',
            '',
            '[失 效]:target(1.md',
            '',
            '[标 题]:',
            '---',
            '> [跨 行]:',
            'target.md',
            '',
            '[可 见]:',
            '> target.md',
        ]
        report.write_text('\n'.join(rows), encoding='utf-8')
        result = self.check(report.name)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual([line.split(':')[1] for line in result.stdout.splitlines()],
                         ['4', '6', '8', '9', '12', '16', '18', '20', '25'])

    def test_only_a_closed_leading_mapping_is_frontmatter(self) -> None:
        cases = [
            ('---\n\n正文需修 改。\n\n---\n', ['3']),
            ('---\nname: example\n正文需修 改。\n---\n', ['3']),
            ('---\nname: example\ndescription: >\n  元 数据\n...\n检查正 文。\n', ['6']),
            ('---\ndescription: 元 数据\n', ['2']),
        ]
        report = self.caller / 'metadata.md'
        for source, expected in cases:
            with self.subTest(source=source):
                report.write_text(source, encoding='utf-8')
                result = self.check(report.name)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual([line.split(':')[1] for line in result.stdout.splitlines()], expected)

    def test_reference_titles_can_span_uninterrupted_lines(self) -> None:
        report = self.caller / 'titles.md'
        cases = [
            ('[参考 文档]: /docs "分行\n标 题"\n正文需修 改。', ['3']),
            ("> [参考 文档]:\n>   /docs\n>   '分 行\n> 中 间\n> 标 题'\n> 正文需修 改。", ['6']),
            ('[参 考]: /docs (保留\\)\n标 题)\n正文需修 改。', ['3']),
            ('[参 考]: /docs "未结束\n\n标 题"', ['1', '3']),
            ('[参 考]: /docs "未结束\n# 章 节\n标 题"', ['1', '2', '3']),
            ('[参 考]: /docs "未结束\n- 列 表\n标 题"', ['1', '2', '3']),
            ('[参 考]: /docs\n"分 行\n标 题" 跟随正文。', ['2', '3']),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                report.write_text(source, encoding='utf-8')
                result = self.check(report.name)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual([line.split(':')[1] for line in result.stdout.splitlines()], expected)

    def test_indented_code_cannot_interrupt_a_paragraph(self) -> None:
        report = self.caller / 'indent.md'
        rows = [
            '    起 始代码',
            '# 标题',
            '    标 题后的代码',
            '段落。',
            '    续 行。',
            '\t下 一行。',
            '',
            '    独 立代码',
            '> 引用。',
            '>     续 行。',
            '>',
            '>     独 立代码',
            '- 列表。',
            '      续 行。',
            '',
            '    列 表内的新段落。',
            '',
            '      列 表内的代码',
            '-     新 列表项内的代码',
            '- # 列表项标题',
            '      标 题后的代码',
        ]
        report.write_text('\n'.join(rows), encoding='utf-8')
        result = self.check(report.name)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual([line.split(':')[1] for line in result.stdout.splitlines()],
                         ['5', '6', '10', '14', '16'])

    def test_nested_list_source_fence_ends_before_following_prose(self) -> None:
        report = self.caller / 'list.md'
        report.write_text(
            '- 示例程序\n'
            '  - ```python\n'
            '    message = "**连接失败。**请重试。"\n'
            '    ```\n'
            '\n'
            '  **运行结果。**连接未建立。\n',
            encoding='utf-8',
        )
        result = self.check(report.name)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn('list.md:6:', result.stdout)
        self.assertNotIn('list.md:3:', result.stdout)

    def test_chinese_action_menu_is_opt_in_and_requires_delimiters_at_label(self) -> None:
        report = self.caller / 'menu.md'
        rows = [
            '> - A． **继续**（推荐）审阅：下一组。',
            '> - B． **结束**: 结束审阅。',
            '> - C. **保存**：保存结果。',
            '> - D． **跳过**(推荐)：跳过本组。',
            '> - E． **退出** ：退出本组。',
        ]
        report.write_text('\n'.join(rows), encoding='utf-8')
        ordinary = self.check(report.name)
        self.assertEqual(ordinary.returncode, 1, ordinary.stdout)
        self.assertEqual([line.split(':')[1] for line in ordinary.stdout.splitlines()], ['5'])
        menu = self.check('--action-menu', report.name)
        self.assertEqual(menu.returncode, 1, menu.stdout)
        for line in range(1, len(rows) + 1):
            self.assertIn(f'{report.name}:{line}:', menu.stdout)

    def test_localized_menu_examples_keep_their_own_punctuation(self) -> None:
        report = self.caller / 'menu.md'
        report.write_text(
            '- A． **通过**（推荐）：保存结果。\n'
            '- B． **继续**：审阅下一组。\n\n'
            '- A. **Pass** (recommended): Save the result.\n'
            '- B. **Continue**: Review the next group.\n',
            encoding='utf-8',
        )
        result = self.check('--action-menu', report.name)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_chinese_report_fields_and_actions_can_have_latin_labels(self) -> None:
        report = self.caller / 'report.md'
        cases = [
            ('**API**： 已上线。', True),
            ('**SDK：** 已发布。', True),
            ('- A. **API**：使用该接口。', True),
            ('- B． **API** ：调用外部服务。', True),
            ('**API**: 可调用外部服务。', True),
            ('- A. **SDK**: 安装客户端。', True),
            ('- A. **SDK**: “保存”会保留当前草稿。', True),
            ('- B. **API**: **保存**草稿。', True),
            ('**API**: “保存”会保留当前草稿。', True),
            ('**SDK**: **保存**草稿。', True),
            ('**SDK**: **保存**。', True),
            ('- A. **SDK**: [保存](save.md)会保留当前草稿。', True),
            ('- B. **API**: `save()` 会保留当前草稿。', True),
            ('**SDK**: [**保存**][文档] `save()` 会保留草稿。', True),
            ('**SDK**: “保存” *草稿* [说明](about.md)会保留草稿。', True),
            ('**API**：可调用外部服务。', False),
            ('- C． **SDK**：安装客户端。', False),
            ('**API**: Accepts requests.', False),
            ('- A. **SDK**: Install the “客户端” package.', False),
            ('- A. **SDK**: “保存” is the button label.', False),
            ('**API**: "保存" is the button label.', False),
            ('**SDK**: “保存”', False),
            ('- B. **API**: **保存** is the button label.', False),
            ('- A. **SDK**: [保存](save.md) keeps the draft.', False),
            ('- B. **API**: `save()` keeps the Chinese label “保存”.', False),
            ('**SDK**: [**保存**][文档] `save()` keeps the draft.', False),
            ('**SDK**: “保存” *草稿* [说明](about.md) are button labels.', False),
            ('**SDK**: [保存](save.md) `save()`', False),
        ]
        report.write_text('\n'.join(row for row, _ in cases), encoding='utf-8')
        ordinary = self.check(report.name)
        self.assertEqual(ordinary.returncode, 1, ordinary.stdout)
        self.assertEqual([line.split(':')[1] for line in ordinary.stdout.splitlines()], ['1', '4', '15'])
        result = self.check('--action-menu', report.name)
        self.assertEqual(result.returncode, 1, result.stdout)
        for line, (row, needs_fix) in enumerate(cases, start=1):
            with self.subTest(row=row):
                self.assertEqual(f'report.md:{line}:' in result.stdout, needs_fix, result.stdout)

    def test_usage_and_unreadable_input_exit_with_two(self) -> None:
        invalid = self.caller / 'bad-utf8.md'
        invalid.write_bytes(b'\xff')
        finding = self.caller / 'report.md'
        finding.write_text('**连接失败。**请重试。', encoding='utf-8')
        for args in ((), ('missing.md',), (invalid.name,), (finding.name, invalid.name)):
            with self.subTest(args=args):
                result = self.check(*args)
                self.assertEqual(result.returncode, 2, result.stdout)
                if args:
                    self.assertIn(args[-1], result.stdout)


if __name__ == '__main__':
    unittest.main()
