from kba.docs import Doc, Section, Version, doc_id_from_path, read_docs, write_docs


def test_doc_id_from_path():
    assert doc_id_from_path("/solutions/123/index.html") == "solutions/123"
    assert (
        doc_id_from_path("/documentation/en-us/x/1/html-single/b/index/index.html")
        == "documentation/en-us/x/1/html-single/b"
    )
    assert doc_id_from_path("/articles/9") == "articles/9"


def test_jsonl_round_trip(tmp_path):
    doc = Doc(
        doc_id="solutions/1",
        url="http://portal/solutions/1",
        kind="solution",
        title="T",
        products=["ExampleApp"],
        versions=[Version(major=4, minor=2, op="ge")],
        meta_source={"product": "tag", "version": "unknown"},
        updated="2026-01-01T00:00:00Z",
        kb_version="2026-12-16",
        access="subscriber",
        status="verified",
        taxonomy={"Tags": ["x"]},
        sections=[Section(sid="solutions/1#issue", type="issue", heading="Issue", path=["Issue"], text="t", code=[])],
    )
    path = tmp_path / "docs" / "solution.jsonl"
    assert write_docs(path, [doc, doc]) == 2
    assert list(read_docs(path)) == [doc, doc]


def test_parse_report_counts_only():
    from kba.parse.report import parse_report

    sec = Section(sid="a#issue", type="issue", heading="Issue", path=["Issue"], text="secret text", code=["x"])
    base = {
        "url": "u",
        "kind": "solution",
        "title": "T",
        "versions": [],
        "meta_source": {},
        "updated": "",
        "kb_version": "k",
        "access": "subscriber",
        "status": "verified",
        "taxonomy": {},
    }
    docs = [Doc(doc_id="a", products=["P"], sections=[sec], **base), Doc(doc_id="b", products=[], sections=[], **base)]
    r = parse_report(docs)
    assert r["docs"] == 2 and r["section_share"] == {"issue": "50.0%"}
    assert r["flags"]["product_tag"] == "1 (50.0%)" and r["flags"]["no_sections"] == "1 (50.0%)"
    assert "secret text" not in str(r)
