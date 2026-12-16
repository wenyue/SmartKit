"""Render the same file comparison at phone, split-window and desktop widths."""
from __future__ import annotations

import base64
import difflib
import hashlib
import html
from pathlib import Path
import re
from typing import Optional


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


def render(title: str, before: Optional[bytes], after: Optional[bytes], right: str, description: str = "",
           *, github: Optional[str] = None) -> bytes:
    old = (before or b"").decode("utf-8").splitlines()
    new = (after or b"").decode("utf-8").splitlines()

    def line(text: str, number: int, side: str, sign: str = "", row: int = 1,
             other: Optional[str] = None) -> str:
        label = "修改前" if side == "old" else "修改后"
        return (f'<div class="line {side}" style="--row:{row}" data-n="{number}">'
                f'<button class="number" aria-label="{label}第 {number} 行">{number} {sign}</button>'
                f'<code>{_code(text, other)}</code></div>')

    chunks = []
    additions = deletions = changes = 0
    for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if tag == "equal":
            start = a + (5 if a or c else 0)
            end = b - (5 if b < len(old) or d < len(new) else 0)
            fold = end > start and (a > 0 or c > 0 or b < len(old) or d < len(new))
            for i, j in zip(range(a, b), range(c, d)):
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
