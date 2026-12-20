"""Draft golden cases from KB documents (normalized docs, docs/DESIGN.md section 2) with an LLM. The user verifies
every draft (status = "draft" -> "verified") before it counts in an eval.

For each sampled document: a realistic user question (and, for part of them, a screen with the document's exact
error text), the key facts of its resolution (for the judge), and optionally a near-miss question (the same symptom
with another version or setup) that must NOT get this document as an exact match (tests the selector).

Usage:
  uv run python eval/gen_cases.py --docs data/docs/solution.jsonl --n 20 --product "OpenShift" --near-miss 0.25
  options: --kind solution, --screen 0.4 (share of cases asked as a shared screen), --seed 7, --out FILE,
           --test-share 0.2 (share of cases put in the test split, fixed by doc id)
Environment: SMALL_LLM_BASE_URL, SMALL_LLM_API_KEY, SMALL_LLM_MODEL (SMALL_LLM_REASONING, default low).
Documents already used by a case in eval/cases are skipped.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
PROMPT = (HERE / "prompts" / "gen_case.md").read_text()
SECTION_ORDER = ("environment", "issue", "root_cause", "diagnostic", "resolution", "procedure", "prerequisites", "body")


def doc_id(d: dict) -> str:
    return d.get("doc_id") or re.sub(r"^https?://[^/]+/|(/index\.html)+$", "", d["url"]).strip("/")


def doc_text(d: dict, limit: int = 6000) -> str:
    parts = [f"Title: {d['title']}", f"Products: {', '.join(d.get('products', []))}",
             f"Versions: {', '.join(d.get('versions', []))}"]
    for kind in SECTION_ORDER:
        for s in d.get("sections", []):
            if s.get("type") == kind and s.get("text"):
                parts.append(f"{kind.replace('_', ' ').capitalize()}:\n{s['text']}")
    return "\n\n".join(parts)[:limit]


def used_sources() -> set[str]:
    out = set()
    for f in (HERE / "cases").glob("*.toml"):
        out |= set(re.findall(r'^source\s*=\s*"([^"]+)"', f.read_text(), re.M))
    return out


def toml_str(s: str) -> str:
    if "\n" in s and "'''" not in s:
        return "'''\n" + s.strip("\n") + "\n'''"
    return json.dumps(s, ensure_ascii=False)


def toml_list(xs: list[str]) -> str:
    return "[" + ", ".join(json.dumps(x, ensure_ascii=False) for x in xs) + "]"


def first_json(text: str) -> dict:
    i = text.find("{")
    if i < 0:
        raise ValueError("no JSON object")
    return json.JSONDecoder().raw_decode(text[i:])[0]


def ask(client: httpx.Client, text: str) -> dict:
    body = {"model": os.environ["SMALL_LLM_MODEL"], "temperature": 0, "seed": 123, "max_tokens": 2000,
            "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": text}]}
    if r := os.getenv("SMALL_LLM_REASONING", "low"):
        body["reasoning_effort"] = r
    url = os.environ["SMALL_LLM_BASE_URL"].rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {os.getenv('SMALL_LLM_API_KEY', 'none')}"}
    last = None
    for _ in range(2):
        try:
            r = client.post(url, json=body, headers=headers, timeout=120)
            r.raise_for_status()
            v = first_json(r.json()["choices"][0]["message"]["content"] or "")
            if v.get("question") and isinstance(v.get("facts"), list):
                return v
            last = ValueError(f"incomplete answer: {list(v)}")
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def case_toml(d: dict, v: dict, as_screen: bool, split: str, near: bool = False) -> str:
    did = doc_id(d)
    cid = "gen_" + re.sub(r"\W+", "_", did.split("/")[-1] or did)[-40:] + ("_near" if near else "")
    lines = ["[[case]]", f'id = "{cid}"', f'split = "{split}"', 'status = "draft"',
             f"tags = {toml_list(['generated', d.get('kind', 'doc')] + (['near-miss'] if near else []) + (['screen'] if as_screen else []))}",
             f'source = "{d["url"]}"', f'# title: {d["title"][:120]}', "", "[[case.turns]]"]
    if near:
        lines += [f"text = {toml_str(v['near_miss'])}", "[case.turns.expect]", 'match = ["partial", "none"]',
                  "# near miss: the same symptom, another version or setup; this document must not be an exact match"]
    else:
        if as_screen and v.get("screen"):
            lines += ['text = "Can you take a look?"', f"screen = {toml_str(v['screen'])}"]
        else:
            lines += [f"text = {toml_str(v['question'])}"]
        lines += ["[case.turns.expect]", f"candidates_any = {toml_list([did])}", f"selected_any = {toml_list([did])}",
                  'match = ["exact"]', f"cited_any = {toml_list([did])}", f"facts = {toml_list(v['facts'][:5])}"]
        if v.get("product"):
            lines.append(f"product = {json.dumps(v['product'])}")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--docs", required=True, help="normalized docs JSONL")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--kind", default="solution")
    ap.add_argument("--product", default="")
    ap.add_argument("--screen", type=float, default=0.4)
    ap.add_argument("--near-miss", type=float, default=0.25)
    ap.add_argument("--test-share", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(HERE / "cases" / f"drafts_{time.strftime('%Y%m%d_%H%M')}.toml"))
    args = ap.parse_args()

    rng, used = random.Random(args.seed), used_sources()
    docs = [json.loads(line) for line in open(args.docs) if line.strip()]
    docs = [d for d in docs if d.get("kind") == args.kind and d["url"] not in used
            and (not args.product or any(args.product.lower() in p.lower() for p in d.get("products", [])))
            and any(s.get("type") in ("resolution", "procedure", "body") for s in d.get("sections", []))]
    rng.shuffle(docs)
    out, made = [f"# Drafted by gen_cases.py on {time.strftime('%Y-%m-%d %H:%M')}: verify each case, then set status = \"verified\".\n"], 0
    with httpx.Client() as client:
        for d in docs:
            if made >= args.n:
                break
            try:
                v = ask(client, doc_text(d))
            except Exception as e:  # noqa: BLE001
                print(f"skip {d['url']}: {type(e).__name__} {str(e)[:80]}", file=sys.stderr)
                continue
            h = int(hashlib.sha1(doc_id(d).encode()).hexdigest(), 16) % 1000 / 1000
            split = "test" if h < args.test_share else "dev"
            out.append(case_toml(d, v, rng.random() < args.screen, split))
            if v.get("near_miss") and rng.random() < args.near_miss:
                out.append(case_toml(d, v, False, split, near=True))
            made += 1
            print(f"{made:3}/{args.n} {doc_id(d)}  {v['question'][:70]}")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(out))
    print(f"\nwrote {made} draft case(s) to {args.out}")


if __name__ == "__main__":
    main()
