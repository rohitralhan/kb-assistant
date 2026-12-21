# Design (v2)

Status: proposal. Priority: retrieval and answer accuracy first (D0); latency is a soft target. Items marked **[confirm]** are open decisions: confirm them with the user (docs/DECISIONS.md)
before building the part that depends on them.

## 1. Content source: RHOKP

- The portal is already running (image `registry.redhat.io/offline-knowledge-portal/rhokp-rhel9`). httpd on
  8080/8443; Solr 9.8 on 8983, reachable from the Mac (`RHOKP_SOLR_URL`). Over 140,000 KB articles and solutions, over 8,000 documentation titles, CVEs
  and errata (JSON API). URL paths match the Customer Portal (`/solutions/<id>`, `/articles/<id>`,
  `/documentation/...`), so URLs are stable document IDs and links work in answers.
- Content is a dated snapshot. Record the image date as `kb_version` on every chunk and in every trace.
- **Built-in AI features (tested 2026-12-20, D11):**
  - **Hybrid search MCP** (`RHOKP_MCP_URL`, server "mimcp", one tool `search`: query, rows 1-20, product/version
    filter). Behind it is the portal's Solr chunk index (360,896 chunks, granite-embedding-small-english-r2).
    **Not the retrieval layer:** it has no KB solutions or articles (0/9 targets of the v1 flow found), docs
    versions are partial, the same chapter repeats across versions, error strings rank badly. Good: fast and
    deterministic. Use only as an optional CVE / version-filtered docs lookup.
  - **Offline RAG:** `/rag/about` did not respond; there is no answer (LLM) endpoint. Nothing to reuse.
  - **Security MCP** `/mcp/security` and **product life cycle MCP** `/mcp/product` (1.4.0): verify they exist in
    phase 0. If present, product life cycle data gives the planner and retrieval the **known products and current
    versions** (alias table, "newest version" default, support status) without guessing.
  - Client note: Python urllib got truncated replies from the portal's Apache; use curl or HTTP/2 (httpx http2).
  - Subscription-gated KB content is flagged (1.2.13): keep the flag as metadata.
  - Content size (current release notes): over 160,000 KB articles and solutions, over 10,000 documentation titles.
- **Discovery first (phase 0):** find how to enumerate documents (Solr first; sitemaps or index pages for docs if
  needed), the Solr schema (which fields hold product, version, type,
  dates), and the HTML structure of each type (solution sections: Environment, Issue, Resolution, Root Cause,
  Diagnostic Steps; documentation: chapters, procedures, prerequisites). Write it down in `docs/DISCOVERY.md` with
  examples. Never guess the structure.

## 2. Ingest

```
all kinds: enumerate (Solr /query: id, kind, lastModifiedDate) -> fetch HTML once to data/ cache (httpd, <= 5 parallel)
           -> parse offline (KCS solution/article | DocBook book | DITA topic) -> normalized doc (JSONL) -> chunk -> embed -> upsert
```

- **Decided in phase 0 (D26, docs/DISCOVERY.md):** Solr enumerates, the HTML is the content (Solr text is flat).
  Product and version metadata for solutions and articles: D25.
- **Solutions and articles come from the portal's Solr** (D14): it holds the full text (issue, environment, root
  cause, diagnostic steps, resolution). The portal MCP index does not have them (D11). Map Solr fields to section
  types in phase 0 (`docs/DISCOVERY.md`); fetch the HTML only if a field is missing or loses structure (code
  blocks, numbered steps).

- **Normalized doc** (one JSON line, `data/docs/<kind>.jsonl`, git-ignored):
  `{doc_id, url, kind: solution|article|documentation|cve|errata, title, products[], versions[], updated,
    kb_version, sections: [{sid, type, heading, path[], text, code[]}]}`
  Section types: issue, environment, root_cause, diagnostic, resolution (solutions); procedure, prerequisites,
  concept, reference (documentation); body (articles).
- **Chunking:** section-aware. A chunk never crosses a section; never splits a code block or a numbered step.
  Each chunk carries its heading path as a prefix and its parent `sid`. Long procedures split at step boundaries.
- **Metadata on every chunk:** doc_id, url, kind, title, product (canonical), version (major.minor), section type,
  parent sid, updated, kb_version.
- **Product aliases:** a table built from the metadata plus a small manual list (OCP, RHOCP = OpenShift Container
  Platform; RHEL; RHOAI = OpenShift AI). Used by the planner output normalizer and the retrieval filter.
- Idempotent: content hash per doc; re-ingest only what changed. Subset first (**[confirm]** which products), then all.

## 3. Models (RHEL GPU box, 2x RTX 3090 24 GB, and MaaS; OpenAI-compatible endpoints over HTTP)

