"""Enumerate documents in one RHOKP Solr core (per-core /query handler, cursorMark paging; docs/DISCOVERY.md 2)."""

from collections.abc import Iterator
from dataclasses import dataclass

import httpx

# The cores' /select handler merges portal and portal-protected (shards default); /query stays on one core.
HANDLER = "query"


@dataclass(frozen=True)
class SolrDoc:
    """The Solr record of one page: its portal path, kind, title and last change."""

    path: str
    kind: str
    title: str
    modified: str


def _get(client: httpx.Client, url: str, params: dict) -> dict:
    r = client.get(url, params={**params, "wt": "json"})
    if r.status_code != 200:
        raise RuntimeError(f"Solr {url} returned HTTP {r.status_code}: {r.text[:200]}")
    return r.json()


def enumerate_docs(client: httpx.Client, solr_url: str, core: str, kind: str, rows: int = 1000) -> Iterator[SolrDoc]:
    """Yield every record of documentKind `kind` in `core`, sorted by resourceName (the cores' uniqueKey)."""
    url = f"{solr_url.rstrip('/')}/{core}/{HANDLER}"
    params = {
        "q": f"documentKind:{kind}",
        "fl": "resourceName,documentKind,title,lastModifiedDate",
        "sort": "resourceName asc",
        "rows": rows,
        "facet": "false",
        "hl": "false",
    }
    cursor = "*"
    while True:
        data = _get(client, url, {**params, "cursorMark": cursor})
        for d in data["response"]["docs"]:
            yield SolrDoc(
                path=d["resourceName"],
                kind=d["documentKind"],
                title=d.get("title", ""),
                modified=d.get("lastModifiedDate", ""),
            )
        nxt = data["nextCursorMark"]
        if nxt == cursor:
            return
        cursor = nxt


def index_date(client: httpx.Client, solr_url: str, core: str) -> str:
    """The date the core was indexed (newest `timestamp`, YYYY-MM-DD): the snapshot's kb_version."""
    url = f"{solr_url.rstrip('/')}/{core}/{HANDLER}"
    data = _get(client, url, {"q": "*:*", "rows": 0, "stats": "true", "stats.field": "timestamp", "facet": "false"})
    return data["stats"]["stats_fields"]["timestamp"]["max"][:10]
