"""Check Chinese Markdown spacing and emphasis and, on request, lettered action rows."""

import argparse
import re
import sys
import unicodedata
from pathlib import Path
from typing import Dict, Iterator, List, Match, NamedTuple, Tuple


HAN = re.compile("[〇\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")
HAN_SPACE = re.compile(f"{HAN.pattern} +{HAN.pattern}")
QUOTE = re.compile(r"^(?: {0,3}>[ \t]?)+")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
LIST_MARKER = re.compile(r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])([ \t]+)")
HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
RULE = re.compile(r"^ {0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$")
SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
ACTION = re.compile(r"^ {0,3}[-+*][ \t]+[A-Z]([.．。、])(.*)$")
ACTION_HEADER = re.compile(r" \*\*(?!\s)([^*]+?)(?<!\s)\*\*(?:（推荐）)?：\S")
SIMPLE_STRONG = re.compile(r"(?<!\*)\*\*(?!\*)([^*]+?)\*\*(?!\*)")
SIMPLE_ITALIC = re.compile(r"(?<!\*)\*(?![\s*])([^*]+?)(?<!\s)\*(?!\*)")
ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
# Leave link labels visible while masking inline destinations and reference IDs.
INLINE_LITERAL = re.compile(
    r"<!--.*?-->|</?[A-Za-z][^<>\n]*>|(?<=\])\((?:\\.|[^\\()\n]|\([^()\n]*\))*\)"
    r"|\]\[(?:\\.|[^\\\[\]])*\]",
    re.S,
)
REFERENCE = re.compile(
    r"^ {0,3}\[((?:\\.|[^\\\[\]\n]){1,999})\]:[ \t]*(?:\n[ \t]*)?"
    r"(<(?:\\.|[^\\<>\n])*>|(?!<)[^\s\x00-\x1f]+)"
    r"(?:(?:[ \t]+|\n[ \t]*)"
    r"""(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\((?:\\.|[^()\\\n])*\)))?"""
    r"[ \t]*(?=\n|$)"
)
LEADING_TERM = re.compile(
    r'''^(?:“[^”]*”|‘[^’]*’|「[^」]*」|『[^』]*』|"[^"]*"|'[^']*'|\*\*[^*]+\*\*)\s*'''
)


class _Fence(NamedTuple):
    quote_depth: int
    list_indent: int
    marker: str
    markdown: bool


def _frontmatter_end(lines: List[str]) -> int:
    if not lines or lines[0] != "---":
        return 0
    has_field = False
    for index in range(1, len(lines)):
        line = lines[index]
        if line in ("---", "..."):
            return index + 1 if has_field else 0
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if re.match(r"^[\w-]+:(?:[ \t]|$)", line):
            has_field = True
        elif not (has_field and line.startswith(" ")):
            return 0
    return 0


def _container_line(line: str) -> Tuple[int, str]:
    quote = QUOTE.match(line)
    depth = quote.group().count(">") if quote else 0
    if quote:
        line = line[quote.end():]
    margin = re.match(r"[ \t]*", line)[0]
    return depth, margin.expandtabs(4) + line[len(margin):]


def _heading_or_break(line: str, *, follows_paragraph: bool) -> bool:
    return bool(HEADING.match(line) or RULE.match(line) or (follows_paragraph and SETEXT.match(line)))


def _reference_lines(lines: List[str], index: int, content: str, depth: int, indent: int) -> int:
    # A destination or title on a continuation may omit its quote or list margin.
    rows = [content]
    for following in lines[index + 1:index + 3]:
        next_depth, following = _container_line(following)
        if next_depth > depth:
            break
        if following.startswith(" " * indent):
            following = following[indent:]
        if _heading_or_break(following, follows_paragraph=True) or FENCE.match(following):
            break
        rows.append(following)
    match = REFERENCE.match("\n".join(rows))
    if not match or not match[1].strip():
        return 0
    # Unescaped parentheses in a bare destination must balance.
    destination = match[2]
    if not destination.startswith("<"):
        balance = 0
        for paren in re.finditer(r"[()]", destination):
            if _escaped(destination, paren.start()):
                continue
            if paren[0] == "(":
                balance += 1
            else:
                balance -= 1
                if balance < 0:
                    return 0
        if balance:
            return 0
    return 1 + match[0].count("\n")


