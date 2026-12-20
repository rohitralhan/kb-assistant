# Eval

The eval talks only to the assistant's HTTP API (docs/API_CONTRACT.md), so it tests the real system end to end and
cannot drift from it. Each turn is checked stage by stage from the response trace, so a failure says where it
happened: plan, retrieval, selection, answer, grounding, judge.

| File | What |
|---|---|
| `run_eval.py` | runs the cases, writes `out/<time>/results.json` and `review.md`, compares with a baseline |
| `stub_server.py` | a stub API and judge for `--self-test` (no services needed) |
| `gen_cases.py` | drafts cases from normalized KB documents with an LLM (incl. near-miss cases for the selector) |
| `prompts/judge.md`, `prompts/gen_case.md` | the LLM judge and the case generator prompts |
| `cases/*.toml` | golden cases (`_template.toml` documents every key); `selftest/` holds the self-test cases |

## Commands

```
uv run python eval/run_eval.py --self-test                       # must print SELF-TEST PASSED
uv run python eval/run_eval.py --split dev --runs 3              # verified dev cases
uv run python eval/run_eval.py --split dev --runs 3 --judge --baseline eval/out/baseline.json
uv run python eval/run_eval.py --only flow_v1 --include-drafts --runs 1
uv run python eval/gen_cases.py --docs data/docs/solution.jsonl --n 20 --product OpenShift --near-miss 0.25
```

## Golden set rules

- Sources (no past transcripts, D4): (a) `gen_cases.py` from KB documents; (b) support scenarios drafted with the
  user; (c) `cases/flow_v1.toml`. Every case
  starts as `status = "draft"`; the user verifies it and sets `"verified"`. Only verified cases run by default.
- Split: about 80% dev, 20% test, fixed per case (generated: by doc id hash). Tune on dev only.
- Cover: single questions, follow-ups ("how do I fix it?", "prerequisites?"), topic switches, screens with errors,
  screens without errors (command output, typos), version-specific questions, near misses (the same symptom in
  another version or setup), and "no exact match" cases. Target 40-60 verified cases before phase 3.
- Expectations name documents by URL path parts ("solutions/7131635"); RHOKP keeps Customer Portal paths.
- Checks are specific to their case; the system under test must stay generic (CLAUDE.md rule 2).

## Reading the results

- `turns passed`: every check of the turn passed. Stages: share of turns whose checks for that stage passed.
- `consistency`: turns that cited the same documents in every run (needs --runs >= 2).
- `latency`: client wall time per turn (p50/p95) and the trace's own total.
- `regressed/improved turns`: per turn pass rate against `--baseline`. Set a new baseline only with the user's yes.
- Cost: each turn is 3-4 LLM calls (plan, select, answer, judge). Mind the MaaS quota: use `--only`, `--tags`,
  `--runs 1` while iterating, and the full dev set at milestones.
