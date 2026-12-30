"""Render the same file comparison at phone, split-window and desktop widths."""
from __future__ import annotations

import base64
import difflib
import hashlib
import html
from pathlib import Path
import re
from typing import Dict, Iterator, Optional, Sequence, Tuple


def content_id(data: Optional[bytes]) -> str:
    return "absent" if data is None else hashlib.sha256(data).hexdigest()


def describe(content: Optional[bytes]) -> str:
    if content is None:
        return "不存在"
    crlf = content.count(b"\r\n")
    ending = "有末尾换行" if content.endswith((b"\n", b"\r")) else "无末尾换行"
    return "%d 字节；CRLF %d，LF %d，CR %d；%s" % (
        len(content), crlf, content.count(b"\n") - crlf, content.count(b"\r") - crlf, ending)


_STYLES = Path(__file__).with_name("diff.css").read_text(encoding="utf-8")
_SCRIPT = Path(__file__).with_name("diff.js").read_text(encoding="utf-8")
SCRIPT_HASH = base64.b64encode(hashlib.sha256(_SCRIPT.encode()).digest()).decode("ascii")

_TOKEN = re.compile(
    r"""//.*|\#.*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`"""
    r"|\w+|\s+|===|!==|==|!=|=>|->|<=|>=|&&|\|\||\?\?|."
)
_KEYWORDS = frozenset("""
    abstract as async await break case catch class const continue def default do else enum
    except export extends false final finally for from function if implements import in interface
    is let new null None private public raise return static switch throw true try var void while
    with yield True False
""".split())


def _code(text: str, other: Optional[str]) -> str:
    tokens = _TOKEN.findall(text)
    changed = set()
    if other is not None and max(len(text), len(other)) <= 512:
        peer = _TOKEN.findall(other)
        matcher = difflib.SequenceMatcher(None, tokens, peer)
        # Indentation alone must not make two unrelated statements look similar.
        matches = matcher.get_matching_blocks()
        common = sum(not token.isspace() for a, _, n in matches for token in tokens[a:a+n])
        total = sum(not token.isspace() for token in tokens + peer)
        if total and 2 * common >= 0.55 * total:
            for tag, a, b, _, _ in matcher.get_opcodes():
                if tag != "equal":
                    changed.update(range(a, b))

    parts = []
    for index, token in enumerate(tokens):
        value = html.escape(token).replace(" ", "&nbsp;")
        if token.startswith(("//", "#", "/*")):
            value = f'<span class="comment">{value}</span>'
        elif token.startswith(("'", '"', "`")):
            value = f'<span class="string">{value}</span>'
        elif token in _KEYWORDS:
            value = f'<span class="keyword">{value}</span>'
        if index in changed:
            value = f"<mark>{value}</mark>"
        parts.append(value)
    return "".join(parts)


class DiffLimitExceeded(ValueError):
    """A complete comparison cannot fit the preview budget."""


def _repeated_matches(old: Sequence[str], new: Sequence[str]) -> Tuple[difflib.Match, ...]:
    """Find short edit scripts where SequenceMatcher discarded frequent anchors."""
    # Bound Myers' search to sparse edits. Each diagonal keeps only its furthest
    # position and the matching runs on that path, never a full edit matrix.
    max_edits = 128
    if abs(len(old) - len(new)) > max_edits or set(old).isdisjoint(new):
        return ()
    frontier: Dict[int, Tuple[int, Tuple[difflib.Match, ...]]] = {1: (0, ())}
    for edits in range(max_edits + 1):
        for diagonal in range(-edits, edits + 1, 2):
            if diagonal == -edits or (diagonal != edits and
                                      frontier[diagonal-1][0] < frontier[diagonal+1][0]):
                i, runs = frontier[diagonal+1]
            else:
                i, runs = frontier[diagonal-1]
                i += 1
            j = i - diagonal
            start = i
            while i < len(old) and j < len(new) and old[i] == new[j]:
                i += 1
                j += 1
            if i > start:
                runs += (difflib.Match(start, start - diagonal, i - start),)
            if i >= len(old) and j >= len(new):
                return runs
            frontier[diagonal] = i, runs
    return ()


def _opcodes(old: Sequence[str], new: Sequence[str], compact: bool) -> Iterator[Tuple[str, int, int, int, int]]:
    for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if not compact or tag != "replace":
            yield tag, a, b, c, d
            continue

        # Keep an identical suffix together so a substitution among repeated
        # lines does not look like an insertion and a deletion at the file end.
        left, right = b, d
        while left > a and right > c and old[left-1] == new[right-1]:
            left -= 1
            right -= 1
        i, j = a, c
        for x, y, length in _repeated_matches(old[a:left], new[c:right]):
            if i < a+x or j < c+y:
                yield "replace", i, a+x, j, c+y
            i, j = a+x+length, c+y+length
            yield "equal", a+x, i, c+y, j
        if i < left or j < right:
            yield "replace", i, left, j, right
        if left < b:
            yield "equal", left, b, right, d


