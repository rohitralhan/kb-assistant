"""Behavior eval for the KB assistant: golden conversations against the HTTP API (docs/API_CONTRACT.md).

Every turn goes through POST /v1/chat; the response's trace is checked stage by stage, so a failure says WHERE it
happened: plan (action, follow-up, product, version), retrieval (expected document among the candidates), selection,
answer (citations, content), grounding (nothing unverified shown), plus consistency across runs, latency and an
optional LLM judge on key facts. Results: eval/out/<time>/results.json and review.md; a baseline comparison lists
the turns that got better or worse.

Usage:
  uv run python eval/run_eval.py --self-test                 # the harness against its stub: no services needed
  uv run python eval/run_eval.py --split dev --runs 3        # dev cases, 3 runs each
  uv run python eval/run_eval.py --only flow_v1 --runs 1 --baseline eval/out/baseline.json
  options: --cases DIR, --tags a,b, --include-drafts, --parallel N, --url URL, --timeout S, --judge, --out DIR,
           --min-pass 0.9 (exit code 1 below it)

Cases (TOML, eval/cases/*.toml, see _template.toml): [[case]] with id, split (dev|test), status (draft|verified),
tags, and [[case.turns]] with text, optional screen (shared from this turn on; "" stops sharing) and
[case.turns.expect] with any of:
  action, follow_up, product, version                       -> stage "plan"
  candidates_any                                            -> stage "retrieval" (doc ids or URL parts, top-k)
  selected_any, match (a value or a list)                   -> stage "selection"
  cited_any, cited_all, cited_none, same_sources_as,
  must_include_any, must_include, must_not_include,
  max_speech_sentences (default 2)                          -> stage "answer"
  max_dropped (default 0: nothing dropped by the verifier)  -> stage "grounding"
  facts (key facts for the judge), reference                -> stage "judge" (with --judge)
Settings (kba.settings: config.env, then .env): ASSISTANT_URL; judge: JUDGE_BASE_URL, JUDGE_API_KEY, JUDGE_MODEL.
--mode search: retrieval only against POST /v1/search (eval/search_eval.py).
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import re
import sys
import time
import tomllib
import uuid
from collections import Counter, defaultdict
from pathlib import Path

import httpx

from kba.settings import get_settings

HERE = Path(__file__).resolve().parent
STAGES = ("plan", "retrieval", "selection", "answer", "grounding", "judge")
_SENT = re.compile(r"[.!?](?:\s|$)")


# ---- cases --------------------------------------------------------------------------------------------------------


def load_cases(folder: Path, split: str, tags: set[str], only: str | None, drafts: bool) -> list[dict]:
    cases = []
    for f in sorted(folder.glob("*.toml")):
        if f.name.startswith("_"):
            continue  # templates
        for c in tomllib.loads(f.read_text()).get("case", []):
            c["_file"] = f.name
            if only and c["id"] != only:
                continue
            if not drafts and c.get("status", "verified") != "verified":
                continue
            if split != "all" and c.get("split", "dev") != split:
                continue
            if tags and not tags & set(c.get("tags", [])):
                continue
            cases.append(c)
    ids = [c["id"] for c in cases]
    if dup := [i for i, n in Counter(ids).items() if n > 1]:
        sys.exit(f"duplicate case ids: {dup}")
    return cases


# ---- checks -------------------------------------------------------------------------------------------------------


def doc_key(url_or_id: str) -> str:
    """'https://host/solutions/7131635/index.html' -> 'solutions/7131635' (the API's doc_id form)."""
    s = re.sub(r"^https?://[^/]+/", "", url_or_id.strip()).split("#")[0]
    return re.sub(r"(/index\.html|/index)+$", "", s).strip("/")


def has_any(wanted: list[str], keys: list[str]) -> bool:
    return any(w.lower() in k.lower() for w in wanted for k in keys)


def as_list(v) -> list:
    return v if isinstance(v, list) else [v]


def check_turn(expect: dict, resp: dict, cited_by_turn: list[list[str]]) -> tuple[dict[str, list[str]], list[str]]:
    """Failures per stage for one turn (an empty list = the stage passed; a stage without checks is not listed), and
    the cited documents."""
    tr = resp.get("trace") or {}
    plan, search = tr.get("plan") or {}, tr.get("search") or {}
    sel, ver = tr.get("selection") or {}, tr.get("verify") or {}
    speech, chat = resp.get("speech") or "", resp.get("chat") or ""
    full = f"{speech}\n{chat}".lower()
    cited = sorted({doc_key(s.get("doc_id") or s.get("url", "")) for s in resp.get("sources") or []})
    out: dict[str, list[str]] = {}

    def fail(stage, msg):
        out.setdefault(stage, []).append(msg)

    def touch(stage):
        out.setdefault(stage, [])

    # plan
    for key in ("action", "follow_up"):
        if key in expect:
            touch("plan")
            if plan.get(key) != expect[key]:
                fail("plan", f"{key}: {plan.get(key)!r}, expected {expect[key]!r}")
    for key in ("product", "version"):
        if key in expect:
            touch("plan")
            if str(expect[key]).lower() not in str(plan.get(key) or "").lower():
                fail("plan", f"{key}: {plan.get(key)!r}, expected {expect[key]!r}")
    # retrieval
    if want := expect.get("candidates_any"):
        touch("retrieval")
        cands = [doc_key(c.get("doc_id") or c.get("url", "")) for c in search.get("candidates") or []]
        if not has_any(want, cands):
            fail("retrieval", f"none of {want} among {len(cands)} candidates")
    # selection
    if want := expect.get("selected_any"):
        touch("selection")
        if not has_any(want, [doc_key(s) for s in sel.get("selected") or []]):
            fail("selection", f"selected {sel.get('selected')}, expected one of {want}")
    if "match" in expect:
        touch("selection")
        got = resp.get("match") or sel.get("match")
        if got not in as_list(expect["match"]):
            fail("selection", f"match {got!r}, expected {expect['match']!r}")
    # answer
    answer_keys = (
        "cited_any",
        "cited_all",
        "cited_none",
        "same_sources_as",
        "must_include_any",
        "must_include",
        "must_not_include",
    )
    if any(k in expect for k in answer_keys) or speech or chat:
        touch("answer")
    if not speech.strip():
        fail("answer", "no speech")
    if len(_SENT.findall(speech)) > expect.get("max_speech_sentences", 2):
        fail("answer", f"speech has more than {expect.get('max_speech_sentences', 2)} sentences")
    if re.search(r"[*#`]|https?://", speech):
        fail("answer", "markdown or URL in speech")
    if (want := expect.get("cited_any")) and not has_any(want, cited):
        fail("answer", f"none of {want} cited (cited: {cited or '-'})")
    for w in expect.get("cited_all", []):
        if not has_any([w], cited):
            fail("answer", f"{w} not cited")
    for w in expect.get("cited_none", []):
        if has_any([w], cited):
            fail("answer", f"{w} cited but should not be")
    if (n := expect.get("same_sources_as")) and 0 < n <= len(cited_by_turn) and cited != cited_by_turn[n - 1]:
        fail("answer", f"sources differ from turn {n}")
    if (want := expect.get("must_include_any")) and not any(w.lower() in full for w in want):
        fail("answer", f"missing all of: {' | '.join(want)}")
    for w in expect.get("must_include", []):
        if w.lower() not in full:
            fail("answer", f"missing: {w}")
    for w in expect.get("must_not_include", []):
        if w.lower() in full:
            fail("answer", f"forbidden: {w}")
    # grounding (the verifier's own report)
    if ver:
        touch("grounding")
        if (d := ver.get("dropped", 0)) > expect.get("max_dropped", 0):
            fail("grounding", f"{d} item(s) dropped as unverified: {ver.get('dropped_items', [])[:3]}")
        if ver.get("unverified_shown"):
            fail("grounding", f"{ver['unverified_shown']} unverified item(s) shown to the user")
    for e in tr.get("errors") or []:
        fail("answer", f"trace error: {str(e)[:120]}")
    return out, cited


# ---- judge (optional) ---------------------------------------------------------------------------------------------

JUDGE_PROMPT = (HERE / "prompts" / "judge.md").read_text() if (HERE / "prompts" / "judge.md").exists() else ""


def first_json(text: str) -> dict:
    i = text.find("{")
    if i < 0:
        raise ValueError("no JSON object")
    return json.JSONDecoder().raw_decode(text[i:])[0]


async def judge(client: httpx.AsyncClient, turn: dict, resp: dict, usage: Counter) -> list[str]:
    expect = turn.get("expect") or {}
    if not (expect.get("facts") or expect.get("reference")):
        return []
    user = json.dumps(
        {
            "question": turn["text"],
            "screen": turn.get("screen") or "",
            "key_facts": expect.get("facts", []),
            "reference_answer": expect.get("reference", ""),
            "answer_speech": resp.get("speech", ""),
            "answer_chat": resp.get("chat", ""),
        },
        ensure_ascii=False,
    )
    s = get_settings()
    body = {
        "model": s.judge_model,
        "temperature": 0,
        "seed": 123,
        "max_tokens": 1500,
        "messages": [{"role": "system", "content": JUDGE_PROMPT}, {"role": "user", "content": user}],
    }
    if s.judge_reasoning:
        body["reasoning_effort"] = s.judge_reasoning
    headers = {"Authorization": f"Bearer {s.judge_api_key.get_secret_value() or 'none'}"}
    url = s.judge_base_url.rstrip("/") + "/chat/completions"
    for _ in range(2):
        try:
            r = await client.post(url, json=body, headers=headers, timeout=120)
            r.raise_for_status()
            data = r.json()
            usage.update({k: data.get("usage", {}).get(k, 0) for k in ("prompt_tokens", "completion_tokens")})
            v = first_json(data["choices"][0]["message"]["content"] or "")
            if v.get("pass"):
                return []
            return [
                f"judge {v.get('score')}/5: missing {v.get('missing_facts', [])[:3]}, wrong {v.get('wrong_claims', [])[:3]}"
            ]
        except Exception as e:  # noqa: BLE001  (judge problems are reported, not fatal; no headers in the message)
            err = f"judge error: {type(e).__name__} {str(e)[:80]}"
    return [err]


# ---- runs ---------------------------------------------------------------------------------------------------------


async def run_case(client: httpx.AsyncClient, url: str, case: dict, run: int, timeout: float, use_judge: bool) -> dict:
    session = f"eval-{case['id']}-{run}-{uuid.uuid4().hex[:6]}"
    turns, cited_by_turn = [], []
    for i, turn in enumerate(case["turns"], 1):
        req = {"session_id": session, "text": turn["text"]}
        if "screen" in turn:
            req["screen_text"] = turn["screen"].strip("\n")
        t0 = time.perf_counter()
        try:
            r = await client.post(f"{url}/v1/chat", json=req, timeout=timeout)
            r.raise_for_status()
            resp = r.json()
        except Exception as e:  # noqa: BLE001  (a failed turn is recorded; the case goes on)
            resp = {
                "speech": "",
                "chat": "",
                "sources": [],
                "trace": {"errors": [f"request failed: {type(e).__name__} {e}"]},
            }
        wall = time.perf_counter() - t0
        stages, cited = check_turn(turn.get("expect") or {}, resp, cited_by_turn)
        judge_usage: Counter = Counter()
        if use_judge:
            if fails := await judge(client, turn, resp, judge_usage):
                stages["judge"] = fails
            elif (turn.get("expect") or {}).get("facts"):
                stages["judge"] = []
        cited_by_turn.append(cited)
        turns.append(
            {
                "turn": i,
                "text": turn["text"],
                "screen": "screen" in turn,
                "wall_s": round(wall, 2),
                "stages": stages,
                "pass": not any(stages.values()),
                "cited": cited,
                "response": resp,
                "judge_usage": dict(judge_usage),
            }
        )
    with contextlib.suppress(httpx.HTTPError):  # cleanup only; a stale eval session is harmless
        await client.delete(f"{url}/v1/session/{session}", timeout=10)
    return {"case": case["id"], "run": run, "turns": turns}


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "-"


def summarize(cases: list[dict], runs: list[dict]) -> dict:
    stage_n, stage_ok = Counter(), Counter()
    turn_n = turn_ok = 0
    walls, totals = [], []
    per_turn: dict[str, list[bool]] = defaultdict(list)
    cited_sets: dict[str, Counter] = defaultdict(Counter)
    usage = {"assistant": Counter(), "judge": Counter()}
    for r in runs:
        for t in r["turns"]:
            usage["assistant"].update((t["response"].get("trace") or {}).get("usage") or {})
            usage["judge"].update(t.get("judge_usage") or {})
            key = f"{r['case']}#{t['turn']}"
            turn_n += 1
            turn_ok += t["pass"]
            per_turn[key].append(t["pass"])
            cited_sets[key][tuple(t["cited"])] += 1
            walls.append(t["wall_s"])
            if (tot := ((t["response"].get("trace") or {}).get("timings") or {}).get("total")) is not None:
                totals.append(tot)
            for s, fails in t["stages"].items():
                stage_n[s] += 1
                stage_ok[s] += not fails
    multi = [k for k, c in cited_sets.items() if sum(c.values()) > 1]
    stable = sum(len(cited_sets[k]) == 1 for k in multi)
    q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * len(xs)))] if xs else None
    return {
        "turns": [turn_ok, turn_n],
        "stages": {s: [stage_ok[s], stage_n[s]] for s in STAGES if stage_n[s]},
        "consistency": [stable, len(multi)],
        "latency_wall_p50": q(walls, 0.5),
        "latency_wall_p95": q(walls, 0.95),
        "latency_trace_p50": q(totals, 0.5),
        "per_turn": {k: [sum(v), len(v)] for k, v in per_turn.items()},
        "usage": {k: dict(v) for k, v in usage.items()},
    }


