# Decisions

Format: ID, decision, why, alternatives, evidence, status (confirmed | proposed | open). Claude Code: confirm every
"open" or "proposed" item with the user before building what depends on it, then update this file.

## Confirmed by the user

- **D0** Priority: retrieval accuracy and answer accuracy come first. When accuracy and latency or cost conflict,
  accuracy wins. Eval gates pass or fail on accuracy; latency is reported, not a gate. Status: confirmed
  (2026-12-20).

- **D1** Content: re-ingest from RHOKP (portal already running). Status: confirmed.
- **D2** Code: everything from scratch; v1 is a source of lessons only (docs/LESSONS_V1.md). Status: confirmed.
- **D3** Machines: the Mac (M3 Max, 64 GB) runs Claude Code CLI and the services (D13); RHEL box with 2x RTX 3090
  (NVIDIA drivers, Ollama, vLLM, podman) runs the embedder and reranker, reached over HTTP (SSH optional). MaaS
  gateway for LLMs. Status: confirmed (2026-12-20, replaces Ubuntu).
- **D4** Golden set: no past transcripts exist (Q7). Cases come from (a) `gen_cases.py` on KB documents, incl.
  near-miss cases, (b) support scenarios Claude Code drafts with the user, (c) the v1 10-turn flow. The user
  verifies every case. Status: confirmed (updated 2026-12-20).
- **D5** Voice is out of scope now; the API must be voice-ready (speech + chat in every reply). Status: confirmed.
- **D11** Portal MCP search is NOT the retrieval layer (answers Q10). Status: confirmed (2026-12-20, tested).
  - Test: probe on the v1 10-turn flow, 3 runs, rows 10-20. MCP server "mimcp" 0.1.0, one tool `search` (hybrid
    keyword + semantic rerank; args query, rows 1-20, products=[{product, versions}]). Returns chunks: doc_id,
    title, headings, product, product_version, score, URLs.
  - The portal's "RAG" is the Solr chunk index behind it: 360,896 chunks, granite-embedding-small-english-r2.
    `/rag/about` did not respond; the portal has no answer (LLM) endpoint.
  - KB solutions and articles are not in that index: all results are /documentation or /security/cve. 7 of 9
    expected targets in the flow are solutions/articles: 0/9 found.
  - Docs versions are partial (RHOAI 3.4 missing, 3.5 and 2.25 present). Without a filter the same chapter repeats
    across versions. Error strings rank badly. Vague follow-ups return nothing or release notes.
  - Good: fast (0.1-0.5 s) and deterministic.
  - Decision: re-ingest (D1 stands). MCP only as an optional CVE / version-filtered docs lookup (`RHOKP_MCP_URL`).
  - Note: Python urllib got truncated replies from the portal's Apache; use curl or HTTP/2 (httpx with http2).
- **D12** Small model (planner, selector, case generation): gpt-oss-20b on MaaS, reasoning low, same base URL and
  key as the answer model. Why: no GPU needed, the GPUs stay free for embedder and reranker. Alternative: local
  model on the GPU box (no quota). Answers Q2. Status: confirmed (2026-12-20).
- **D13** Services (Qdrant, v2 API) run in podman on the Mac (podman machine, arm64 images only). Why: enough
  RAM and CPU, one machine for development. Limit: when the Mac sleeps, the API is down; move the API to an
  always-on host before voice. Status: confirmed (2026-12-20).
- **D15** First ingest subset: OpenShift Container Platform, OpenShift AI, RHEL, Podman, with all their KB
  solutions and articles and their documentation (Q1). CVE and errata later (Q8). Status: confirmed (2026-12-20).
- **D16** Deployment: podman on the Mac first, then OpenShift (Q5). Keep every service a container configured by
  environment variables. Namespace, registry and GPU access on OpenShift: decide at that step. Status: confirmed.
- **D17** Latency (Q4), text: first visible output (status line, for example "Searching...") <= 2 s; full verified
  answer p50 <= 8 s, p95 <= 15 s. Voice later: first audio (acknowledgement) <= 1.5 s, first answer speech <= 4 s.
  Why: answer text is shown only after the verifier (D10), so streaming raw answer tokens is not allowed; the
  early output is status, not answer. These are soft targets: reported in every eval, never traded for accuracy
  (D0). Status: confirmed (2026-12-20).
- **D18** Git: the user gives access to a remote repo; Claude Code commits and pushes after tests and the eval
  pass (Q9). Never push `.env`, `data/` or KB content. Status: confirmed (2026-12-20).
- **D20** Judge model (eval only): target claude-sonnet-4-5 on MaaS (restricted: the user requests access).
  Interim: qwen3-14b on MaaS (available now, 40k context). Both are another family than gpt-oss, so the judge does
  not share the answer model's blind spots. Code checks always run; the judge only adds key-fact grading.
  Calibrate the judge on 10 cases the user has graded before trusting it. Status: confirmed (2026-12-20).
