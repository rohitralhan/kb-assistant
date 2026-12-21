import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from gen_cases import doc_filter_text, plain, shared_phrase, version_text


def test_shared_phrase_finds_a_four_word_run():
    doc = "The ExampleApp sync fails when the service account lacks the sync role."
    assert shared_phrase("Why does it say the service account lacks access?", doc) == "the service account lacks"
    assert shared_phrase("My nightly copy job stopped working after we changed users.", doc) == ""


def test_version_text():
    assert version_text({"major": 4, "minor": 2, "op": "ge"}) == "4.2+"
    assert version_text({"major": 9, "minor": None, "op": "eq"}) == "9.x"


def test_doc_filter_text_uses_title_environment_and_tags():
    d = {
        "title": "T",
        "taxonomy": {"Tags": ["containers"]},
        "sections": [{"type": "environment", "text": "ExampleApp 4 with exampletool"}, {"type": "issue", "text": "no"}],
    }
    assert doc_filter_text(d) == "T\nExampleApp 4 with exampletool\ncontainers"


def test_plain_replaces_non_breaking_characters_everywhere():
    v = {"product": "Red\u00a0Hat", "facts": ["read\u2011only", "a\u202fb"], "n": 1}
    assert plain(v) == {"product": "Red Hat", "facts": ["read-only", "a b"], "n": 1}
