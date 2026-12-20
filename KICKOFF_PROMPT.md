# Kickoff prompt (paste into Claude Code, in the repo root, after copying this pack there)

```
You are building v2 of a Red Hat knowledge-base support assistant from scratch. Accuracy is the product.

Read first, fully: CLAUDE.md, docs/DESIGN.md, docs/LESSONS_V1.md, docs/DECISIONS.md, docs/API_CONTRACT.md,
PREREQUISITES.md, eval/README.md. Follow the working rules in CLAUDE.md in every step. In short: ask before you
change anything, never assume, generic solutions only, minimal and modular, test before commit, never read or print
secrets, never commit KB content.

Start with phase 0 only. Do not write application code yet.

Phase 0, in this order, stopping for my answer where marked:
1. Ask me any open questions in docs/DECISIONS.md and the proposed decisions (D6-D10),
   in one message, with your recommendation for each. STOP and wait for my answers. Update docs/DECISIONS.md.
2. Check the prerequisites in PREREQUISITES.md that you can check yourself (commands, versions, podman machine
   arm64, the embedder and reranker endpoints on the GPU box over HTTP, the portal and its Solr, network to the
   gateway and registries). Do not read .env values: only check that
   the variables are set. Report a table: item, status, how checked, what I must do. STOP for missing items.
3. Run `uv run python eval/run_eval.py --self-test` and report the result.
4. RHOKP discovery (the portal is running; scope D15): RHOKP_SOLR_URL is the base /solr path with three cores:
   portal (527,666 docs), portal-protected (527,666), portal-rag (634,129, likely pre-chunked). Compare all three:
   fields, full solution text vs snippets, chunking (size, boundaries, metadata), and how portal-protected differs
   from portal. Check whether portal-rag is the MCP index tested in D11 (360,896 chunks, no solutions). Recommend
   which core to ingest from and whether portal-rag's chunks are usable as they are. Then find how
   to enumerate KB solutions, KB articles and documentation, the fields that give kind, product, version and date,
   and how solution sections (issue, environment, root cause, diagnostic steps, resolution) map to Solr fields
   (D14). Also the HTML structure of a documentation title (sections, procedures, code blocks). Use 3 real examples
   of each. The portal MCP search is already tested (D11); only check whether /mcp/product exists and list its
   tools with one sample call. Write
   docs/DISCOVERY.md with what you found, what is uncertain, and a proposed normalized-doc mapping
   (DESIGN.md section 2). STOP and show me a summary.
5. Propose the phase 1 plan (repo layout, the eval adaptation, golden set per D4: cases from KB documents with
   eval/gen_cases.py and support scenarios drafted with me, dev/test split). STOP for approval.

Then continue phase by phase as in DESIGN.md section 9. At the end of every phase: show the eval numbers (dev, and
the baseline comparison), what changed, open risks, and the plan for the next phase. Wait for my go.

When you are unsure, ask. When you see a better way than the design, propose it with the evidence you have.
```

From the CLI you can also start with it directly: `claude "$(cat kickoff.txt)"` (see RUNBOOK_CLI.md).

## Short follow-up prompts that work well

- `Run the dev eval with 3 runs against the last baseline and explain every regressed turn from its trace.`
- `Before you change <component>, show me the plan: files, the change, the test, the expected metric move.`
- `Draft 15 support scenarios as golden cases with me; mark them status = "draft"; show me the list to verify.`
- `Generate 20 draft cases from KB solutions of <product> with eval/gen_cases.py; include 5 near-miss cases
   (same symptom, other version or setup) to test the selector.`