- **D21** Context limits on MaaS: gpt-oss-120b 32k, gpt-oss-20b 16k tokens. The selector gets short candidate
  views (title + issue/environment + start of resolution); the answer gets only the 1-2 selected documents. Count
  tokens per call in the trace; treat an over-limit prompt as an error. Status: confirmed (2026-12-20).
- **D19** KB content: Claude Code may read KB content during development (discovery samples, parser tests, case
  drafting, MCP results) (Q11). Still never commit KB text, chunks or vectors. Status: confirmed (2026-12-20).
- **D22** Local services: one compose file, project `kba`; Claude Code creates Qdrant, the API and other services
  itself; all containers, pods, volumes and networks are prefixed `kba-`, also on OpenShift later. Status: confirmed
  (2026-12-20).
- **D14** Ingest source for KB solutions and articles: the portal's Apache Solr (full text: issue, resolution,
  root cause). Documentation: enumerate via Solr or listings, fetch HTML from httpd (phase 0 decides). Why: the
  portal MCP/RAG index has no solutions or articles (D11). Status: confirmed (2026-12-20).

- **D6** Vector DB: Qdrant, image pinned to `qdrant/qdrant:v1.20.4` (latest patch on 2026-12-20; arm64 build
  checked on Docker Hub). No bake-off. Why: native dense + sparse hybrid, RRF/DBSF fusion, payload filters,
  int8 quantization, one container. Version needs: phrase match in the full-text index (since 1.15.0, fixes up
  to 1.19.1), built-in BM25 inference `qdrant/bm25` (since 1.15.2), BM25 scoring on the full-text index (1.20.0).
  Alternatives: Milvus (etcd + MinIO, more ops), OpenSearch (heavier), pgvector (weaker hybrid). Change the pin
  only on purpose, with a decision entry. Status: confirmed (2026-12-20).
- **D7** Embedder bge-m3 on Ollama and reranker bge-reranker-v2-m3 on TEI (Quadlet unit, starts at boot), both on
  GPU 0; GPU 1 stays free. Why: ingest is rare, so the two rarely compete; Ollama already runs on the box. Limits:
  Ollama gives dense vectors only (no bge-m3 sparse). **Sparse side: Qdrant's built-in BM25** (sparse vectors with
  the IDF modifier; no new dependency or service). bge-m3 learned sparse is a "test" item (DESIGN 6a). Context is
  8192 tokens. Every embed call uses Ollama's native `/api/embed` with `"truncate": false` and
  `"options": {"num_ctx": 8192, "num_batch": 8192}` (the OpenAI-compatible /v1/embeddings does not take these), so
  oversized input errors instead of being cut. Evidence (phase 0, Ollama 0.30.2): with only `num_ctx` every input
  over about 2,046 tokens fails ("input length exceeds the context length", the default `num_batch` is 2048); with
  `num_batch` 8192 too, 8,192 tokens embed (about 5 s) and 8,200 fail. An embed error on a chunk is a hard failure in ingest, never a silent
  skip. RHEL: `setsebool -P container_use_devices on`, else TEI runs on CPU. Reranker batches: TEI accepts at most
  32 texts per `/rerank` call (413 above that, phase 0); the client splits the top 50 into batches of 32, no change
  on the box. Final model choice by the retrieval eval.
  Verified setup (2026-12-20, by the user on the box): Ollama 0.30.2 (`override.conf`: `OLLAMA_VULKAN=0`,
  `CUDA_DEVICE_ORDER=PCI_BUS_ID`, `CUDA_VISIBLE_DEVICES=0`, `OLLAMA_KEEP_ALIVE=-1`) and TEI 1.8.3 (Quadlet,
  pinned by UUID) both on GPU 0 (`GPU-74c5a0e8-d23f-2f09-854b-16d132756b04`); GPU 1 free. Linger on,
  `container_use_devices` on, 1.4 TB free, ports 11434 and 8082 open. A 2,000-word embed with `num_ctx` and
  `num_batch` 8192 returns 1024 dimensions. Status: confirmed (2026-12-20).
- **D8** Python 3.12 + uv, FastAPI, httpx, pydantic; podman compose; pytest. Added dependencies: `qdrant-client`
  (the vector DB client), `httpx[http2]` (the portal's Apache truncates urllib replies, D11). `pydantic-settings` (typed settings from
  two env files in order, D24), `lxml` (fast, well-known HTML parser; 160k+ pages make BeautifulSoup too slow). Python
  is uv-managed 3.12 (`uv python pin 3.12`, not Anaconda). Any other dependency is asked first and recorded here. Status: confirmed (2026-12-20).
- **D9** Answer model gpt-oss-120b (MaaS) at reasoning medium; small calls gpt-oss-20b at low (D12). Start model
  only: re-evaluate on answer accuracy (D0) once access is granted to qwen3-235b (131k context) and
  claude-sonnet-4-5. If the answer model changes to claude-sonnet-4-5, the judge (D20) must move to another family.
  Status: confirmed (2026-12-20).
