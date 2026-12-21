import asyncio

import httpx

from kba.rhokp import fetch
from kba.rhokp.fetch import cache_path, fetch_pages, is_cached
from kba.rhokp.solr import SolrDoc

PAGE = '<html><div id="main-content">x</div></html>'


def doc(n, modified="2026-01-02T03:04:05Z"):
    return SolrDoc(path=f"/solutions/{n}/index.html", kind="solution", title="T", modified=modified)


def run(docs, handler, tmp_path):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await fetch_pages(docs, "http://portal/", tmp_path, c)

    return asyncio.run(go())


def test_fetches_then_uses_cache(tmp_path):
    calls = []

    def handler(r):
        calls.append(r.url.path)
        return httpx.Response(200, text=PAGE)

    rep = run([doc(1), doc(2)], handler, tmp_path)
    assert (rep.fetched, rep.cached, rep.failed) == (2, 0, [])
    assert cache_path(tmp_path, "/solutions/1/index.html").read_text() == PAGE
    rep = run([doc(1), doc(2, modified="2026-02-01T00:00:00Z")], handler, tmp_path)
    assert (rep.fetched, rep.cached) == (1, 1)
    assert calls.count("/solutions/2/index.html") == 2


def test_truncated_or_error_pages_fail_after_retries(tmp_path, monkeypatch):
    async def no_sleep(_):
        return None

    monkeypatch.setattr(fetch.asyncio, "sleep", no_sleep)

    def handler(r):
        return httpx.Response(200, text="<html>cut") if "/1/" in r.url.path else httpx.Response(404)

    rep = run([doc(1), doc(2)], handler, tmp_path)
    assert rep.fetched == 0
    assert sorted(rep.failed) == [
        ("/solutions/1/index.html", "no main-content (truncated?)"),
        ("/solutions/2/index.html", "HTTP 404"),
    ]
    assert not is_cached(tmp_path, doc(1))
