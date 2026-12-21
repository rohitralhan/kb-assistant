from kba.cli import read_manifest, write_manifest
from kba.rhokp.solr import SolrDoc


def test_manifest_round_trip(tmp_path):
    docs = [SolrDoc(path="/solutions/1/index.html", kind="solution", title="T", modified="2026-01-01T00:00:00Z")]
    p = tmp_path / "manifest" / "solution.jsonl"
    write_manifest(p, "2026-12-16", docs)
    assert read_manifest(p) == ("2026-12-16", docs)