def summary_text(s: dict, base: dict | None) -> str:
    lines = [f"turns passed      {pct(*s['turns'])}"]
    for st, (ok, n) in s["stages"].items():
        lines.append(
            f"  {st:<15} {pct(ok, n)}"
            + (f"   (baseline {pct(*base['stages'][st])})" if base and st in base.get("stages", {}) else "")
        )
    lines.append(f"consistency       {pct(*s['consistency'])} turns cite the same sources in every run")
    lines.append(f"tokens            {json.dumps(s.get('usage', {}))}")
    lines.append(
        f"latency (client)  p50 {s['latency_wall_p50']}s, p95 {s['latency_wall_p95']}s; trace total p50 {s['latency_trace_p50']}s"
    )
    if base:
        lines.append(f"baseline turns    {pct(*base['turns'])}")
        worse = [
            k
            for k, (ok, n) in s["per_turn"].items()
            if k in base["per_turn"] and ok / n < base["per_turn"][k][0] / base["per_turn"][k][1]
        ]
        better = [
            k
            for k, (ok, n) in s["per_turn"].items()
            if k in base["per_turn"] and ok / n > base["per_turn"][k][0] / base["per_turn"][k][1]
        ]
        lines.append(f"regressed turns   {', '.join(worse) or '-'}")
        lines.append(f"improved turns    {', '.join(better) or '-'}")
    return "\n".join(lines)


