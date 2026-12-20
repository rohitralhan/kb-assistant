# Lessons from v1 (requirements for v2)

v1: LiveKit voice agent + hybrid RAG (Qdrant, nomic-embed-text, bge-reranker-v2-m3) + Granite Guardian gate +
gpt-oss-120b on a shared gateway. It reached about 63% correct turns on a 10-turn conversation. What went wrong,
and what v2 must do instead:

| # | v1 problem (observed) | Root cause | v2 requirement |
|---|---|---|---|
| 1 | Tuned by live voice runs for weeks; fixes broke other cases | No eval harness until late | Eval harness and golden set FIRST; every change measured; dev/test split |
| 2 | Same question, different articles across runs | LLM paraphrase used as the search query; small wording changes moved results in and out of top-5 | Search with deterministic text (screen signature, planner's normalized query); retrieval depth >= 10 before rerank cut; cache by (query, filters, KB version) |
| 3 | Right article ranked 6-7, cut at top 5 | Reranker scores near ties (0.96-1.00); shallow top_k | Depth 10+ per lane; rerank 50; measure recall@k |
| 4 | Procedure cut mid-step ("update the pull-secret with:" then nothing) | Fixed 2000/800-character caps on returned text, silent | Return whole parent sections; never cut inside a step or code block; mark any cut explicitly |
| 5 | "Why does it fail?" answered without the article's root cause | Only the Resolution section passed to the model | Pass Issue, Environment, Root cause, Resolution (labelled) |
| 6 | 3.x answers for 4.x questions; near-identical titles | Product/version never passed as filters (the API supported them) | Planner extracts product/version; retrieval filters on metadata; alias table (OCP = OpenShift Container Platform) |
| 7 | Model blended 8 loosely related documents (SAP-only and OCP 3 commands for a generic pod) | Granite Guardian is a risk detector, not a ranker; it kept 8 of 8 | Explicit SELECTOR: 1-2 documents that match the user's case, or NONE -> "no exact match + closest" |
| 8 | Invented commands; the post-hoc remover cut holes into answers ("into that directory" with the step gone) | Free-text answer cleaned after the fact | Structured answer: steps with source id + exact quote; code verifies BEFORE rendering; one repair round |
| 9 | "RHCL = Red Hat OpenShift Logging" (wrong) | A system note listed product names; the model took them as facts | Never put non-source text with product names in the model context |
| 10 | Prompt rules ignored (130-line prompt) | One big prompt for many jobs | Small prompt per step (planner, selector, answer); constraints enforced by code where possible |
| 11 | Short follow-ups ("How do I fix it?") ended the topic; rewriter said NONE | Word-overlap heuristics and regex cue lists | Planner decides follow-up vs new topic with explicit conversation state |
| 12 | Forced JSON schema made the model loop on whitespace | `response_format` json_schema on gpt-oss | Ask for JSON in the prompt, parse the first object (`raw_decode`), validate, retry once |
| 13 | Answers empty or cut at higher reasoning | Reasoning tokens count toward max_tokens (1500) | Configurable max_tokens per call; log finish_reason; treat "length" as an error |
| 14 | High reasoning: 12-34 s to first token, runs timed out | Shared gateway | Medium for the answer, low for small calls; measure p50/p95 per stage |
| 15 | Screen: error lines picked wrong, warnings treated as errors | Level labels trusted; LLM paraphrase as query | Code-built signature (program + exact error text + codes); LLM only picks the lines; judge by message, not label |
| 16 | Logs parsed with regex to understand a turn | No structured trace | A JSON trace per turn, returned by the API and stored |
| 17 | Some cases have no exact KB article (external registry auth) | KB gap, not a bug | "No exact match" path is a first-class, tested outcome |
