"""Fetch portal HTML pages once into a local cache under data/html (at most 5 parallel requests, D26)."""

import asyncio
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx

from kba.rhokp.solr import SolrDoc

MAX_CONCURRENCY = 5
RETRIES = 2
# A page without the content container is truncated or an error page (the portal's Apache can cut replies, D11).
CONTENT_MARKER = 'id="main-content"'


@dataclass
class FetchReport:
    """Counts of one fetch run and the pages that failed after retries (path, reason)."""

    fetched: int = 0
    cached: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)


def cache_path(cache_dir: Path, path: str) -> Path:
    """Where the page for a portal path is cached."""
    return cache_dir / path.lstrip("/")


def _mtime(modified: str) -> float:
    return datetime.fromisoformat(modified).timestamp()


def is_cached(cache_dir: Path, doc: SolrDoc) -> bool:
    """True when the cached page exists and carries the record's lastModifiedDate as its mtime."""
    p = cache_path(cache_dir, doc.path)
    return p.exists() and (not doc.modified or p.stat().st_mtime == _mtime(doc.modified))


async def _fetch_one(client: httpx.AsyncClient, base: str, cache_dir: Path, doc: SolrDoc) -> str | None:
    """Fetch and store one page; return the failure reason or None."""
    reason = ""
    for attempt in range(RETRIES + 1):
        try:
            r = await client.get(base + doc.path)
            if r.status_code == 200 and CONTENT_MARKER in r.text:
                p = cache_path(cache_dir, doc.path)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(r.text)
                if doc.modified:
                    os.utime(p, (_mtime(doc.modified),) * 2)
                return None
            reason = f"HTTP {r.status_code}" if r.status_code != 200 else "no main-content (truncated?)"
        except httpx.HTTPError as e:
            reason = f"{type(e).__name__}: {e}"
        await asyncio.sleep(0.5 * (attempt + 1))
    return reason


async def fetch_pages(docs: list[SolrDoc], base_url: str, cache_dir: Path, client: httpx.AsyncClient) -> FetchReport:
    """Fetch every page that is not cached in its current version."""
    report = FetchReport()
    todo = [d for d in docs if not is_cached(cache_dir, d)]
    report.cached = len(docs) - len(todo)
    sem = asyncio.Semaphore(MAX_CONCURRENCY)

    async def one(d: SolrDoc) -> None:
        async with sem:
            reason = await _fetch_one(client, base_url.rstrip("/"), cache_dir, d)
        if reason:
            report.failed.append((d.path, reason))
        else:
            report.fetched += 1

    await asyncio.gather(*(one(d) for d in todo))
    return report
