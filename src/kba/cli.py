"""Command line: `kba fetch` (enumerate in Solr, cache the HTML pages) and `kba parse` (cache -> normalized docs)."""

import argparse
import asyncio
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import partial
from pathlib import Path

import httpx

from kba.docs import Doc, write_docs
from kba.parse.kcs import ParseError, parse_kcs
from kba.parse.report import parse_report
from kba.rhokp.fetch import FetchReport, cache_path, fetch_pages
from kba.rhokp.solr import SolrDoc, enumerate_docs, index_date
from kba.settings import get_settings

CORES = {"solution": "portal-protected", "article": "portal-protected"}


def manifest_path(data_dir: Path, kind: str) -> Path:
    """The enumerated Solr records of one kind (JSONL); its first line holds the kb_version."""
    return data_dir / "manifest" / f"{kind}.jsonl"


def write_manifest(path: Path, kb_version: str, docs: list[SolrDoc]) -> None:
    """Store the kb_version line and one line per record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        f.write(json.dumps({"kb_version": kb_version}) + "\n")
        for d in docs:
            f.write(json.dumps(asdict(d)) + "\n")


def read_manifest(path: Path) -> tuple[str, list[SolrDoc]]:
    """The kb_version and the records of a manifest."""
    lines = path.read_text().splitlines()
    return json.loads(lines[0])["kb_version"], [SolrDoc(**json.loads(x)) for x in lines[1:]]


async def _fetch(docs: list[SolrDoc], portal_url: str, cache_dir: Path) -> FetchReport:
    async with httpx.AsyncClient(timeout=60) as client:
        return await fetch_pages(docs, portal_url, cache_dir, client)


def cmd_fetch(kinds: list[str]) -> int:
    """Enumerate each kind in Solr, write its manifest, fetch the pages into data/html."""
    s = get_settings()
    failed = 0
    for kind in kinds:
        with httpx.Client(timeout=120) as c:
            kb_version = index_date(c, s.rhokp_solr_url, CORES[kind])
            docs = list(enumerate_docs(c, s.rhokp_solr_url, CORES[kind], kind))
        write_manifest(manifest_path(s.data_dir, kind), kb_version, docs)
        print(f"{kind}: {len(docs)} records in Solr (kb_version {kb_version})", flush=True)
        rep = asyncio.run(_fetch(docs, s.rhokp_url, s.data_dir / "html"))
        print(f"{kind}: fetched {rep.fetched}, already cached {rep.cached}, failed {len(rep.failed)}", flush=True)
        for path, reason in rep.failed[:20]:
            print(f"  FAILED {path}: {reason}")
        failed += len(rep.failed)
    return 1 if failed else 0


def _parse_one(rec: SolrDoc, cache_dir: Path, kb_version: str, portal_url: str) -> Doc | str:
    """Parse one cached page; a string is the reason it failed."""
    p = cache_path(cache_dir, rec.path)
    if not p.exists():
        return f"{rec.path}: not in cache"
    try:
        return parse_kcs(p.read_text(), rec, kb_version, portal_url)
    except ParseError as e:
        return str(e)


def cmd_parse(kinds: list[str]) -> int:
    """Parse the cached pages of each kind into data/docs/<kind>.jsonl and print the parse report."""
    s = get_settings()
    failed = 0
    for kind in kinds:
        kb_version, recs = read_manifest(manifest_path(s.data_dir, kind))
        one = partial(_parse_one, cache_dir=s.data_dir / "html", kb_version=kb_version, portal_url=s.rhokp_url)
        with ProcessPoolExecutor() as pool:
            results = list(pool.map(one, recs, chunksize=200))
        docs = [r for r in results if isinstance(r, Doc)]
        errors = [r for r in results if isinstance(r, str)]
        write_docs(s.data_dir / "docs" / f"{kind}.jsonl", docs)
        print(f"{kind}: parsed {len(docs)}, failed {len(errors)}")
        for e in errors[:20]:
            print(f"  FAILED {e}")
        print(json.dumps(parse_report(docs), indent=1))
        failed += len(errors)
    return 1 if failed else 0


def main() -> None:
    """Entry point of the `kba` command."""
    ap = argparse.ArgumentParser(prog="kba", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="enumerate in Solr and cache the HTML pages")
    f.add_argument("--kind", action="append", choices=sorted(CORES), required=True)
    p = sub.add_parser("parse", help="parse the cached pages into normalized docs (data/docs/<kind>.jsonl)")
    p.add_argument("--kind", action="append", choices=sorted(CORES), required=True)
    args = ap.parse_args()
    sys.exit({"fetch": cmd_fetch, "parse": cmd_parse}[args.cmd](args.kind))
