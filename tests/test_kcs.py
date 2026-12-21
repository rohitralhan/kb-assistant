from pathlib import Path

import pytest

from kba.parse.kcs import ParseError, parse_kcs
from kba.rhokp.solr import SolrDoc

FIX = Path(__file__).parent / "fixtures"


def parse(name, kind, path):
    rec = SolrDoc(path=path, kind=kind, title="Solr title", modified="2026-11-02T10:00:00Z")
    return parse_kcs((FIX / name).read_text(), rec, "2026-12-16", "http://portal/")


def test_solution_sections_metadata_and_code():
    d = parse("kcs_solution.html", "solution", "/solutions/42/index.html")
    assert (d.doc_id, d.url, d.kind, d.status) == ("solutions/42", "http://portal/solutions/42", "solution", "verified")
    assert d.title.startswith("ExampleApp sync fails")
    assert [(s.type, s.heading) for s in d.sections] == [
        ("environment", "Environment"),
        ("issue", "Issue"),
        ("resolution", "Resolution"),
        ("root_cause", "Root Cause"),
        ("resolution", "Workaround"),
        ("body", "Notes"),
    ]
    assert d.products == ["ExampleApp Platform"] and d.meta_source == {"product": "tag", "version": "unknown"}
    assert d.taxonomy["Tags"] == ["exampleapp_4", "sync"]
    env, issue, res, cause, work, notes = d.sections
    assert work.text.endswith("#### Other option\n\nLoose text after a break: use a second account.")
    assert notes.text == "Loose text right after a heading."
    assert "Updated" not in env.text
    assert env.text == "- ExampleApp Platform\n\n  - 4\n\n  - 5"
    assert issue.code == ["exampletool: permission denied (code 13)"]
    assert res.sid == "solutions/42#resolution" and "not included" not in res.text
    assert "### Option A" in res.text and "1. Grant access:" in res.text and "2. Retry the sync." in res.text
    assert res.code == ["$ exampletool grant --user <name>"]
    assert cause.text == "The service account lacks the `sync` role."
    assert all("publication program" not in s.text for s in d.sections)


def test_article_intro_toc_skipped_and_body_sections():
    d = parse("kcs_article.html", "article", "/articles/7/index.html")
    assert [(s.type, s.heading, s.sid) for s in d.sections] == [
        ("body", "ExampleApp support policy", "articles/7#s0"),
        ("body", "Overview", "articles/7#overview"),
        ("body", "Policies", "articles/7#s3"),
    ]
    assert d.sections[1].text == "ExampleApp 3 is supported on two nodes.\n\n### Details\n\nMore text."
    assert d.products == [] and d.meta_source["product"] == "unknown" and d.status is None


def test_page_without_content_is_an_error():
    rec = SolrDoc(path="/solutions/1/index.html", kind="solution", title="t", modified="")
    with pytest.raises(ParseError, match="solutions/1"):
        parse_kcs("<html><body>error</body></html>", rec, "2026-12-16", "http://portal")
