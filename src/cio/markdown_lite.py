"""A tiny Markdown-to-HTML converter for the subset our own reports use.

Supported: ``#`` and ``##`` headings, paragraphs, ``-`` bullet lists (nested by two
spaces), pipe tables, and inline ``**bold**``, `` `code` `` and whole-line ``_italic_``.

Safety: every piece of text is HTML-escaped BEFORE any tag is added, so text from a
data provider can never become HTML or script.
"""

from __future__ import annotations

import html
import re

_BULLET = re.compile(r"^( *)- (.*)$")
_SEPARATOR_CELL = re.compile(r"^:?-{3,}:?$")


def _inline(text: str) -> str:
    parts = re.split(r"(`[^`]*`)", html.escape(text, quote=False))
    out = []
    for part in parts:
        if len(part) >= 2 and part.startswith("`") and part.endswith("`"):
            out.append(f"<code>{part[1:-1]}</code>")
        else:
            out.append(re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", part))
    return "".join(out)


def _line(text: str) -> str:
    if len(text) > 2 and text.startswith("_") and text.endswith("_"):
        return f"<em>{_inline(text[1:-1])}</em>"
    return _inline(text)


def _render_list(items: list[tuple[int, str]], start: int) -> tuple[str, int]:
    level = items[start][0]
    parts = ["<ul>"]
    i = start
    while i < len(items) and items[i][0] >= level:
        parts.append(f"<li>{_line(items[i][1])}")
        i += 1
        if i < len(items) and items[i][0] > level:
            nested, i = _render_list(items, i)
            parts.append(nested)
        parts.append("</li>")
    parts.append("</ul>")
    return "".join(parts), i


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def to_html(markdown: str) -> str:
    lines = markdown.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith("## "):
            out.append(f"<h2>{_inline(line[3:])}</h2>")
            i += 1
        elif line.startswith("# "):
            out.append(f"<h1>{_inline(line[2:])}</h1>")
            i += 1
        elif line.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(_cells(lines[i]))
                i += 1
            has_header = len(rows) > 1 and all(_SEPARATOR_CELL.match(c) for c in rows[1])
            head, body = (rows[0], rows[2:]) if has_header else (None, rows)
            table = ["<div class='scroll'><table>"]
            if head:
                table.append("<thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead>")
            table.append("<tbody>")
            table += ["<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in row) + "</tr>" for row in body]
            table.append("</tbody></table></div>")
            out.append("".join(table))
        elif _BULLET.match(line):
            items = []
            while i < len(lines) and _BULLET.match(lines[i]):
                match = _BULLET.match(lines[i])
                items.append((len(match.group(1)) // 2, match.group(2)))
                i += 1
            position = 0
            while position < len(items):
                rendered, position = _render_list(items, position)
                out.append(rendered)
        else:
            paragraph = [line.strip()]
            i += 1
            while (i < len(lines) and lines[i].strip() and not lines[i].startswith("#")
                   and not lines[i].lstrip().startswith("|") and not _BULLET.match(lines[i])):
                paragraph.append(lines[i].strip())
                i += 1
            out.append(f"<p>{_line(' '.join(paragraph))}</p>")
    return "\n".join(out)
