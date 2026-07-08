from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import quote

CITE_MARKER_RE = re.compile(r"\[(\d{1,2})\]")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
BULLET_RE = re.compile(r"^[\*\-]\s+(.+)$")
NUMBERED_RE = re.compile(r"^\d+\.\s+(.+)$")


def _cite_link(n: int, citations: list[dict[str, Any]] | None) -> str:
    if not citations or n < 1 or n > len(citations):
        return html.escape(f"[{n}]")
    cite = citations[n - 1]
    if not isinstance(cite, dict):
        return html.escape(f"[{n}]")
    eid = cite.get("entity_id", "")
    cid = cite.get("chunk_id") or ""
    q = f"/source/{eid}?chunk_id={quote(cid, safe='')}"
    label = html.escape(f"[{n}]")
    return (
        f'<a class="cite-link" href="{html.escape(q)}" '
        f'hx-get="{html.escape(q)}" hx-target="#source-panel" '
        f'hx-swap="innerHTML">{label}</a>'
    )


def _link_citations_only(text: str, citations: list[dict[str, Any]] | None) -> str:
    if not text:
        return ""
    parts: list[str] = []
    last = 0
    for m in CITE_MARKER_RE.finditer(text):
        parts.append(html.escape(text[last : m.start()]))
        parts.append(_cite_link(int(m.group(1)), citations))
        last = m.end()
    parts.append(html.escape(text[last:]))
    return "".join(parts)


def _inline_format(text: str, citations: list[dict[str, Any]] | None) -> str:
    """Escape, link [n], bold **text**."""
    if not text:
        return ""
    out: list[str] = []
    pos = 0
    for m in re.finditer(r"\*\*(.+?)\*\*", text):
        out.append(_link_citations_only(text[pos : m.start()], citations))
        out.append(f"<strong>{_link_citations_only(m.group(1), citations)}</strong>")
        pos = m.end()
    out.append(_link_citations_only(text[pos:], citations))
    return "".join(out)


def format_answer_html(answer: str, citations: list[dict[str, Any]] | None) -> str:
    """Render answer as structured HTML with linked citations."""
    if not answer or not answer.strip():
        return ""

    blocks = re.split(r"\n\s*\n", answer.strip())
    html_parts: list[str] = []

    for block in blocks:
        lines = [ln.rstrip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue

        if all(BULLET_RE.match(ln) for ln in lines):
            items = "".join(
                f"<li>{_inline_format(BULLET_RE.match(ln).group(1), citations)}</li>"
                for ln in lines
            )
            html_parts.append(f'<ul class="answer-list">{items}</ul>')
            continue

        if all(NUMBERED_RE.match(ln) for ln in lines):
            items = "".join(
                f"<li>{_inline_format(NUMBERED_RE.match(ln).group(1), citations)}</li>"
                for ln in lines
            )
            html_parts.append(f'<ol class="answer-list">{items}</ol>')
            continue

        for ln in lines:
            hm = HEADING_RE.match(ln)
            if hm:
                level = len(hm.group(1))
                tag = "h3" if level == 1 else "h4" if level == 2 else "h5"
                html_parts.append(
                    f"<{tag} class=\"answer-heading\">"
                    f"{_inline_format(hm.group(2), citations)}</{tag}>"
                )
            elif BULLET_RE.match(ln):
                html_parts.append(
                    f"<ul class=\"answer-list\"><li>"
                    f"{_inline_format(BULLET_RE.match(ln).group(1), citations)}"
                    f"</li></ul>"
                )
            else:
                html_parts.append(
                    f"<p class=\"answer-para\">{_inline_format(ln, citations)}</p>"
                )

    return "\n".join(html_parts)


def link_citations_in_answer(answer: str, citations: list[dict[str, Any]] | None) -> str:
    """Legacy: plain text with breaks; prefer format_answer_html."""
    return format_answer_html(answer, citations)
