"""Counts-only parse-quality report over normalized docs (no document text, so it can be shown and logged)."""

from collections import Counter
from collections.abc import Iterable

from kba.docs import Doc


def parse_report(docs: Iterable[Doc], top: int = 15) -> dict:
    """Share of docs per section type, with product tags, with code, without sections; top product tags."""
    n, types, products, flags = 0, Counter(), Counter(), Counter()
    for d in docs:
        n += 1
        types.update({s.type for s in d.sections})
        products.update(d.products)
        flags["product_tag"] += bool(d.products)
        flags["code"] += any(s.code for s in d.sections)
        flags["no_sections"] += not d.sections
        flags[f"status_{d.status}"] += 1
    share = {k: f"{v / n:.1%}" for k, v in sorted(types.items())} if n else {}
    return {
        "docs": n,
        "section_share": share,
        "flags": {k: f"{v} ({v / n:.1%})" for k, v in flags.items()} if n else {},
        "top_products": products.most_common(top),
    }
