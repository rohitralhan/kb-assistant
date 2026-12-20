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
  on the box. Final model choice by the retrieval eval. Status: confirmed (2026-12-20).
- **D8** Python 3.12 + uv, FastAPI, httpx, pydantic; podman compose; pytest. Added dependencies: `qdrant-client`
  (the vector DB client), `httpx[http2]` (the portal's Apache truncates urllib replies, D11). Any other dependency
  is asked first and recorded here. Status: confirmed (2026-12-20).
- **D9** Answer model gpt-oss-120b (MaaS) at reasoning medium; small calls gpt-oss-20b at low (D12). Start model
  only: re-evaluate on answer accuracy (D0) once access is granted to qwen3-235b (131k context) and
  claude-sonnet-4-5. If the answer model changes to claude-sonnet-4-5, the judge (D20) must move to another family.
  Status: confirmed (2026-12-20).
- **D10** Structured answers + code verifier replace any post-hoc remover. Status: confirmed (2026-12-20).
- **D23** Discovery samples (raw Solr and portal responses) are saved under `data/discovery/` (git-ignored), never
  committed. Status: confirmed (2026-12-20).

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
