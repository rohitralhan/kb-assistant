import httpx

from kba.rhokp.solr import enumerate_docs, index_date

PAGES = {
    "*": (["/solutions/1/index.html", "/solutions/2/index.html"], "c1"),
    "c1": (["/solutions/3/index.html"], "c2"),
    "c2": ([], "c2"),
}


def solr_handler(request: httpx.Request) -> httpx.Response:
    assert request.url.path == "/solr/portal-protected/query"
    p = request.url.params
    if p.get("stats") == "true":
        return httpx.Response(200, json={"stats": {"stats_fields": {"timestamp": {"max": "2026-12-16T21:04:53Z"}}}})
    assert p["q"] == "documentKind:solution" and p["sort"] == "resourceName asc"
    ids, nxt = PAGES[p["cursorMark"]]
    docs = [
        {"resourceName": i, "documentKind": "solution", "title": "T", "lastModifiedDate": "2026-01-01T00:00:00Z"}
        for i in ids
    ]
    return httpx.Response(200, json={"response": {"docs": docs}, "nextCursorMark": nxt})


def client():
    return httpx.Client(transport=httpx.MockTransport(solr_handler))


def test_enumerate_follows_cursor_until_it_repeats():
    docs = list(enumerate_docs(client(), "http://h/solr", "portal-protected", "solution", rows=2))
    assert [d.path for d in docs] == ["/solutions/1/index.html", "/solutions/2/index.html", "/solutions/3/index.html"]
    assert docs[0].modified == "2026-01-01T00:00:00Z"


def test_index_date():
    assert index_date(client(), "http://h/solr/", "portal-protected") == "2026-12-16"


def test_http_error_is_loud():
    c = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500, text="boom")))
    try:
        list(enumerate_docs(c, "http://h/solr", "portal", "solution"))
    except RuntimeError as e:
        assert "HTTP 500" in str(e)
    else:
        raise AssertionError("no error")