def review_md(cases: list[dict], runs: list[dict], s: dict, base: dict | None, meta: dict) -> str:
    out = [
        f"# Eval review ({meta['time']})\n",
        f"Settings: {meta['settings']}\n",
        "```",
        summary_text(s, base),
        "```\n",
    ]
    by_case = defaultdict(list)
    for r in runs:
        by_case[r["case"]].append(r)
    for c in cases:
        rs = by_case[c["id"]]
        out.append(f"## {c['id']} ({c.get('split', 'dev')}, {len(c['turns'])} turns)\n")
        for r in rs:
            shown = [t for t in r["turns"] if r["run"] == 1 or not t["pass"]]
            if not shown:
                continue
            out.append(f"### run {r['run']}{'' if r['run'] == 1 else ' (failed turns)'}\n")
            for t in shown:
                tr = t["response"].get("trace") or {}
                fails = [f"{st}: {m}" for st, ms in t["stages"].items() for m in ms]
                plan, sel = tr.get("plan") or {}, tr.get("selection") or {}
                cands = [
                    doc_key(x.get("doc_id") or x.get("url", ""))
                    for x in (tr.get("search") or {}).get("candidates") or []
                ]
                out.append(
                    f"#### turn {t['turn']}: {t['text']}{'  (screen)' if t['screen'] else ''}\n"
                    f"{'PASS' if t['pass'] else 'FAIL ' + ' | '.join(fails)}\n"
                    f"- plan: {json.dumps(plan, ensure_ascii=False)[:300]}\n"
                    f"- candidates: {', '.join(cands[:10]) or '-'}\n"
                    f"- selected: {sel.get('selected')} match {t['response'].get('match') or sel.get('match')}\n"
                    f"- verify: {json.dumps(tr.get('verify') or {})[:200]}; time {t['wall_s']}s\n"
                    f"- cited: {', '.join(t['cited']) or '-'}\n"
                    f"- SPEECH: {t['response'].get('speech', '')}\n- CHAT:\n\n{t['response'].get('chat') or '-'}\n"
                )
    return "\n".join(out)


