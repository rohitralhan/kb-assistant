"""Retrieval-only eval: each case's first turn against POST /v1/search (docs/API_CONTRACT.md); the phase 3 gate.

Query: the turn's `search_query` (expect key; for screens, the error signature the screen parser should produce), else
the turn text; screen turns without `search_query` are skipped. Only cases with `candidates_any` count. No product or
version filters are sent: this measures retrieval without the planner's help (the stricter number).
Metrics: hit@1/3/5/10 (an expected document in the top k), MRR@10, per case rank; baseline: per case hit@10.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
from run_eval import doc_key, has_any, load_cases, pct

KS = (1, 3, 5, 10)


def query_of(case: dict) -> str | None:
    """The search query for a case's first turn, or None when the case does not test retrieval."""
    turn = case["turns"][0]
    expect = turn.get("expect") or {}
    if not expect.get("candidates_any"):
        return None
    return expect.get("search_query") or (None if turn.get("screen") else turn["text"])


def rank_of(wanted: list[str], results: list[dict]) -> int | None:
    """1-based rank of the first result that is an expected document."""
    for i, r in enumerate(results, 1):
        if has_any(wanted, [doc_key(r.get("doc_id") or r.get("url", ""))]):
            return i
    return None


def summarize(rows: list[dict]) -> dict:
    """hit@k and MRR over the cases that ran."""
    n = len(rows)
    hits = {k: sum(1 for r in rows if r["rank"] and r["rank"] <= k) for k in KS}
    mrr = sum(1 / r["rank"] for r in rows if r["rank"]) / n if n else 0.0
    return {
        "cases": n,
        "hit": {f"@{k}": [hits[k], n] for k in KS},
        "mrr10": round(mrr, 3),
        "per_case": {r["case"]: r["rank"] for r in rows},
    }


def summary_text(s: dict, base: dict | None) -> str:
    lines = [f"retrieval cases   {s['cases']}"]
    for k, (ok, n) in s["hit"].items():
        b = f"   (baseline {pct(*base['hit'][k])})" if base and k in base.get("hit", {}) else ""
        lines.append(f"  hit{k:<4}        {pct(ok, n)}{b}")
    lines.append(f"  MRR@10          {s['mrr10']}" + (f"   (baseline {base['mrr10']})" if base else ""))
    if base:
        hit10 = lambda r: bool(r) and r <= 10
        worse = [
            c for c, r in s["per_case"].items() if c in base["per_case"] and hit10(base["per_case"][c]) and not hit10(r)
        ]
        better = [
            c for c, r in s["per_case"].items() if c in base["per_case"] and hit10(r) and not hit10(base["per_case"][c])
        ]
        lines += [f"lost from top 10  {', '.join(worse) or '-'}", f"new in top 10     {', '.join(better) or '-'}"]
    return "\n".join(lines)


def run_search_eval(args) -> int:
    """Run the retrieval eval; write eval/out/<time>/search_results.json; exit 1 below --min-pass (hit@10)."""
    cases = load_cases(
        Path(args.cases), args.split, set(filter(None, args.tags.split(","))), args.only, args.include_drafts
    )
    rows, skipped = [], []
    with httpx.Client(timeout=args.timeout) as client:
        for c in cases:
            if not (q := query_of(c)):
                skipped.append(c["id"])
                continue
            t0 = time.perf_counter()
            r = client.post(f"{args.url.rstrip('/')}/v1/search", json={"query": q, "k": 10})
            r.raise_for_status()
            results = r.json().get("results") or []
            rows.append(
                {
                    "case": c["id"],
                    "query": q,
                    "rank": rank_of(c["turns"][0]["expect"]["candidates_any"], results),
                    "top": [doc_key(x.get("doc_id") or x.get("url", "")) for x in results[:10]],
                    "wall_s": round(time.perf_counter() - t0, 2),
                }
            )
    s = summarize(rows)
    base_path = Path(args.baseline) if args.baseline else None
    base = json.loads(base_path.read_text())["summary"] if base_path and base_path.exists() else None
    out = Path(args.out) / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    meta = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "url": args.url, "split": args.split, "skipped": skipped}
    (out / "search_results.json").write_text(json.dumps({"meta": meta, "summary": s, "rows": rows}, indent=1))
    print(summary_text(s, base) + f"\nskipped (no retrieval check) {len(skipped)}\n\nwrote {out}/search_results.json")
    ok, n = s["hit"]["@10"]
    return 0 if n and ok / n >= args.min_pass else 1