| Role | Default proposal | Alternatives (choose by retrieval eval) | Where |
|---|---|---|---|
| Embedder | BAAI/bge-m3 (dense + sparse in one, 8k tokens) | Qwen3-Embedding-0.6B/4B; nomic-embed-text-v1.5 with num_ctx 8192 | GPU 0, Ollama (D7) |
| Reranker | BAAI/bge-reranker-v2-m3 | Qwen3-Reranker-0.6B/4B; LLM listwise rerank of top 10 | GPU 0, TEI |
| Planner, selector (small calls) | MaaS gpt-oss-20b, reasoning low (D12) | local model on the GPU box (no quota) | MaaS |
| Judge (eval) | claude-sonnet-4-5 when access is granted; interim qwen3-14b (D20) | none (code checks only) | MaaS |
| Answer | MaaS gpt-oss-120b, reasoning medium (start) | qwen3-235b (131k context), claude-sonnet-4-5, if access is granted; chosen by answer accuracy (D0, D9) | MaaS |

Embedder calls (Ollama, D7): native `/api/embed` with `"truncate": false` and `"options": {"num_ctx": 8192, "num_batch": 8192}`; an
embed error stops ingest with the chunk id (never a silent skip). Chunks stay under 8192 tokens incl. the header.

Rules: temperature 0 and a fixed seed everywhere; JSON asked in the prompt and parsed (no forced schema); max_tokens
per call configurable; log `finish_reason`, treat `length` as an error.

## 4. Vector DB (D6: Qdrant `v1.20.4`)

Proposal: **Qdrant**. Native hybrid (dense + sparse vectors, RRF/DBSF fusion, prefetch), payload filters with
indexes, scalar or binary quantization, snapshots; one container, small ops footprint; a few million chunks fit on
one host with on-disk vectors and quantization.
Alternatives: **Milvus** (hybrid search and scale are fine, but needs etcd + MinIO: more ops for no gain at this
size), **OpenSearch** (strong BM25, kNN plugin; heavier), **pgvector** (simple, weaker hybrid). Decide with a short
bake-off on the dev retrieval eval if the user wants; otherwise Qdrant. Decided: Qdrant, no bake-off (D6).
Sparse side: Qdrant's built-in BM25 (D7).

## 5. Retrieval service (`/v1/search`)

- Input: query, optional sub_queries[], product, version, kinds[], k.
- Per query: dense + sparse search with metadata filters (product/version when given; when only the product is
  given, its newest version plus a note "newest version used"; no product names in that note text).
- Fuse (RRF), group chunks by parent section and by document, rerank the top 50 groups, return top k (default 10)
  **whole sections** (issue, environment, root cause, resolution for solutions; the procedure with its prerequisites
  for docs). A hard cap only as a safety net, marked in the text when it applies.
- Sub-queries: run each, fuse by document, keep provenance.
- Response carries scores per stage and the applied filters (for the trace).

## 6. Assistant core (`/v1/chat`), text-first and voice-ready

Per turn:
1. **State** (per session): current topic (query, product, version, source of the screen), documents cited last,
   the assistant's last question, last answer summary (its speech line), screen history.
2. **Screen parse** (when screen text is given): LLM pick of error/warning lines (JSON, judged by message, not level
   label); code-built **signature** (program + exact error message + codes, variables removed). The signature is the
   search query for a screen; the LLM's paraphrase is only a fallback when the signature finds nothing.
3. **Planner** (one LLM call, JSON): `{action: search|no_search|clarify, query, sub_queries[], product, version,
   intent: troubleshoot|howto|reference, follow_up: bool}` from the message, the state and the conversation.
   Normalize product names with the alias table.
4. **Retrieval** with filters.
5. **Selector** (one LLM call, JSON): from the candidates (title + issue/environment + start of resolution), choose
   up to 2 that match the user's case (product, version, setup, symptom) or NONE; `match: exact|partial|none`.
6. **Answer** (one LLM call, JSON): `{speech, cause?: {text, source, quote}, steps: [{text, command?, source,
   quote}], notes[], sources[]}`. Commands copied from sources; user values (host names from the screen) allowed
   only where the source has a placeholder or an example value.
