"""Review draft golden cases with the user: write a review file, then apply the verdicts to the case files.

  uv run python eval/review_cases.py make  [--out data/review/golden.md]   # draft cases, batches of 10
  uv run python eval/review_cases.py apply [--file data/review/golden.md]  # keep -> verified, drop -> removed

In the review file, set each `verdict:` line to `keep`, `drop`, or `fix <what to change>` (fix: the case stays a draft
and the note is printed). The file holds KB-derived text, so it lives under data/ (git-ignored).
"""

from __future__ import annotations

import argparse
import itertools
import re
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CASES = HERE / "cases"
VERDICT = re.compile(r"^verdict \[(?P<id>\w+)\]:[ \t]*(?P<v>.*)$", re.MULTILINE)


def drafts() -> list[dict]:
    """Draft cases with their file name, in file order."""
    out = []
    for f in sorted(CASES.glob("*.toml")):
        if not f.name.startswith("_"):
            out += [
                c | {"_file": f.name}
                for c in tomllib.loads(f.read_text()).get("case", [])
                if c.get("status") == "draft"
            ]
    return out


def case_md(c: dict) -> str:
    """One case as markdown: source, split, tags, every turn with its expectations."""
    lines = [
        f"### {c['id']}  ({c['split']}, {c['_file']})",
        f"source: {c.get('source', '-')}  tags: {', '.join(c.get('tags', []))}",
    ]
    for i, t in enumerate(c["turns"], 1):
        lines.append(f"- turn {i}: {t['text']}")
        if t.get("screen"):
            lines.append("  screen:\n  ```\n  " + t["screen"].strip("\n").replace("\n", "\n  ") + "\n  ```")
        for k, v in (t.get("expect") or {}).items():
            lines.append(f"  - {k}: {v}")
    return "\n".join(lines) + f"\n\nverdict [{c['id']}]: \n"


def make(out: Path) -> None:
    cases = drafts()
    parts = [
        "# Golden set review",
        "Set each verdict to keep, drop, or fix <what to change>. Check the question against",
        "the source document: is it what a customer would ask, and are the facts right and complete?\n",
    ]
    for b in range(0, len(cases), 10):
        parts.append(f"## Batch {b // 10 + 1}\n")
        parts += [case_md(c) for c in cases[b : b + 10]]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(parts))
    print(f"wrote {len(cases)} draft cases in {(len(cases) + 9) // 10} batches to {out}")


def case_blocks(text: str) -> list[tuple[int, int, str]]:
    """(start, end, id) of each [[case]] block in a TOML file (a block runs to the next [[case]] or the end)."""
    starts = [m.start() for m in re.finditer(r"^\[\[case\]\]\s*$", text, re.MULTILINE)] + [len(text)]
    out = []
    for s, e in itertools.pairwise(starts):
        m = re.search(r'^id\s*=\s*"(\w+)"', text[s:e], re.MULTILINE)
        out.append((s, e, m.group(1) if m else ""))
    return out


def apply_verdicts(text: str, verdicts: dict[str, str]) -> str:
    """keep: status -> verified; drop: block removed; anything else: unchanged."""
    for s, e, cid in reversed(case_blocks(text)):
        v = verdicts.get(cid, "")
        if v == "drop":
            text = text[:s] + text[e:]
        elif v == "keep":
            block = re.sub(r'^status\s*=\s*"draft"', 'status = "verified"', text[s:e], count=1, flags=re.MULTILINE)
            text = text[:s] + block + text[e:]
    return text


def apply(review: Path) -> None:
    verdicts = {m["id"]: m["v"].strip() for m in VERDICT.finditer(review.read_text())}
    decided = {k: v.split()[0].lower() for k, v in verdicts.items() if v}
    for f in sorted(CASES.glob("*.toml")):
        text = f.read_text()
        new = apply_verdicts(text, decided)
        if new != text:
            f.write_text(new)
    fixes = {k: v for k, v in verdicts.items() if v and v.split()[0].lower() == "fix"}
    counts = {w: sum(v == w for v in decided.values()) for w in ("keep", "drop", "fix")}
    print(f"applied: {counts}; undecided {sum(1 for v in verdicts.values() if not v)}")
    for k, v in fixes.items():
        print(f"  FIX {k}: {v[3:].strip()}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["make", "apply"])
    ap.add_argument("--out", "--file", dest="path", default=str(ROOT / "data" / "review" / "golden.md"))
    args = ap.parse_args()
    make(Path(args.path)) if args.cmd == "make" else apply(Path(args.path))


if __name__ == "__main__":
    sys.exit(main())
