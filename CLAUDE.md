# KB Support Assistant (v2): project memory for Claude Code

A Red Hat technical support assistant. It answers questions and troubleshoots errors (typed text, or the text of a
shared screen) ONLY from Red Hat knowledge content: KB solutions, KB articles and product documentation, served
offline by the Red Hat Offline Knowledge Portal (RHOKP). Voice (LiveKit, STT/TTS) comes later: build text-first,
voice-ready.

**Accuracy is the product.** A wrong or invented answer is worse than "no exact match, here are the closest
documents". Every change is measured with the eval before it is kept.

Read before any work: `docs/DESIGN.md` (architecture, contracts, **techniques to use and not to use**, RHOKP's own
MCP and RAG features), `docs/LESSONS_V1.md` (what failed in v1 and
why), `docs/DECISIONS.md` (decisions; open ones must be confirmed with the user), `eval/README.md`.

## Working rules (from the user, non-negotiable)

1. **Ask before you change anything.** Propose the plan (what, where, why, how it is tested), wait for a yes.
   Do not assume: when something is unclear, ask. Suggestions and better ideas are welcome, as proposals.
2. **Generic, never issue-specific.** No product names, error strings or document IDs in code or prompts to make one
   case pass. Prompt examples use made-up products (ExampleApp, exampletool).
3. **Minimal and modular.** Prefer well-known libraries and OOTB features over own code. Small modules with one job.
   Reuse within this repo; no copy-pasted logic (tests call the real code, never a copy of it).
4. **Test before commit.** Unit tests for code logic; the eval (`eval/run_eval.py`) for behavior. Show the numbers
   before and after. One change at a time, so each result has one cause.
5. **Never tune on the test split.** Golden cases have `split = "dev"` or `"test"`. Iterate on dev; run test only to
   confirm a milestone. Report both.
6. **Secrets:** never read, print or log `.env` values, keys or tokens. Code reads them from the environment.
   `.env` holds only secrets (`*_API_KEY`, `HF_TOKEN`); every other setting is in `config.env` (committed, readable).
   The settings module loads `config.env` first, then `.env` (D24). Only code started with `uv run` reads `.env`
   (it runs outside the sandbox, D27); never print or log secret values.
   Mask secrets (`sk-…`, `eyJ…`, `*_KEY`, `*_SECRET`) in any output you show.
7. **Licensed content:** RHOKP content is Red Hat proprietary, internal use only. Never commit KB text, chunks,
   vectors or dumps (`data/` is git-ignored). Never send it to services other than the configured model endpoints.
8. **Answers to the user (in chat with them):** short, plain B1 English, no filler, no em dashes. Be honest; challenge
   bad ideas; say when you do not know.
9. Record every decision in `docs/DECISIONS.md` (what, why, alternatives, eval evidence).

## Code style: readable, simple, modular, no bloat (from the user)