def _prose_blocks(text: str) -> Iterator[Tuple[int, str]]:
    """Yield consecutive prose lines so code spans can cross a soft break."""
    lines = text.splitlines()
    # A Markdown example may itself contain a fenced program or quoted example.
    fences: List[_Fence] = []
    block: List[str] = []
    list_indents: List[int] = []
    previous_depth = 0
    reference_end = 0
    for index in range(_frontmatter_end(lines), len(lines)):
        if index < reference_end:
            continue
        depth, line = _container_line(lines[index])
        while fences and (
            depth < fences[-1].quote_depth
            or (depth == fences[-1].quote_depth and line.strip()
                and not line.startswith(" " * fences[-1].list_indent))
        ):
            fences.pop()

        if depth != previous_depth:
            list_indents.clear()
            if block:
                yield index - len(block) + 1, "\n".join(block)
                block.clear()
        previous_depth = depth
        # A fence on a list marker line belongs to that item's content column.
        # Its closing fence and examples inside it use container-relative indent.
        indent = fences[-1].list_indent if fences and depth == fences[-1].quote_depth else 0
        literal = bool(fences and not fences[-1].markdown)
        if not literal and line.strip():
            while list_indents and not line.startswith(" " * list_indents[-1]):
                list_indents.pop()
            if list_indents:
                indent = max(indent, list_indents[-1])
        line = line[indent:]
        content = line
        fence = FENCE.match(line)
        if not fence and not literal and not RULE.match(line):
            item = LIST_MARKER.match(line)
            if item:
                if block:
                    yield index - len(block) + 1, "\n".join(block)
                    block.clear()
                marker = line[:item.end()].expandtabs(4)
                # Five or more padding spaces start indented code in the item.
                padding = len(marker) - item.start(1)
                width = item.start(1) + (1 if padding > 4 else padding)
                indent += width
                list_indents.append(indent)
                content = marker[width:] + line[item.end():]
                fence = FENCE.match(content)
        if fence:
            marker, info = fence.groups()
            if (fences and depth == fences[-1].quote_depth and indent == fences[-1].list_indent
                    and not info.strip() and marker.startswith(fences[-1].marker)):
                fences.pop()
                literal = True
            elif not literal and (marker[0] == "~" or "`" not in info):
                language = info.strip().split(maxsplit=1)
                markdown = bool(language and language[0].lower() in ("md", "markdown"))
                fences.append(_Fence(depth, indent, marker, markdown))
                literal = True

        if not block and not literal and content.lstrip(" ").startswith("["):
            count = _reference_lines(lines, index, content, depth, indent)
            if count:
                reference_end = index + count
                continue

        # Indented code cannot interrupt a paragraph. A heading or thematic
        # break closes that paragraph even when no blank line follows it.
        standalone = _heading_or_break(content, follows_paragraph=bool(block))
        if literal or not content.strip() or standalone or (not block and content.startswith("    ")):
            if block:
                yield index - len(block) + 1, "\n".join(block)
                block.clear()
            if standalone and not literal:
                yield index + 1, line
        else:
            block.append(line)
    if block:
        yield len(lines) - len(block) + 1, "\n".join(block)


def _escaped(text: str, index: int) -> bool:
    start = index
    while start > 0 and text[start - 1] == "\\":
        start -= 1
    return (index - start) % 2 == 1


def _mask_literals(text: str) -> str:
    # Match equal-length backtick runs. Inside an open span even an escaped
    # backtick can close it. Leave punctuation at its edges for flanking tests.
    runs = list(re.finditer(r"`+", text))
    following: Dict[int, int] = {}
    ends: Dict[int, int] = {}
    for run in reversed(runs):
        width = len(run.group())
        if width in following:
            ends[run.start()] = following[width]
        following[width] = run.end()

    pieces = []
    cursor = 0
    for run in runs:
        end = ends.get(run.start())
        if run.start() < cursor or end is None or _escaped(text, run.start()):
            continue
        pieces.extend((text[cursor:run.start()], re.sub(r"[^\n]", "`", text[run.start():end])))
        cursor = end
    pieces.append(text[cursor:])
    text = INLINE_LITERAL.sub(lambda match: re.sub(r"[^\n]", "!", match.group()), "".join(pieces))
    return ESCAPE.sub("!", text)