async def main_async(args) -> int:
    cases = load_cases(
        Path(args.cases), args.split, set(filter(None, args.tags.split(","))), args.only, args.include_drafts
    )
    if not cases:
        print("no cases selected")
        return 1
    url = args.url.rstrip("/")
    slots = asyncio.Semaphore(args.parallel)
    async with httpx.AsyncClient() as client:

        async def one(c, k):
            async with slots:
                return await run_case(client, url, c, k, args.timeout, args.judge)

        runs = await asyncio.gather(*(one(c, k) for c in cases for k in range(1, args.runs + 1)))
    s = summarize(cases, runs)
    base = (
        json.loads(Path(args.baseline).read_text())["summary"]
        if args.baseline and Path(args.baseline).exists()
        else None
    )
    st = get_settings()
    settings = {"small_llm_model": st.small_llm_model, "judge_model": st.judge_model if args.judge else "-"}
    meta = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "url": url,
        "split": args.split,
        "runs": args.runs,
        "cases": [c["id"] for c in cases],
        "settings": ", ".join(f"{k}={v}" for k, v in settings.items()),
    }
    out = Path(args.out) / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps({"meta": meta, "summary": s, "runs": runs}, indent=1, ensure_ascii=False)
    )
    (out / "review.md").write_text(review_md(cases, runs, s, base, meta))
    print(summary_text(s, base))
    print(f"\nwrote {out}/results.json and review.md")
    ok, n = s["turns"]
    return 0 if n and ok / n >= args.min_pass else 1


