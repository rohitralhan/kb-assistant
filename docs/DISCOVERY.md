# RHOKP discovery (phase 0, 2026-12-20)

How the portal stores its content, how to enumerate it, and how it maps to the normalized doc (DESIGN.md section 2).
Evidence: read-only Solr and httpd requests from the Mac; raw samples in `data/discovery/` (git-ignored, D23).
No KB text in this file: only IDs, field names, counts, tag values and structure.

## 1. Services

| Item | Found |
|---|---|
| httpd | `RHOKP_URL` (port 8080), HTTP 200. URL paths match the Customer Portal. |
| Solr | `RHOKP_SOLR_URL`, **Solr 10.0.0** (DESIGN said 9.8). Three cores. |
| Snapshot date | Solr index built 2026-12-16 (min/max `timestamp`); newest `lastModifiedDate` 2026-12-16. No image date over HTTP. |
| MCP | `/mcp` (search, D11), `/mcp/product`, `/mcp/security`: all answer `initialize` (server mimcp 0.1.0). |

## 2. The three cores

| | `portal` | `portal-protected` | `portal-rag` |
|---|---|---|---|
| Records (local) | 365,520 | 162,146 | 634,192 (360,896 chunks + 273,295 parents + 1 run record) |
| Kinds | Errata 195,241, Cve 83,324, documentation 82,496, PortalProduct 4,303, page 142, blog 10, resource 4 | **solution 154,458, article 7,688** | documentation, Cve, errata, page chunks; **0 solutions, 2 article chunks** |
| Fields | 68 (product, documentation_version, CVE and errata fields) | **15**: id, doc_id, documentKind, title, heading_h1, heading_h2, main_content, all_content (not stored), url_slug, resourceName, language, lastModifiedDate, timestamp | 38: chunk, chunk_vector, headings, product, product_version, latest, num_tokens, parent_id, ... |
| Text | `main_content`: flat text | `main_content`: flat text | `chunk`: markdown (code fences kept) |

- **`portal` and `portal-protected` are disjoint, split by kind** (365,520 + 162,146 = 527,666). Solutions and articles
  are only in `portal-protected`; documentation only in `portal`. Ingest needs both.
- **Trap:** both cores' `/select` handler has `shards=portal,portal-protected` in its defaults, so every `/select` on
  either core returns the merged 527,666 (`distrib=false` is ignored). Use the **`/query` handler** for per-core
  results. `portal-rag` has no shards default (`/select` is local; it has no `/query`).
- **`portal-rag` is the MCP index of D11:** exactly 360,896 chunks, `ibm-granite/granite-embedding-small-english-r2`,
  max 8,190 tokens. Chunks are 8 to 3,005 tokens (mean 1,080) and **cross section boundaries** (one sample chunk holds
  26 sub-sections). It covers 64,856 documentation parents of 82,496 documentation records.
- **Recommendation:** do not use `portal-rag` chunks. They lack solutions and articles, cross sections (against
  DESIGN 6a), and use another embedder. Ingest from `portal-protected` (solutions, articles) and `portal`
  (documentation).

## 3. Solutions (`portal-protected`, documentKind:solution)

- **Enumerate:** `/portal-protected/query?q=documentKind:solution&fl=id,lastModifiedDate&sort=id asc` with cursorMark.
  `id` = `/solutions/<n>/index.html` (doc_id = `solutions/<n>`). `lastModifiedDate` for change detection.
- **Solr text loses structure:** `main_content` is one flat string. Headings appear only as words, and code blocks,
  list items and numbered steps are gone. `heading_h2` lists the section names.
- **Section names (heading_h2 over all 154,458):** Issue 154,204 | Environment 153,940 | Resolution 153,113 |
  Root Cause 92,051 | Diagnostic Steps 65,812 | Workaround 346 | rare others.
- **HTML page (`RHOKP_URL` + id) keeps the structure:** `<div class="kcs_solution" id="main-content">`; `<h2 id="environment|issue|resolution|root-cause|diagnostic-steps">`;
  `<h3>` sub-headings; `<ul>/<ol>/<li>`; `<pre>` and `<code>`; status `<span class="status verified|unverified">`;
  updated `<time datetime>`.
- **Taxonomy block (HTML only, not in any Solr core):** `<section class="taxonomy-fields">` with labelled rows
  `<strong id="solution-<x>-label">`: SBR, **Product(s)**, Components, Category, Tags. Badges are `a.taxonomy-badge`.
- In-text links point to `https://access.redhat.com/...` with a "This content is not included." span (also for
  documents that are in the snapshot). Map such links to local doc_ids when rendering.