7. **Verifier** (code): each quote is a substring of its source; each command matches a source command (same
   command and options; placeholders and example values may differ; values from the user's screen allowed). Failing
   items go back to the model once with the reasons; still failing: dropped and the source is linked ("see the
   article for this step"). Nothing unverified is shown as fact.
8. **Render**: chat markdown from the JSON (steps, commands, "Source:" lines) and the speech text (<= 2 sentences,
   no markdown). match=none: "no exact match" plus up to 3 closest titles and URLs.
9. **Trace**: one JSON per turn with every stage's input, output, scores and timings; returned by the API and stored.
   **Phase 4: mask secrets** in traces, logs and errors before they are stored or returned. Patterns at least: `sk-...`,
   `eyJ...` (JWT), `nvapi-...` (NVIDIA NGC keys: one appears verbatim in a cached KB page, so retrieved source text can
   carry a real key), `*_KEY`, `*_SECRET`, `Authorization:` headers. Add new patterns here when found.

## 6a. Retrieval and generation techniques (decided; "test" items are settled by the phase 3 bake-off)

**Use:** hybrid search (dense + sparse with filters) | dense: bge-m3 or Qwen3-Embedding (not nomic: its setup forced
2000-character chunks) | sparse: BM25 (exact error tokens) | RRF fusion (k=60 to start; DBSF as an alternative) |
parent-child retrieval with **parent = the whole section** | structure-aware chunking (section types; never split a
step or code block) | contextual chunk header (title > section path > product/version, no LLM) | metadata filters
(product, version, kind) filled by the planner (**self-query**), normalized with the alias table and checked against
known values | cross-encoder reranking of the top 50 (bge-reranker-v2-m3 or Qwen3-Reranker) | one planner call for
query rewriting; **screens use the code-built error signature**, not an LLM paraphrase | query decomposition
(planner sub_queries, max 3, only for multi-part questions) | int8 scalar quantization of vectors with rescoring |
document grouping (collapse chunks by document and section before reranking) | exact-phrase boost for error
messages (full-text payload index) | newest-version default when only the product is known (said openly) | LLM
selector (1-2 documents or NONE) | grounded generation with exact quotes + code verifier + one repair round |
explicit conversation state | deterministic decoding (temperature 0, seed; local model with batch-invariant serving
where possible) | exact cache of retrieval results keyed by (normalized query, filters, kb_version) | metrics:
hit@k, recall@k, MRR, nDCG, plus selection accuracy, answer pass, consistency, latency | LLM judge on key facts.

**Test (keep only with an eval gain):** learned sparse (bge-m3 sparse) vs or with BM25 | ColBERT-style late
interaction (bge-m3 multi-vector) as a **rerank stage only** | Contextual Retrieval (an LLM context line per chunk)
for documentation chunks only, with the local LLM | soft query routing (intent boosts kinds) | bounded corrective
retry (selector NONE -> one retry with relaxed filters or the fallback query, then "no exact match").

**Do not use (reasons in docs/LESSONS_V1.md):** fixed cosine thresholds as a gate (at most a low safety floor) |
relative margin cutoffs (reranker scores tie) | separate lanes ranked apart (one index + kind filter) | HyDE (query
drift, inconsistency) | free multi-query paraphrases / RAG-Fusion (inconsistency) | step-back prompting (more
near-topic noise) | MMR (can drop the right one of near-identical documents) | semantic chunking (documents have
structure) | sentence-window retrieval (breaks procedures) | late chunking | agentic RAG loops (predictability,
latency) | GraphRAG | semantic answer cache (a similar question with another version gets the wrong answer).

## 7. Interfaces

- HTTP API (FastAPI): `/v1/chat`, `/v1/search`, `/v1/session/{id}` (reset, state), `/health`. Contract:
  `docs/API_CONTRACT.md`. The eval talks only to this API.
- CLI chat for manual testing (`kb-chat`), with `/screen <file>` to attach screen text.
- Voice later: a LiveKit agent calls `/v1/chat`, sends `speech` to TTS and `chat` to the chat channel. Nothing in
  the core depends on voice.
- Screens later: the existing Swift screen helper (macOS) reads the shared window's exact text over LiveKit; the
  voice adapter passes that text as `screen_text` to `/v1/chat`. So the core needs only plain screen text, exactly as
  the eval sends it today; keep that input format (lines of text, last lines kept) unchanged.

## 8. Deployment

- One compose file in the repo, project name `kba`. Claude Code creates the services itself (Qdrant, API, others
  as needed). Naming: every container, pod, volume and network starts with `kba-` (`kba-qdrant`, `kba-api`,
  `kba-qdrant-data`). On OpenShift the same names (`kba-*` resources, namespace `kba` or `kba-*`).

podman compose first: Qdrant and the API on the Mac (podman machine, arm64 images), TEI on the GPU box. When the
Mac sleeps the API is down: move the API to an always-on host before voice (phase 7). OpenShift later **[confirm]**: keep every service a container with config
by environment variables and prompts in files (ConfigMap-ready).

## 9. Phases (each ends with an eval gate and a short report to the user)

| Phase | Build | Gate |
|---|---|---|
| 0 | Prerequisite check; RHOKP discovery (`docs/DISCOVERY.md`); confirm open decisions | User approves discovery and decisions |
| 1 | Eval: adapt `eval/` to the repo (incl. retrieval-only mode); fetch + parse solutions and articles (moved from phase 2, D28); golden set v0 (generated from KB + scenarios with the user, user-verified), dev/test split | Harness self-test passes; >= 60 verified cases, >= 20 in test (fixed before any run) |
| 2 | Documentation parsers (books, topics), product/version metadata (D25); parse-quality report on 30 random docs per kind | Sections and metadata correct on >= 95% of samples |
| 3 | Chunk, embed, vector DB, `/v1/search`; model bake-off if needed | Retrieval recall@10 >= 95% on dev |
| 4 | Planner, selector, answer, verifier, render, trace | Answer pass >= 85% dev, 0 unverified shown |
| 5 | Conversation state, screen flows, follow-ups, topic switches | Multi-turn pass >= 90% dev; consistency >= 95% |
| 6 | Caching, latency, full ingest, test-split run | Targets met on test |
| 7 | Voice adapter (LiveKit): STT/TTS, the Swift screen helper's text as `screen_text` | Same eval through the voice path's text interface |
