"""Render HTML elements as structured plain text: paragraphs, nested and numbered lists, code fences, tables."""

import re

from lxml import html as lxml_html

SKIP_TAGS = {"script", "style", "button", "nav", "noscript", "svg"}
# Portal notes inside links ("This content is not included.") are not document text.
SKIP_CLASSES = {"mimir-link-warn-msg"}
INLINE_TAGS = {
    "a",
    "span",
    "strong",
    "b",
    "em",
    "i",
    "sub",
    "sup",
    "small",
    "time",
    "abbr",
    "kbd",
    "var",
    "samp",
    "u",
    "mark",
    "bdo",
    "label",
    "font",
    "cite",
    "q",
    "s",
    "del",
    "ins",
}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
# Placeholders that survive whitespace collapsing: a <br> line break, and a space inside inline code (commands keep
# their exact spacing; the verifier compares them character by character).
BREAK, CODE_SPACE = "\x01", "\x02"


class _Text:
    """Accumulates blocks of text and the code blocks found while walking a tree."""

    def __init__(self) -> None:
        self.blocks: list[str] = []
        self.code: list[str] = []
        self.buf = ""

    def flush(self) -> None:
        line = re.sub(r"\s+", " ", self.buf).replace(BREAK, "\n")
        line = "\n".join(x.strip() for x in line.split("\n")).strip()
        if line:
            self.blocks.append(line.replace(CODE_SPACE, " "))
        self.buf = ""


def _skipped(el: lxml_html.HtmlElement) -> bool:
    return el.tag in SKIP_TAGS or bool(SKIP_CLASSES & set((el.get("class") or "").split()))


def _list(el: lxml_html.HtmlElement, t: _Text) -> None:
    n = int(el.get("start") or 1)
    for li in (c for c in el if c.tag == "li"):
        marker = f"{n}. " if el.tag == "ol" else "- "
        sub = _Text()
        _children(li, sub)
        sub.flush()
        t.code += sub.code
        pad = " " * len(marker)
        lines = "\n\n".join(sub.blocks).split("\n") or [""]
        t.blocks.append("\n".join([marker + lines[0]] + [pad + x if x else x for x in lines[1:]]))
        n += 1


def _table(el: lxml_html.HtmlElement, t: _Text) -> None:
    for tr in el.iter("tr"):
        cells = [re.sub(r"\s+", " ", c.text_content()).strip() for c in tr if c.tag in ("td", "th")]
        if any(cells):
            t.blocks.append("| " + " | ".join(cells) + " |")


def _element(el: lxml_html.HtmlElement, t: _Text) -> None:
    tag = el.tag if isinstance(el.tag, str) else ""
    if not tag or _skipped(el):
        pass
    elif tag == "pre":
        t.flush()
        code = el.text_content().strip("\n")
        t.code.append(code)
        t.blocks.append(f"```\n{code}\n```")
    elif tag in ("ul", "ol"):
        t.flush()
        _list(el, t)
    elif tag == "table":
        t.flush()
        _table(el, t)
    elif tag == "br":
        t.buf += BREAK
    elif tag == "code":
        t.buf += "`" + el.text_content().replace(" ", CODE_SPACE) + "`"
    elif tag in INLINE_TAGS:
        t.buf += el.text or ""
        _children(el, t, with_text=False)
    elif tag in HEADINGS:
        t.flush()
        t.buf = "#" * min(int(tag[1]), 4) + " " + el.text_content()
        t.flush()
    else:
        t.flush()
        _children(el, t)
        t.flush()
    t.buf += el.tail or ""


def _children(el: lxml_html.HtmlElement, t: _Text, with_text: bool = True) -> None:
    if with_text:
        t.buf += el.text or ""
    for c in el:
        _element(c, t)


def render(nodes: list[lxml_html.HtmlElement], lead: str = "") -> tuple[str, list[str]]:
    """Text of the nodes (blocks separated by blank lines) and their code blocks, verbatim; `lead` is loose text
    that comes before the first node."""
    t = _Text()
    t.buf = lead
    for n in nodes:
        _element(n, t)
    t.flush()
    return "\n\n".join(t.blocks), t.code