- **One job per module**, named for it (`planner.py`, `selector.py`, `verify.py`). No grab-bag `helpers.py` or
  `utils.py` (v1's helpers.py grew to 40 KB).
- **Small pieces:** functions under about 40 lines, nesting at most 3 levels, files under about 300 lines. Split when
  a piece does two things, not before.
- **Plain code first:** functions and dataclasses/pydantic models; a class only when it holds state; no inheritance
  trees, no plugin systems, no abstraction with a single user (wait for the third use).
- **No orchestration frameworks** (LangChain, LlamaIndex, ...) unless the user approves one for a measured need;
  call the OpenAI-compatible APIs and the vector DB client directly.
- **Nothing speculative:** no unused options, flags, settings or code paths "for later". Delete dead code; no
  commented-out code.
- **One settings module** (environment variables, typed, with defaults; loads `config.env`, then `.env`); prompts in `prompts/*.md` files, not in code.
- **Names say what; comments say why.** One-line docstring per module and per public function.
- **Errors:** fail loudly with a clear message at the boundary (API, model call, DB); no bare `except` except where
  the trace records the error.
- **Local services:** Claude Code creates Qdrant, the API and any other local service itself, through one compose
  file in the repo (compose project name `kba`). Every container, pod, volume and network it creates is named with
  the prefix `kba-` (`kba-qdrant`, `kba-api`, `kba-qdrant-data`). The same prefix is used for OpenShift resources
  later. podman commands still ask for approval (`.claude/settings.json`).
- **Embeddings:** every embed call sends `"truncate": false` and `"options": {"num_ctx": 8192, "num_batch": 8192}` (Ollama
  `/api/embed`, D7). An embed error in ingest is a hard failure with the chunk id, never a silent skip.
- **Dependencies:** each new one needs a reason in docs/DECISIONS.md.
- **Every change small and shown as a diff.** A change over about 200 lines: explain why before writing it.
- Tooling: type hints, `ruff format` and `ruff check`, pytest with plain asserts.

## Architecture (one line per stage; details in docs/DESIGN.md)

```
RHOKP (httpd + Solr) -> ingest (enumerate, parse to sections + metadata) -> docs store (JSONL)
  -> chunk (section-aware) -> embed (dense + sparse) -> vector DB (payload filters)
user turn -> state -> [screen parse] -> PLANNER (LLM, JSON) -> retrieval (hybrid + filters + rerank, whole sections)
  -> SELECTOR (LLM, JSON: 1-2 docs or NONE) -> ANSWER (LLM, structured JSON: steps with source quotes)
  -> VERIFIER (code: every command and quote must be in its source; one repair round) -> RENDER (speech + chat)
  -> TRACE (every stage, scores, timings) -> state update
```

Machines: **Mac** (M3 Max, arm64: this repo, Claude Code CLI, Qdrant and the API in podman machine; arm64 images
only), **RHEL GPU box** (2x RTX 3090 over HTTP: Ollama bge-m3 embedder and TEI reranker share GPU 0; GPU 1 free), **RHOKP portal** (already running;
Solr is the source for KB solutions and articles), **MaaS gateway** (OpenAI-compatible LLMs: gpt-oss-120b for
answers, gpt-oss-20b for small calls; token quota is limited: cache and keep evals small).

## Commands (fill in as they are built; keep this list current)

```
make up / make down          # start/stop local services (podman compose; phase 3)
make test / make lint        # unit tests / ruff format --check + ruff check
make selftest                # the eval harness against its stub (chat and search modes), no services needed
make fetch / make parse      # Solr enumerate + HTML cache (data/html) / parse -> data/docs/<kind>.jsonl + report
make eval SPLIT=dev RUNS=3   # behavior eval -> eval/out/<timestamp>/{results.json,review.md}
make eval-search SPLIT=dev   # retrieval-only eval against /v1/search (hit@k, MRR)
uv run python eval/gen_cases.py --docs data/docs/solution.jsonl --product REGEX --n N   # draft cases
uv run python eval/review_cases.py make | apply   # review drafts with the user (data/review/golden.md)
```
Run `uv run ...` as its own command (not in a pipe or with `&&`): only then it runs outside the sandbox (D27).

## Definition of done for any change

- Unit tests pass; `make eval SPLIT=dev` run, compared with the last baseline (`--baseline`): no regression,
  the targeted metric moved. Numbers shown to the user.
- Trace of a failing turn explains the failure without reading code (if not: improve the trace first).
- `docs/DECISIONS.md` updated when a design choice was made.

## Targets (dev and test split)

Accuracy first (D0): the accuracy targets are the gate. Latency targets are soft: report them, never trade
accuracy for them.

Retrieval recall@10 >= 95% | selection correct >= 90% | answer pass (checks + judge) >= 90% |
0 unverified commands shown to the user | same cited sources across 5 runs >= 95% of turns |
first status output <= 2 s, verified answer p50 <= 8 s, p95 <= 15 s (voice later: first audio <= 1.5 s, first
answer speech <= 4 s; D17).