- **D10** Structured answers + code verifier replace any post-hoc remover. Status: confirmed (2026-12-20).
- **D23** Discovery samples (raw Solr and portal responses) are saved under `data/discovery/` (git-ignored), never
  committed. Status: confirmed (2026-12-20).

- **D24** Settings split: `config.env` holds every non-secret setting (`*_URL`, `*_MODEL`, `*_REASONING`,
  `LLM_SEED`, `LLM_MAX_TOKENS`); it is committed and Claude Code may read it. `.env` holds only secrets
  (`*_API_KEY`, `HF_TOKEN`), is git-ignored and never read by Claude Code. The settings module loads `config.env`
  first, then `.env`. Templates: `config.env.example`, `.env.example`. Why: Claude Code needs the URLs for checks
  and discovery without touching secrets. Status: confirmed (2026-12-20).
- **D25** Product and version metadata for solutions and articles (`portal-protected` has no such fields):
  (1) use source tags if they exist (live HTML page or another core); (2) otherwise rule-based extraction from the
  Environment section against a fixed product list (OCP, RHOAI, RHEL, Podman, with versions); (3) the small LLM
  fills only what the rules miss, and only from that list; (4) store "unknown" instead of guessing; (5) version is
  a soft filter: boost matches, keep unknowns, drop only clear mismatches; the answer states which versions the
  source applies to; (6) acceptance: 100 solutions hand-labelled with the user, >= 95% precision before the filter
  is used. Phase 0 checks (1) on 10 real solutions (docs/DISCOVERY.md). Status: confirmed method; the filter is
  gated by (6).

- **D26** Ingest sources (phase 0 discovery, docs/DISCOVERY.md section 9). (1) HTML from httpd for all content,
  Solr (`/query` handler, per core) only for enumeration and metadata; Solr `main_content` loses code blocks and
  steps. (2) `portal-rag` chunks are not used (no solutions, chunks cross sections, other embedder). (3) OCP docs from
  html-single books; a version without a book falls back to topic pages; RHEL 10 from topic pages. (4) Doc versions:
  not End of life per the life cycle MCP, plus RHEL 8-10. (5) Podman: RHEL/OCP-tagged solutions naming podman, plus
  solutions tagged Podman Desktop; docs: RHEL container titles and Podman Desktop. (6) Every solution page fetched once
  (<= 5 concurrent), raw HTML cached under `data/`, parsed offline. Status: confirmed (2026-12-20).
- **D27** Sandbox and secrets at runtime. Claude Code's Bash sandbox (user's `.claude/settings.local.json`) allows
  192.168.1.211 (portal, Solr) and runs `uv run *` outside the sandbox, so the app, the eval and gen_cases read `.env`
  through the settings loader (D24). Claude Code itself still never reads `.env`. Code never prints or logs secret
  values: the settings module masks secrets in its repr, traces and errors carry no keys or auth headers.
  Status: confirmed (2026-12-20).

- **D28** Phase 1 scope and golden set v0. Solution and article fetch + parse move from phase 2 into phase 1, so
  generated cases come from the real parser. Golden set: about 80 drafts so that >= 60 survive the user's check;
  >= 20 fixed in the test split, chosen before any run (generated cases by doc-id hash, scenarios assigned by hand);
  grow to 150+ by phase 4. Against circularity: at least half of the generated questions describe the symptom as a
  customer would, without the document's wording; near-miss cases kept. At least 3 "no answer in the KB" cases where
  the correct behaviour is to say so. Mix: OCP 12, RHEL 10, RHOAI 6, Podman 6, articles 4, plus near-misses,
  scenarios and flow_v1. Case files are committed (short KB-derived text only: questions, error strings, key facts;
  never whole documents or chunks). The eval gets a retrieval-only mode (`/v1/search`) for the phase 3 gate.
  Status: confirmed (2026-12-20).
  Notes from building it: no solution carries a "Podman Desktop" tag (0 of 154,458), so Podman cases come from
  RHEL/OCP solutions naming podman (751). Case sampling (eval data only, not system code) requires OCP 4/5 or
  RHEL 8/9/10 in the Environment, since older versions are not what current customers ask about. Customer-voice
  questions get one rewrite round when they share a 4-word run with the document; Podman questions still keep
  their command wording often, so 7 extra customer-voice cases were generated to reach 33 of 64 (52%).

## Open questions (ask the user at kickoff)

- **Q1** Closed by D15.
- **Q2** Closed by D12 (planner and selector: gpt-oss-20b on MaaS). Judge model: D20.
- **Q3** Closed: MaaS has a token cap; expected use is well within it. The eval logs token usage per model per run
  so the cap is visible before it is hit.
- **Q4** Closed by D17.
- **Q5** Closed by D16.
- **Q6** Closed: the portal is already running and its Solr is reachable (D14). Exact Solr URL and core: phase 0.
- **Q7** Closed: no transcripts; the golden set is built (D4).
- **Q8** Closed by D15: CVE and errata later.
- **Q10** Closed by D11 (MCP search is not the retrieval layer).
- **Q11** Closed by D19 (Claude Code may read KB content).
- **Q9** Closed by D18.
