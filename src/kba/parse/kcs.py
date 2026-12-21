"""Parse KB solution and article pages (KCS HTML, docs/DISCOVERY.md 3 and 4) into normalized docs."""

import re

from lxml import html as lxml_html

from kba.docs import Doc, Section, doc_id_from_path
from kba.parse.html_text import render
from kba.rhokp.solr import SolrDoc

# Solution h2 ids -> section types (DESIGN.md section 2). Other h2s in a solution are kept as "body".
SOLUTION_SECTIONS = {
    "environment": "environment",
    "issue": "issue",
    "root-cause": "root_cause",
    "diagnostic-steps": "diagnostic",
    "resolution": "resolution",
    "workaround": "resolution",
}
# Navigation lists inside articles, not content.
TOC_HEADING = re.compile(r"^\s*(table of\s+)?contents\s*$", re.IGNORECASE)
CONTENT_TAGS = {"p", "ul", "ol", "pre", "div", "table", "dl", "blockquote", "h3", "h4", "h5", "h6"}


class ParseError(ValueError):
    """The page does not have the expected KCS structure."""


def _taxonomy(main: lxml_html.HtmlElement) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for row in main.xpath(".//section[contains(@class,'taxonomy-fields')]//div[contains(@class,'taxonomy-row')]"):
        label = row.find("strong")
        values = [a.text_content().strip() for a in row.xpath(".//a[contains(@class,'taxonomy-badge')]")]
        if label is not None:
            out[label.text_content().strip()] = list(dict.fromkeys(v for v in values if v))
    return out


def _status(main: lxml_html.HtmlElement) -> str | None:
    for span in main.xpath(".//span[contains(concat(' ', @class, ' '), ' status ')]"):
        return next((c for c in span.get("class", "").split() if c != "status"), None)
    return None


def _groups(main: lxml_html.HtmlElement) -> list[tuple[lxml_html.HtmlElement | None, list]]:
    """Split the content into (h2, nodes) groups; nodes before the first h2 get None. Stops at the taxonomy.

    Before the first h2 only content elements count (the header holds the title, status and date). After it every
    element counts, because text can sit loose after an element (for example after a <br>) and render() keeps tails.
    """
    groups: list[tuple[lxml_html.HtmlElement | None, list]] = [(None, [])]
    for el in main:
        if el.tag == "section" and "taxonomy-fields" in (el.get("class") or ""):
            break
        if el.tag == "h2":
            groups.append((el, []))
        elif groups[-1][0] is not None or el.tag in CONTENT_TAGS:
            groups[-1][1].append(el)
    return groups


def _sections(main: lxml_html.HtmlElement, doc_id: str, kind: str, title: str) -> list[Section]:
    sections = []
    for n, (h2, nodes) in enumerate(_groups(main)):
        heading = h2.text_content().strip() if h2 is not None else title
        if TOC_HEADING.match(heading):
            continue
        text, code = render(nodes, lead=(h2.tail or "") if h2 is not None else "")
        if not text:
            continue
        hid = h2.get("id") if h2 is not None else None
        stype = SOLUTION_SECTIONS.get(hid or "", "body") if kind == "solution" else "body"
        sections.append(
            Section(sid=f"{doc_id}#{hid or f's{n}'}", type=stype, heading=heading, path=[heading], text=text, code=code)
        )
    return sections


def parse_kcs(page: str, rec: SolrDoc, kb_version: str, portal_url: str) -> Doc:
    """One solution or article page plus its Solr record -> normalized doc (product and version metadata: D25)."""
    try:
        main = lxml_html.fromstring(page).get_element_by_id("main-content")
    except KeyError as e:
        raise ParseError(f"{rec.path}: no main-content element") from e
    doc_id = doc_id_from_path(rec.path)
    h1 = main.find("h1")
    title = h1.text_content().strip() if h1 is not None else rec.title
    taxonomy = _taxonomy(main)
    products = taxonomy.get("Product(s)", [])
    return Doc(
        doc_id=doc_id,
        url=f"{portal_url.rstrip('/')}/{doc_id}",
        kind=rec.kind,
        title=title,
        products=products,
        versions=[],
        meta_source={"product": "tag" if products else "unknown", "version": "unknown"},
        updated=rec.modified,
        kb_version=kb_version,
        access="subscriber",
        status=_status(main),
        taxonomy=taxonomy,
        sections=_sections(main, doc_id, rec.kind, title),
    )
