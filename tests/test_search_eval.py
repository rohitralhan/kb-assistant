import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from search_eval import query_of, rank_of, summarize


def case(text, expect, screen=None):
    turn = {"text": text, "expect": expect}
    if screen is not None:
        turn["screen"] = screen
    return {"id": "c", "turns": [turn]}


def test_query_of():
    assert query_of(case("q", {"candidates_any": ["solutions/1"]})) == "q"
    assert query_of(case("look", {"candidates_any": ["1"]}, screen="err")) is None
    assert query_of(case("look", {"candidates_any": ["1"], "search_query": "sig"}, screen="err")) == "sig"
    assert query_of(case("q", {"match": ["none"]})) is None


def test_rank_and_summary():
    results = [{"doc_id": "solutions/9"}, {"url": "http://p/solutions/1/index.html"}]
    assert rank_of(["solutions/1"], results) == 2 and rank_of(["solutions/5"], results) is None
    s = summarize([{"case": "a", "rank": 2}, {"case": "b", "rank": None}, {"case": "c", "rank": 1}])
    assert s["hit"]["@1"] == [1, 3] and s["hit"]["@3"] == [2, 3] and s["mrr10"] == 0.5