# ---- self-test: the harness against eval/stub_server.py -----------------------------------------------------------


def self_test() -> int:
    import threading

    from stub_server import serve

    server, port = serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update({"JUDGE_BASE_URL": f"http://127.0.0.1:{port}/v1", "JUDGE_MODEL": "stub", "JUDGE_API_KEY": "x"})
    ns = argparse.Namespace(
        cases=str(HERE / "selftest"),
        split="all",
        tags="",
        only=None,
        include_drafts=True,
        runs=2,
        parallel=2,
        url=f"http://127.0.0.1:{port}",
        timeout=10,
        judge=True,
        baseline=None,
        out=str(HERE / "out" / "selftest"),
        min_pass=0.0,
    )
    asyncio.run(main_async(ns))
    latest = max((HERE / "out" / "selftest").iterdir())
    res = json.loads((latest / "results.json").read_text())
    got = {
        f"{r['case']}#{t['turn']}": sorted(t["stages"].items())
        for r in res["runs"]
        if r["run"] == 1
        for t in r["turns"]
    }
    expected_fail = {
        "selftest_flow#2": "retrieval",
        "selftest_flow#3": "answer",
        "selftest_flow#4": "plan",
        "selftest_flow#5": "grounding",
        "selftest_flow#6": "judge",
    }
    problems = []
    for key, stages in got.items():
        failed = {s for s, f in stages if f}
        want = {expected_fail[key]} if key in expected_fail else set()
        if failed != want:
            problems.append(f"{key}: failed stages {failed or '-'}, expected {want or '-'}")
    s = res["summary"]
    if s["consistency"][0] != s["consistency"][1] - 1:
        problems.append(f"consistency {s['consistency']}: expected exactly one unstable turn")
    from search_eval import run_search_eval  # eval/search_eval.py (sys.path set by main)

    ns.cases, ns.out = str(HERE / "selftest" / "search"), str(HERE / "out" / "selftest-search")
    run_search_eval(ns)
    latest = max((HERE / "out" / "selftest-search").iterdir())
    search = json.loads((latest / "search_results.json").read_text())
    want = {"search_hit": 2, "search_miss": None}
    if search["summary"]["per_case"] != want or search["meta"]["skipped"] != ["search_skipped"]:
        problems.append(f"search mode: {search['summary']['per_case']}, skipped {search['meta']['skipped']}")
    server.shutdown()
    print("\nSELF-TEST " + ("PASSED" if not problems else "FAILED:\n  " + "\n  ".join(problems)))
    return 0 if not problems else 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cases", default=str(HERE / "cases"))
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--tags", default="")
    ap.add_argument("--only")
    ap.add_argument("--include-drafts", action="store_true")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--url", default=None, help="assistant API (default: ASSISTANT_URL setting)")
    ap.add_argument("--mode", choices=["chat", "search"], default="chat", help="search: retrieval only (/v1/search)")
    ap.add_argument("--timeout", type=float, default=120)
    ap.add_argument("--judge", action="store_true", help="LLM judge on key facts (JUDGE_* environment)")
    ap.add_argument("--baseline")
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--min-pass", type=float, default=0.0)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        sys.path.insert(0, str(HERE))
        sys.exit(self_test())
    args.url = args.url or get_settings().assistant_url
    if args.mode == "search":
        sys.path.insert(0, str(HERE))
        from search_eval import run_search_eval

        sys.exit(run_search_eval(args))
    sys.exit(asyncio.run(main_async(args)))


if __name__ == "__main__":
    main()