- **Mapping (D14):** h2 id -> section type: environment -> environment, issue -> issue, root-cause -> root_cause,
  diagnostic-steps -> diagnostic, resolution -> resolution, workaround -> resolution (heading kept). Text from the
  HTML, code from `<pre>`, list items kept as steps.

### 3a. Product and version tags (D25 step 1)

10 solutions (OCP 3, RHOAI 2, RHEL 3, "Podman" query 2; ids in `data/discovery/probe_solutions.json`):

| doc_id | Product(s) tag | Version tag | Version in Environment |
|---|---|---|---|
| solutions/5063481 | OpenShift Container Platform | none | none (product only) |
| solutions/5063601 | OpenShift Container Platform | none | x.y.x |
| solutions/5063741 | OpenShift Container Platform | Tags: `ocp_4` | x.y.z+ |
| solutions/7147491 | **missing** | none | major.x |
| solutions/7147534 | GitOps, Pipelines, ODF (env names OCP, ODF) | none | "x.y and higher" |
| solutions/3193492 | Red Hat Enterprise Linux | none | major |
| solutions/3193562 | Red Hat Enterprise Linux | none | none |
| solutions/3193602 | Red Hat Enterprise Linux | none | major |
| solutions/6989092 | Red Hat Ceph Storage (query hit, not Podman) | none | major.x |
| solutions/6989095 | RHEL for x86_64 | none | major.X |

Random sample (seeded) for coverage: **solutions 56/60 (93%) have a Product(s) tag**, 59/60 an Environment
section, 20/60 a tag with a digit (major version only, like `ocp_4`). **Articles 21/30 (70%)** have a Product(s) tag,
2/30 an Environment section. **No source carries minor versions.** The live HTML is the only tag source; no other core
has solution records (`portal` 0, `portal-rag` 0).

Findings: product tags exist and are mostly right, but can be missing or list related products rather than the
platform. Versions exist only in the Environment text, in many forms: major only, `x.y`, `x.y.z+`, `major.x`,
"x.y and higher", lists of majors, or none.

### 3b. Proposed method (D25)

1. **Source tags:** Product(s) badges -> canonical product (alias table). Tags like `ocp_4` / `rhel_8` -> major version only.
2. **Rules on the Environment section:** match the fixed product list (OCP, RHOAI, RHEL, Podman) by name and alias, then
   read the versions next to the match: single (`4.14`), patch (`4.3.10` -> 4.3), open range (`4.20 and higher`,
   `4.3.10+` -> min), wildcard (`3.x`, `8.X` -> major), list (`4 5`, nested list items). Store
   `versions` as a list of `{major, minor|null, op: eq|ge}`.
3. **Small LLM** (gpt-oss-20b, JSON) only for documents where rules found no product or no version, given the
   Environment section and the fixed list only; output must be from the list or "unknown" (code-validated).
4. **"unknown"** stored, never a guess. Each field keeps its source: `tag | rule | llm | unknown`.
5. **Soft version filter:** match -> boost; unknown -> kept; clear mismatch (other major, or range excludes it) ->
   dropped. The answer states the versions the source applies to.
6. **Acceptance:** 100 solutions (stratified over the 4 products) hand-labelled with the user; >= 95% precision for
   product and for version before the filter is switched on. Until then: product filter from tags only, version boost
   off.

## 4. Articles (`portal-protected`, documentKind:article)

- 7,688 records: 7,669 under `/articles/<n>/`, 1 under `/solutions/`, about 18 others (`/support/policy/...`,
  `/security/compliance/...`). Enumerate as for solutions; keep the id as the path.
- HTML: `<div class="kcs_article" id="main-content">`, free structure (own h2s like Overview, Policies, or none;
  some have a table of contents). Taxonomy as for solutions plus "Article Type". Section type: `body`, split by h2/h3.

## 5. Documentation (`portal`, documentKind:documentation)

- 82,496 records, `portal_content_subtype: title`. Fields: `product` (display name, 162 values), `documentation_version`
  (`4.20`, `10`, `current`), `title`, `id` (path), `lastModifiedDate`.
