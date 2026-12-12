"""Render the same file comparison at phone, split-window and desktop widths."""
from __future__ import annotations

import difflib
import hashlib
import html
from typing import List, Optional


def content_id(data: Optional[bytes]) -> str:
    return "absent" if data is None else hashlib.sha256(data).hexdigest()


def describe(content: Optional[bytes]) -> str:
    if content is None:
        return "不存在"
    crlf = content.count(b"\r\n")
    ending = "有末尾换行" if content.endswith((b"\n", b"\r")) else "无末尾换行"
    return "%d 字节；CRLF %d，LF %d，CR %d；%s" % (
        len(content), crlf, content.count(b"\n") - crlf, content.count(b"\r") - crlf, ending)


def render(title: str, before: Optional[bytes], after: Optional[bytes], right: str, description: str = "") -> bytes:
    old = (before or b"").decode("utf-8").splitlines()
    new = (after or b"").decode("utf-8").splitlines()

    def escape(text: str) -> str:
        return html.escape(text).replace(" ", "&nbsp;")

    def line(text: str, number: int, sign: str, row: int = 1, other: Optional[str] = None) -> str:
        source = text.expandtabs(4)
        code = escape(source)
        if other is not None and max(len(source), len(other)) <= 512:
            matcher = difflib.SequenceMatcher(None, source, other.expandtabs(4))
            if matcher.ratio() >= 0.75:
                code = "".join(
                    escape(source[a:b]) if tag == "equal" else "<mark>" + escape(source[a:b]) + "</mark>"
                    for tag, a, b, _, _ in matcher.get_opcodes() if a != b
                )
        return f'<div class="line" style="--row:{row}"><small>{number} {sign}</small><code>{code}</code></div>'

    def side(lines: List[str], start: int, sign: str, counterparts: List[str]) -> str:
        return "".join(line(text, start + i + 1, sign, i + 1, counterparts[i] if i < len(counterparts) else None)
                       for i, text in enumerate(lines))

    chunks = []
    for tag, a, b, c, d in difflib.SequenceMatcher(None, old, new).get_opcodes():
        if tag == "equal":
            for i, j in zip(range(a, b), range(c, d)):
                chunks.append('<div class="pair context">' + line(old[i], i+1, " ") + line(new[j], j+1, " ") + '</div>')
        else:
            # DOM order gives unified diffs all deletions first. The wide grid pairs corresponding rows.
            removed = side(old[a:b], a, "−", new[c:d])
            added = side(new[c:d], c, "+", old[a:b])
            chunks.append(f'<div class="pair"><div class="removed">{removed}</div><div class="added">{added}</div></div>')
    note = "<p>仅换行符或文件末尾换行发生变化。</p>" if before != after and old == new and None not in (before, after) else ""
    css = """*{box-sizing:border-box}body{margin:1rem;font:15px system-ui;color:#24292f}h1,p{overflow-wrap:anywhere}
.diff{container-type:inline-size}.pair,.head{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}
.line{display:flex;min-width:0;font:13px/1.55 monospace}.line small{flex:none;min-width:5ch;text-align:right;color:#59636e;padding:0 .4em}
code{white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}.removed,.added{display:contents}.removed .line,.added .line{grid-row:var(--row)}.removed .line{grid-column:1}.added .line{grid-column:2}
mark{background:transparent;color:inherit;font-weight:bold;text-decoration:underline}.removed .line{background:#ffe6e6}.added .line{background:#dcf6df}
.head{font-weight:bold;background:#eef1f4}.pair>div:nth-child(2){border-left:1px solid #d0d7de}
@container(max-width:52rem){.pair{display:block}.context>.line:first-child,.head{display:none}.pair>div:nth-child(2){border:0}}"""
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="smartkit-after" content="' + content_id(after) + '"><title>' + html.escape(title) + ' · Diff</title><style>' + css
            + '</style><h1>' + html.escape(title) + '</h1><p>' + html.escape(description) + '</p><p>评审基线：'
            + describe(before) + '<br>' + html.escape(right) + '：' + describe(after) + '</p>' + note
            + '<div class="diff"><div class="head"><span>评审基线</span><span>' + html.escape(right)
            + '</span></div>' + ''.join(chunks) + '</div></html>').encode()
