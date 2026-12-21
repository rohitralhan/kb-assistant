"""Draft golden cases from KB documents (normalized docs, docs/DESIGN.md section 2) with an LLM. The user verifies
every draft (status = "draft" -> "verified") before it counts in an eval.

For each sampled document: a realistic user question (and, for part of them, a screen with the document's exact
error text), the key facts of its resolution (for the judge), and optionally a near-miss question (the same symptom
with another version or setup) that must NOT get this document as an exact match (tests the selector).

Against circularity (D28), a share of the text questions (--customer) is the customer's own description of the
problem; a code check finds any run of 4 words it shares with the document, the model rewrites it once, and if it
still shares one the case keeps the document-wording question (not tagged customer-voice).

Usage:
  uv run python eval/gen_cases.py --docs data/docs/solution.jsonl --n 20 --product "OpenShift" --near-miss 0.25
  options: --kind solution, --product REGEX (on product tags), --text REGEX (on title, Environment, tags),
           --screen 0.3 (share asked as a shared screen), --customer 0.8 (share of text questions in customer voice),
           --seed 7, --out FILE, --test-share 0.3 (share put in the test split, fixed by doc id)
Settings (kba.settings): SMALL_LLM_BASE_URL, SMALL_LLM_API_KEY, SMALL_LLM_MODEL, SMALL_LLM_REASONING.
Documents already used by a case in eval/cases are skipped.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

import httpx

from kba.settings import get_settings

HERE = Path(__file__).resolve().parent
PROMPT = (HERE / "prompts" / "gen_case.md").read_text()
REWRITE_PROMPT = (HERE / "prompts" / "gen_case_rewrite.md").read_text()
SECTION_ORDER = ("environment", "issue", "root_cause", "diagnostic", "resolution", "procedure", "prerequisites", "body")


def doc_id(d: dict) -> str:
    return d.get("doc_id") or re.sub(r"^https?://[^/]+/|(/index\.html)+$", "", d["url"]).strip("/")


def version_text(v: dict) -> str:
    """A D25 version object as text: {major: 4, minor: 2, op: "ge"} -> "4.2+"."""
    return (
        f"{v['major']}"
        + (f".{v['minor']}" if v.get("minor") is not None else ".x")
        + ("+" if v.get("op") == "ge" else "")
    )


def doc_text(d: dict, limit: int = 6000) -> str:
    parts = [
        f"Title: {d['title']}",
        f"Products: {', '.join(d.get('products', []))}",
        f"Versions: {', '.join(version_text(v) for v in d.get('versions', [])) or 'unknown'}",
    ]
    for kind in SECTION_ORDER:
        for s in d.get("sections", []):
            if s.get("type") == kind and s.get("text"):
                parts.append(f"{kind.replace('_', ' ').capitalize()}:\n{s['text']}")
    return "\n\n".join(parts)[:limit]


# Model output often has non-breaking spaces and hyphens; they break exact matching (product, commands, phrases).
PLAIN = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2007": " ", "\u2011": "-"})


def plain(value):
    """The value with non-breaking spaces and hyphens replaced, in every string of nested lists and dicts."""
    if isinstance(value, str):
        return value.translate(PLAIN)
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    return value


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def shared_phrase(question: str, text: str, n: int = 4) -> str:
    """The first run of n words the question repeats from the text, or "" (the anti-circularity check, D28)."""
    q, t = words(question), " " + " ".join(words(text)) + " "
    return next((" ".join(q[i : i + n]) for i in range(len(q) - n + 1) if f" {' '.join(q[i : i + n])} " in t), "")


def doc_filter_text(d: dict) -> str:
    """Title, Environment section and taxonomy tags: what --text matches."""
    env = " ".join(s["text"] for s in d.get("sections", []) if s.get("type") == "environment")
    tags = " ".join(v for vs in (d.get("taxonomy") or {}).values() for v in vs)
    return f"{d['title']}\n{env}\n{tags}"


def customer_voice(client: httpx.Client, v: dict, text: str, usage: dict) -> bool:
    """Make v["customer_question"] free of document wording, with one rewrite round; False if it still is not."""
    q = v.get("customer_question") or ""
    if q and (phrase := shared_phrase(q, text)):
        req = json.dumps({"question": q, "repeated_phrase": phrase}, ensure_ascii=False)
        try:
            q = ask(client, req, usage, REWRITE_PROMPT, ("customer_question",))["customer_question"]
        except Exception as e:  # noqa: BLE001  (the case falls back to the document-wording question)
            print(f"  rewrite failed: {type(e).__name__}", file=sys.stderr)
            return False
        v["customer_question"] = q
    return bool(q) and not shared_phrase(q, text)


def used_sources() -> set[str]:
    out = set()
    for f in (HERE / "cases").glob("*.toml"):
        out |= set(re.findall(r'^source\s*=\s*"([^"]+)"', f.read_text(), re.MULTILINE))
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


def ask(client: httpx.Client, text: str, usage: dict, prompt: str = PROMPT, required: tuple = ("question",)) -> dict:
    s = get_settings()
    body = {
        "model": s.small_llm_model,
        "temperature": 0,
        "seed": 123,
        "max_tokens": 2000,
        "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
    }
    if s.small_llm_reasoning:
        body["reasoning_effort"] = s.small_llm_reasoning
    url = s.small_llm_base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {s.small_llm_api_key.get_secret_value() or 'none'}"}
    last = None
    for _ in range(2):
        try:
            r = client.post(url, json=body, headers=headers, timeout=120)
            r.raise_for_status()
            data = r.json()
            for k in ("prompt_tokens", "completion_tokens"):
                usage[k] = usage.get(k, 0) + data.get("usage", {}).get(k, 0)
            v = plain(first_json(data["choices"][0]["message"]["content"] or ""))
            if all(v.get(k) for k in required) and (prompt != PROMPT or isinstance(v.get("facts"), list)):
                return v
            last = ValueError(f"incomplete answer: {list(v)}")
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def case_toml(d: dict, v: dict, as_screen: bool, split: str, near: bool = False, customer: bool = False) -> str:
    did = doc_id(d)
    cid = "gen_" + re.sub(r"\W+", "_", did.split("/")[-1] or did)[-40:] + ("_near" if near else "")
    lines = [
        "[[case]]",
        f'id = "{cid}"',
        f'split = "{split}"',
        'status = "draft"',
        f"tags = {toml_list(['generated', d.get('kind', 'doc')] + (['near-miss'] if near else []) + (['screen'] if as_screen else []) + (['customer-voice'] if customer else []))}",
        f'source = "{d["url"]}"',
        f"# title: {d['title'][:120]}",
        "",
        "[[case.turns]]",
    ]
    if near:
        lines += [
            f"text = {toml_str(v['near_miss'])}",
            "[case.turns.expect]",
            'match = ["partial", "none"]',
            "# near miss: the same symptom, another version or setup; this document must not be an exact match",
        ]
    else:
        if as_screen and v.get("screen"):
            lines += ['text = "Can you take a look?"', f"screen = {toml_str(v['screen'])}"]
        else:
            lines += [f"text = {toml_str(v['customer_question'] if customer else v['question'])}"]
        lines += [
            "[case.turns.expect]",
            f"candidates_any = {toml_list([did])}",
            f"selected_any = {toml_list([did])}",
            'match = ["exact"]',
            f"cited_any = {toml_list([did])}",
            f"facts = {toml_list(v['facts'][:5])}",
        ]
        if v.get("product"):
            lines.append(f"product = {json.dumps(v['product'])}")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--docs", required=True, help="normalized docs JSONL")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--kind", default="solution")
    ap.add_argument("--product", default="")
    ap.add_argument("--text", default="")
    ap.add_argument("--screen", type=float, default=0.3)
    ap.add_argument("--customer", type=float, default=0.8)
    ap.add_argument("--near-miss", type=float, default=0.25)
    ap.add_argument("--test-share", type=float, default=0.3)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(HERE / "cases" / f"drafts_{time.strftime('%Y%m%d_%H%M')}.toml"))
    args = ap.parse_args()

    rng, used = random.Random(args.seed), used_sources()
    with Path(args.docs).open() as f:  # not splitlines(): it also splits on U+2028 inside JSON strings
        docs = [json.loads(line) for line in f if line.strip()]
    docs = [
        d
        for d in docs
        if d.get("kind") == args.kind
        and d["url"] not in used
        and (not args.product or any(re.search(args.product, p, re.IGNORECASE) for p in d.get("products", [])))
        and (not args.text or re.search(args.text, doc_filter_text(d), re.IGNORECASE))
        and any(s.get("type") in ("resolution", "procedure", "body") for s in d.get("sections", []))
    ]
    rng.shuffle(docs)
    out, made = (
        [
            f'# Drafted by gen_cases.py on {time.strftime("%Y-%m-%d %H:%M")}: verify each case, then set status = "verified".\n'
        ],
        0,
    )
    usage, customer_n = {}, 0
    with httpx.Client() as client:
        for d in docs:
            if made >= args.n:
                break
            try:
                v = ask(client, doc_text(d), usage)
            except Exception as e:  # noqa: BLE001
                print(f"skip {d['url']}: {type(e).__name__} {str(e)[:80]}", file=sys.stderr)
                continue
            h = int(hashlib.sha1(doc_id(d).encode()).hexdigest(), 16) % 1000 / 1000
            split = "test" if h < args.test_share else "dev"
            as_screen = rng.random() < args.screen and bool(v.get("screen"))
            customer = not as_screen and rng.random() < args.customer and customer_voice(client, v, doc_text(d), usage)
            customer_n += customer
            out.append(case_toml(d, v, as_screen, split, customer=customer))
            if v.get("near_miss") and rng.random() < args.near_miss:
                out.append(case_toml(d, v, False, split, near=True))
            made += 1
            print(f"{made:3}/{args.n} {doc_id(d)}  {v['question'][:70]}")
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(out))
    print(f"\nwrote {made} draft case(s) to {args.out}; customer-voice {customer_n}/{made}; tokens {usage}")


if __name__ == "__main__":
    main()