def render(title: str, before: Optional[bytes], after: Optional[bytes], right: str, description: str = "",
           *, github: Optional[str] = None, max_lines: Optional[int] = None) -> bytes:
    old = (before or b"").decode("utf-8").splitlines()
    new = (after or b"").decode("utf-8").splitlines()
    compact = max_lines is not None and max(len(old), len(new)) > max_lines

    def line(text: str, number: int, side: str, sign: str = "", row: int = 1,
             other: Optional[str] = None) -> str:
        label = "修改前" if side == "old" else "修改后"
        return (f'<div class="line {side}" style="--row:{row}" data-n="{number}">'
                f'<button class="number" aria-label="{label}第 {number} 行">{number} {sign}</button>'
                f'<code>{_code(text, other)}</code></div>')

    chunks = []
    additions = deletions = changes = omitted = 0
    for tag, a, b, c, d in _opcodes(old, new, compact):
        # Only unchanged lines can be omitted, so both sides skip the same count.
        start = a + (5 if a or c else 0)
        end = b - (5 if b < len(old) or d < len(new) else 0)
        if compact and tag == "equal":
            omitted += max(0, end - start)
        if max_lines is not None and max(b, d) - omitted > max_lines:
            raise DiffLimitExceeded(f"改动及上下文超过每侧 {max_lines} 行的预览上限。")
        if tag == "equal":
            fold = end > start and (a > 0 or c > 0 or b < len(old) or d < len(new))
            for i, j in zip(range(a, b), range(c, d)):
                if compact and start <= i < end:
                    if i == start:
                        chunks.append(f'<section>已省略 {end-start} 行未修改代码</section>')
                    continue
                if fold and i == start:
                    chunks.append(f'<details class="fold"><summary>展开 {end-start} 行未修改代码</summary>')
                chunks.append('<div class="pair context">' + line(old[i], i+1, "old")
                              + line(new[j], j+1, "new") + '</div>')
                if fold and i + 1 == end:
                    chunks.append('</details>')
        else:
            additions += d - c
            deletions += b - a
            changes += 1
            chunks.append('<div class="pair change">')
            for i in range(b - a):
                chunks.append(line(old[a+i], a+i+1, "old", "−", i+1, new[c+i] if c+i < d else None))
            for i in range(d - c):
                chunks.append(line(new[c+i], c+i+1, "new", "+", i+1, old[a+i] if a+i < b else None))
            chunks.append('</div>')

    github_link = (f'<a class="github" href="{html.escape(github)}" target="_blank" rel="noopener noreferrer">'
                   '在 GitHub 查看</a>' if github else "")
    note = ""
    if before == after:
        note = "<p>文件内容相同。</p>"
    elif old == new and None not in (before, after):
        note = "<p>仅换行符或文件末尾换行发生变化。</p>"
    elif not old and not new:
        note = "<p>新增空文件。</p>" if before is None else "<p>删除空文件。</p>"
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="smartkit-after" content="{content_id(after)}"><title>{html.escape(title)} · Diff</title>
<style>{_STYLES}</style></head>
<body>
<header>
  <div class="file"><h1 dir="rtl"><bdi>{html.escape(title)}</bdi></h1>
    <strong class="plus">+{additions}</strong><strong class="minus">−{deletions}</strong>
    {github_link}
    <a id="manual" hidden>行链接</a>
    <button id="info" aria-expanded="false" aria-controls="metadata">详情</button>
  </div>
  <nav aria-label="比对工具">
    <button id="prev" aria-label="上一处修改">↑</button>
    <output id="count">0 / {changes}</output>
    <button id="next" aria-label="下一处修改">↓</button>
    <button id="expand">展开全部</button>
    <select id="layout" aria-label="比对布局"><option value="auto">自动</option>
      <option value="split">并排</option><option value="unified">上下</option></select>
    <span class="hint">点击或拖选行号复制链接 · Shift 扩选</span>
  </nav>
</header>
<section id="metadata" hidden>{html.escape(title)}<br>{html.escape(description)}<br>
评审基线：{describe(before)}<br>{html.escape(right)}：{describe(after)}</section>
{note}
<main><div class="pair head"><span>评审基线</span><span>{html.escape(right)}</span></div>
{''.join(chunks)}</main>
<div id="message" role="status"></div>
<script>{_SCRIPT}</script></body></html>""".encode()