- **Three URL formats:**
  - **Classic book, one page** `.../<product>/<ver>/html-single/<book>/index/index.html`: DocBook-style HTML.
    `div.section`/`div.chapter` with `h2-h4.title`, numbered headings ("2.2.1."), `pre.programlisting language-*`,
    procedures as `div.orderedlist` with title "Procedure" and `li.listitem`, also "Prerequisites" and
    "Verification" titles, `div.admonition note|important|warning`, callouts, tables. A whole book per fetch (0.9-2.5 MB).
  - **Classic book, multi-page** `.../html/...`: the same books split (34 per OCP version). Duplicates html-single.
  - **Topic page** `.../<product>/<ver>/<topic>/index.html`: DITA-style. `h1.topictitle1`, `section.prereq`
    ("Before you begin"), `ol.steps`/`li.step`, `pre.codeblock`, `div.note`; each page also embeds the full navigation
    tree (about 1,400 `<ol>`), which the parser must skip (content is in `#main-content`).
- **Our products:**

| Product (Solr `product`) | Versions (records) | Format |
|---|---|---|
| OpenShift Container Platform | 2, 3.0-3.11, 4.1-4.22, 5.0 (4.20: 146, 5.0: 189) | classic books |
| Red Hat OpenShift | 4.20, 4.21, 4.22, 5.0 (about 10,000-11,000 each) | topic pages, **same content as the OCP books for 4.20+** |
| Red Hat OpenShift AI Self-Managed | 2.16, 2.25, 3.2, 3.3, 3.4, 3.5 | classic books |
| Red Hat Enterprise Linux | 4-9 (books), **10 (4,175 topic pages only)** | both |
| Podman | **no product of its own**: container titles inside RHEL docs; "Red Hat build of Podman Desktop" 0.9-1.3 | both |

## 6. Product life cycle MCP (`/mcp/product`)

Tools: `search_products(name)`, `get_product_by_id(id)`, `list_products(limit, offset)`, `get_operators(first)`,
`list_product_types()`, `list_lifecycle_definitions()`. Sample: `search_products("OpenShift AI")` -> "Red Hat
OpenShift AI Self-Managed" (score 1.0, former names listed); `get_product_by_id` -> every version with phase dates,
support type (Full Support, End of life), OpenShift compatibility. No session header needed.
Use: the known product and version list for the alias table, the planner check and the "newest version" default.

## 7. Proposed normalized doc

```
{doc_id: "solutions/<n>" | "articles/<n>" | "documentation/en-us/<product>/<ver>/html-single/<book>",
 url, kind: solution|article|documentation, title,
 products: [canonical], versions: [{major, minor, op}], meta_source: {product: tag|rule|llm|unknown, version: ...},
 updated (lastModifiedDate), kb_version ("2026-12-16", Solr index date), access: public|subscriber (core),
 status: verified|unverified|null (solutions), tags[], components[], category,
 sections: [{sid, type, heading, path[], text, code[]}]}
```

| Field | Solution / article | Documentation |
|---|---|---|
| doc_id, url | Solr `id` minus `/index.html`; url = `RHOKP_URL` + id | same |
| title | Solr `title` | Solr `title` |
| products | D25 (tag -> rules -> LLM -> unknown) | Solr `product` via alias table |
| versions | D25 | Solr `documentation_version` (`current` -> resolved from life cycle MCP) |
| updated | Solr `lastModifiedDate` | same |
| access | `subscriber` (portal-protected) | `public` |
| sections | HTML h2 ids (3) / h2-h3 (4) | book: section and chapter tree; topic: one section per topic, prereq + steps |

## 8. Uncertain

- No explicit subscription flag found in HTML (release note 1.2.13). The core itself (`portal-protected`) is used as
  the flag; to be confirmed.
- kb_version: Solr index date, not the image tag. The user can give the image tag if preferred.
- Classic book vs topic pages for OCP 4.20+: same content assumed from titles; not compared text by text.
- 2-3 article/solution paths outside `/articles/` and `/solutions/` (policy pages): keep as articles.

## 9. Decisions (approved by the user 2026-12-20, D26)

1. HTML from httpd for all content; Solr only for enumeration and metadata (D14 allows this when Solr loses structure).
2. Do not use `portal-rag` chunks.
3. OCP docs: classic html-single books (skip html-multi and the "Red Hat OpenShift" topic pages). An OCP version
   without a book falls back to its topic pages. RHEL 10 from topic pages (no books exist). Two doc parsers:
   DocBook books and DITA topics.
4. Doc versions in the subset: versions not "End of life" in the life cycle MCP, plus RHEL 8-10.
5. Podman: solutions tagged RHEL or OCP that name podman in Environment, title or tags, plus solutions tagged
   Podman Desktop; docs: RHEL container titles and Podman Desktop.
6. Fetch every solution page once (local httpd, about 30 ms each, at most 5 concurrent requests), cache the raw HTML
   under `data/` (git-ignored), parse offline, then keep the four products. A Solr text prefilter would miss documents.
