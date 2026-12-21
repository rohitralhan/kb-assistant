import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from review_cases import VERDICT, apply_verdicts

TOML = """# header
[[case]]
id = "a"
status = "draft"
[[case.turns]]
text = "q1"

[[case]]
id = "b"
status = "draft"

[[case]]
id = "c"
status = "draft"
"""


def test_apply_keep_drop_and_leave_others():
    out = apply_verdicts(TOML, {"a": "keep", "b": "drop", "c": "fix"})
    assert out.startswith('# header\n[[case]]\nid = "a"\nstatus = "verified"')
    assert 'id = "b"' not in out and 'id = "c"\nstatus = "draft"' in out
    assert 'text = "q1"' in out


def test_verdict_lines():
    text = "verdict [a]: keep\nverdict [b]: fix the facts\nverdict [c]: \n"
    assert {m["id"]: m["v"].strip() for m in VERDICT.finditer(text)} == {"a": "keep", "b": "fix the facts", "c": ""}
