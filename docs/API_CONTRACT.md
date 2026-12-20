# API contract (the eval depends on it; change it only together with eval/run_eval.py)

## POST /v1/chat

Request:
```json
{"session_id": "eval-flow-1-run2", "text": "Can you take a look?", "screen_text": "optional: the shared screen as text"}
```
`screen_text` means: the user shares this screen from this turn on (it stays shared until another one is sent or
`"screen_text": ""` stops sharing).

Response:
```json
{
  "speech": "At most two plain sentences.",
  "chat": "Markdown shown in the chat, with Source: lines.",
  "match": "exact | partial | none | no_search",
  "sources": [{"doc_id": "solutions/7131635", "url": "https://.../solutions/7131635", "title": "..."}],
  "trace": {
    "kb_version": "2026-12-01",
    "plan": {"action": "search", "query": "...", "sub_queries": [], "product": "...", "version": "...",
             "intent": "troubleshoot", "follow_up": false},
    "screen": {"error_lines": [3], "signature": "podman x509 certificate signed by unknown authority"},
    "search": {"queries": ["..."], "filters": {"product": "...", "version": "..."},
               "candidates": [{"doc_id": "solutions/7131635", "title": "...", "score": 0.97}]},
    "selection": {"selected": ["solutions/7131635"], "match": "exact", "reason": "..."},
    "verify": {"checked": 4, "failed_first": 1, "repaired": 1, "dropped": 0, "dropped_items": []},
    "timings": {"plan": 0.8, "search": 1.9, "select": 0.9, "answer": 2.4, "verify": 0.01, "total": 6.1},
    "usage": {"prompt_tokens": 0, "completion_tokens": 0},
    "errors": []
  }
}
```

`doc_id` is the URL path without host and without `/index.html` (stable: RHOKP keeps Customer Portal paths).

## POST /v1/search

Request: `{"query": "...", "sub_queries": [], "product": null, "version": null, "kinds": [], "k": 10}`
Response: `{"results": [{"doc_id", "url", "title", "kind", "product", "version", "sections": [{"type", "heading", "text"}],
"scores": {"dense", "sparse", "fused", "rerank"}}], "filters": {...}, "notes": [...]}`

## DELETE /v1/session/{id} — forget a session. GET /v1/session/{id} — its state. GET /health.