def _can_flank(inside: str, outside: str) -> bool:
    """Apply CommonMark's left or right flanking test, facing into a span."""
    def whitespace(char: str) -> bool:
        return char in "\t\n\f\r" or unicodedata.category(char) == "Zs"

    def punctuation(char: str) -> bool:
        return unicodedata.category(char)[0] in "PS"

    return not whitespace(inside) and (
        not punctuation(inside) or whitespace(outside) or punctuation(outside)
    )


def _strong_problem(line: str) -> bool:
    # Resolve legitimate closers first. Only inspect remaining runs in pairs:
    # an isolated marker can be literal or part of multiline emphasis.
    openers: List[Match[str]] = []
    unmatched: List[Match[str]] = []
    for run in re.finditer(r"\*+", line):
        if len(run.group()) != 2:
            continue
        before = line[run.start() - 1] if run.start() else " "
        after = line[run.end()] if run.end() < len(line) else " "
        if openers and _can_flank(before, after):
            openers.pop()
        elif _can_flank(after, before):
            openers.append(run)
        else:
            unmatched.append(run)

    remaining = sorted(unmatched + openers, key=lambda run: run.start())
    for first, second in zip(remaining, remaining[1:]):
        if line[first.end():second.start()].strip():
            return True
    return False


def _chinese_header(label: str, colon: str, body: str) -> bool:
    # A leading quoted or emphasized term can be cited in either language.
    # Use the surrounding prose to identify a Chinese explanation.
    body = body.lstrip()
    term = LEADING_TERM.match(body)
    if term:
        body = body[term.end():]
        if body.startswith(tuple("，。；：！？、")):
            return True
    return colon == "：" or bool(HAN.search(label) or HAN.match(body))


def _action_problem(line: str) -> bool:
    row = ACTION.match(line)
    if not row:
        return False
    separator, content = row.groups()
    # A Chinese option might lack its bold name entirely. Recognize the row
    # before checking the name. An English option may mention Chinese in its body.
    if separator == ".":
        colon = re.search("[:：]", content)
        if colon:
            if not _chinese_header(content[:colon.start()], colon[0], content[colon.end():]):
                return False
        elif not HAN.search(content):
            return False
    header = ACTION_HEADER.match(content)
    return (separator != "．" or header is None
            or header[1].endswith(("：", ":", "（推荐）")))


def _field_problem(line: str) -> bool:
    for label in SIMPLE_STRONG.finditer(line):
        suffix = line[label.end():]
        name = label[1]
        if name.endswith((":", "：")):
            if _chinese_header(name[:-1], name[-1], suffix):
                return True
            continue
        colon = re.match(r"\s*([:：])", suffix)
        if not colon:
            continue
        body = suffix[colon.end():]
        if _chinese_header(name, colon[1], body) and (colon[0] != "：" or body[:1].isspace()):
            return True
    return False


def check_markdown(text: str, *, action_menu: bool = False) -> Iterator[Tuple[int, str]]:
    """Yield one-based source lines and diagnostics, without modifying the text."""
    for start, block in _prose_blocks(text):
        for number, line in enumerate(_mask_literals(block).split("\n"), start):
            if action_menu and _action_problem(line):
                yield number, "Use the action header A． **标签**：正文 or A． **标签**（推荐）：正文."
                continue
            if HAN_SPACE.search(SIMPLE_ITALIC.sub(r"\1", line)):
                yield number, "Remove the space between Han characters in running Chinese."
            if "**" not in line:
                continue
            if HAN.search(line) and _strong_problem(line):
                yield number, "Check the flanking characters of the ** emphasis delimiters."
            elif action_menu and _field_problem(line):
                yield number, "Put the fullwidth colon outside the bold label, as in **标签**：正文."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--action-menu", action="store_true", help="also check Chinese report fields and lettered action rows")
    parser.add_argument("files", metavar="FILE", nargs="+", type=Path, help="UTF-8 Markdown file")
    args = parser.parse_args()
    status = 0
    for path in args.files:
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            status = 2
            continue
        for number, message in check_markdown(text, action_menu=args.action_menu):
            print(f"{path}:{number}: {message}")
            status = max(status, 1)
    return status


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
