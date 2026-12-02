"""Check Chinese Markdown spacing and emphasis and, on request, lettered action rows."""

import argparse
import re
import sys
import unicodedata
from pathlib import Path
from typing import Dict, Iterator, List, Match, NamedTuple, Set, Tuple


HAN = re.compile("[〇\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")
HAN_SPACE = re.compile(f"{HAN.pattern} +{HAN.pattern}")
PUNCT_SPACE = re.compile(
    r"\S +[，。；：！？、）】》」』]|[，；：、（【《「『] +\S"
    rf"|{HAN.pattern} +[”’]|[“‘] +{HAN.pattern}"
)
LATIN_ENUMERATION = re.compile(r"\b[A-Z] *、 *[A-Z]\b")
BARE_URL = re.compile(r"(?:https?://|ftp://|www\.)[^\s|]+", re.I)
QUOTE = re.compile(r"^(?: {0,3}>[ \t]?)+")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
LIST_MARKER = re.compile(r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])([ \t]+)")
HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t]|$)")
RULE = re.compile(r"^ {0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$")
SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
ACTION = re.compile(r"^ {0,3}[-+*][ \t]+[A-Z]([.．。、])(.*)$")
ACTION_HEADER = re.compile(r" \*\*(?!\s)([^*]+?)(?<!\s)\*\*(?:（推荐）)?：\S")
SIMPLE_STRONG = re.compile(r"(?<!\*)\*\*(?!\*)([^*]+?)\*\*(?!\*)")
STAR_EMPHASIS = re.compile(r"(?<!\*)(\*{1,2})(?![\s*])([^*]+?)(?<!\s)\1(?!\*)")
UNDERSCORE_EMPHASIS = re.compile(r"(?<!\w)(_{1,2})(?![\s_])([^_]+?)(?<!\s)\1(?!\w)")
SIMPLE_LINK = re.compile(r"(?<!!)\[([^\[\]]+)\]\(\)")
ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
# Leave link labels visible while masking inline destinations and reference IDs.
ANGLE_DESTINATION = r"<(?:\\.|[^\\<>\n])*>"
INLINE_DESTINATION = rf"(?:{ANGLE_DESTINATION}|(?!<)(?:\\.|[^\\()\s]|\((?:\\.|[^\\()\s])*\))+)"
INLINE_TITLE = r"""(?:"(?:\\.|[^\\"\n])*"|'(?:\\.|[^\\'\n])*'|\((?:\\.|[^\\()\n])*\))"""
LABEL_CHAR = r"(?:\\.|[^\\\[\]])"
INLINE_LITERAL = re.compile(
    r"<!--.*?-->|</?[A-Za-z][^<>\n]*>"
    rf"|(?<=\])\([ \t]*(?:{INLINE_DESTINATION}(?:[ \t]+{INLINE_TITLE})?[ \t]*)?\)"
    rf"|(?P<label>\[{LABEL_CHAR}+\])\[(?P<reference>{LABEL_CHAR}*)\]",
    re.S,
)
REFERENCE_LABEL = re.compile(rf"^ {{0,3}}\[({LABEL_CHAR}{{1,999}})\]:[ \t]*")
DESTINATION = re.compile(rf"({ANGLE_DESTINATION}|(?!<)[^\s\x00-\x1f]+)(?=[ \t]|$)")
LEADING_TERM = re.compile(
    r'''(?:“[^”]*”|‘[^’]*’|「[^」]*」|『[^』]*』|"[^"]*"|'[^']*'|\([^()]*\)|\[[^\[\]]*\]'''
    r"|[!`]+|(?P<em>\*{1,3}|_{1,3})(?=\S).+?(?P=em))\s*"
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


def _reference_continuations(lines: List[str], start: int, depth: int, indent: int) -> Iterator[str]:
    # A lazy continuation may omit its quote or list margin. A new block ends it.
    for index in range(start, len(lines)):
        next_depth, line = _container_line(lines[index])
        if next_depth > depth or not line.strip():
            return
        if line.startswith(" " * indent):
            line = line[indent:]
        if _heading_or_break(line, follows_paragraph=True) or FENCE.match(line) or LIST_MARKER.match(line):
            return
        yield line.lstrip(" \t")


def _valid_destination(destination: str) -> bool:
    # Unescaped parentheses in a bare destination must balance.
    if destination.startswith("<"):
        return True
    balance = 0
    for paren in re.finditer(r"[()]", destination):
        if _escaped(destination, paren.start()):
            continue
        if paren[0] == "(":
            balance += 1
        else:
            balance -= 1
            if balance < 0:
                return False
    return balance == 0


def _reference_lines(lines: List[str], index: int, rest: str, depth: int, indent: int) -> int:
    following = _reference_continuations(lines, index + 1, depth, indent)
    count = 1
    if not rest:
        rest = next(following, "")
        count += 1
    target = DESTINATION.match(rest)
    if not target or not _valid_destination(target[0]):
        return 0

    title = rest[target.end():].strip(" \t")
    # An invalid title on a later line leaves the destination-only definition
    # intact. Trailing text on the destination line invalidates the definition.
    without_title = 0 if title else count
    if not title:
        title = next(following, "")
        count += 1
    closer = {'"': '"', "'": "'", "(": ")"}.get(title[:1])
    if not closer:
        return without_title
    part = title[1:]
    while True:
        for offset, char in enumerate(part):
            if char == closer and not _escaped(part, offset):
                return without_title if part[offset + 1:].strip(" \t") else count
            if closer == ")" and char == "(" and not _escaped(part, offset):
                return without_title
        part = next(following, "")
        if not part:
            return without_title
        count += 1


def _reference_key(label: str) -> str:
    return " ".join(label.split()).casefold()


def _prose_blocks(text: str, references: Set[str]) -> Iterator[Tuple[int, str]]:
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

        label = REFERENCE_LABEL.match(content) if not block and not literal else None
        if label and label[1].strip():
            count = _reference_lines(lines, index, content[label.end():], depth, indent)
            if count:
                references.add(_reference_key(label[1]))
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


def _mask_literals(text: str, references: Set[str]) -> str:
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

    def mask_inline(match: Match[str]) -> str:
        # A plain bracket pair remains visible when its reference is undefined.
        if match["label"] is not None:
            reference = match["reference"] or match["label"][1:-1]
            if _reference_key(reference) in references:
                return match["label"] + "()" + "\n" * match["reference"].count("\n")
            return match[0]
        if match[0].startswith("("):
            return "()" + "\n" * match[0].count("\n")
        return re.sub(r"[^\n]", "!", match[0])

    text = INLINE_LITERAL.sub(mask_inline, "".join(pieces))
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
    if colon == "：" or HAN.search(label):
        return True
    # Quoted terms, link labels, emphasis and masked literals can be cited in
    # either language. Classify the first prose after those leading terms.
    body = body.lstrip()
    offset = 0
    while term := LEADING_TERM.match(body, offset):
        offset = term.end()
    return bool(HAN.match(body, offset)) or (offset > 0 and body.startswith(tuple("，。；：！？、"), offset))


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


def _visible_emphasis(span: Match[str]) -> str:
    before = span.string[span.start() - 1] if span.start() else " "
    after = span.string[span.end()] if span.end() < len(span.string) else " "
    words = span[2]
    return words if _can_flank(words[0], before) and _can_flank(words[-1], after) else span[0]


def _spacing_problem(line: str) -> str:
    marker = LIST_MARKER.match(line) or HEADING.match(line)
    if marker:
        line = line[marker.end():]
    for cell in BARE_URL.sub("`", line).split("|"):
        prose = SIMPLE_LINK.sub(r"\1", cell.strip())
        visible = STAR_EMPHASIS.sub(_visible_emphasis, prose)
        visible = UNDERSCORE_EMPHASIS.sub(_visible_emphasis, visible)
        han_gap = HAN_SPACE.search(visible)
        # Emphasis can require a space just outside its closing delimiter.
        # Check the punctuation itself for adjacent spaces before unmarking it.
        punct_gap = PUNCT_SPACE.search(prose)
        if not han_gap and not punct_gap:
            continue
        # English prose may cite several Chinese labels as separate terms.
        # Spacing inside their text is still visible in the source.
        narration = LEADING_TERM.sub(" ", cell)
        if (not HAN.search(narration) and re.search(r"[A-Za-z]{2,}", narration)
                and not HAN_SPACE.search(cell)):
            continue
        if han_gap:
            return "Remove the space between Han characters in running Chinese."
        if punct_gap and (HAN.search(visible) or LATIN_ENUMERATION.search(visible)):
            return "Remove the space beside Chinese punctuation in running text."
    return ""


def check_markdown(text: str, *, action_menu: bool = False) -> Iterator[Tuple[int, str]]:
    """Yield one-based source lines and diagnostics, without modifying the text."""
    # A reference can be defined after the paragraph that uses it.
    references: Set[str] = set()
    blocks = list(_prose_blocks(text, references))
    for start, block in blocks:
        for number, line in enumerate(_mask_literals(block, references).split("\n"), start):
            if action_menu and _action_problem(line):
                yield number, "Use the action header A． **标签**：正文 or A． **标签**（推荐）：正文."
                continue
            if "**" in line and HAN.search(line) and _strong_problem(line):
                yield number, "Check the flanking characters of the ** emphasis delimiters."
            elif action_menu and _field_problem(line):
                yield number, "Put the fullwidth colon outside the bold label, as in **标签**：正文."
                continue
            spacing = _spacing_problem(line)
            if spacing:
                yield number, spacing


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
