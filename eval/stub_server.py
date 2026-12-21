"""A stub of the assistant API (docs/API_CONTRACT.md) and of an OpenAI-compatible judge, for the harness self-test
(`run_eval.py --self-test`) and for trying gen_cases.py without services. Canned, deterministic answers; stdlib only.

Run alone:  python eval/stub_server.py 8000   (then: ASSISTANT_URL=http://localhost:8000 run_eval.py ...)
"""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KB = "https://kb.example.com"
SESSIONS: dict[str, dict] = {}


def chat(req: dict) -> dict:
    sid, text = req["session_id"], req["text"]
    st = SESSIONS.setdefault(sid, {"topic": None})
    m = re.match(r"eval-.+-(\d+)-[0-9a-f]+$", sid)
    run = int(m.group(1)) if m else 1
    screen = req.get("screen_text")
    if screen:
        st["topic"] = "exampletool sync token expired"
    follow = bool(st["topic"]) and not screen
    doc = "solutions/1001"
    if "anything else" in text.lower():  # unstable on purpose: another source in run 2
        doc = "solutions/1001" if run == 1 else "solutions/1002"
    dropped = 1 if "drop" in text.lower() else 0
    return {
        "speech": "Renew the sync token. The details and sources are in the chat.",
        "chat": f"1. Run `exampletool token renew --app exampleapp`\n\nSource: {KB}/{doc}/index.html",
        "match": "exact",
        "sources": [{"doc_id": doc, "url": f"{KB}/{doc}/index.html", "title": "ExampleApp sync token expired"}],
        "trace": {
            "kb_version": "stub",
            "plan": {
                "action": "search",
                "query": st["topic"] or text,
                "product": "ExampleApp",
                "version": "2.3",
                "intent": "troubleshoot",
                "follow_up": follow,
            },
            "search": {
                "queries": [st["topic"] or text],
                "filters": {},
                "candidates": [{"doc_id": "solutions/1001", "score": 0.9}, {"doc_id": "solutions/1002", "score": 0.8}],
            },
            "selection": {"selected": [doc], "match": "exact"},
            "verify": {
                "checked": 1,
                "failed_first": dropped,
                "repaired": 0,
                "dropped": dropped,
                "dropped_items": ["exampletool magic"] if dropped else [],
            },
            "timings": {"total": 0.01},
            "errors": [],
        },
    }


def completion(req: dict) -> dict:
    """Judge or case generator: answers JSON depending on what is asked."""
    user = req["messages"][-1]["content"]
    if '"key_facts"' in user:
        bad = "cheese" in user
        content = json.dumps(
            {
                "score": 2 if bad else 5,
                "pass": not bad,
                "missing_facts": ["the moon is cheese"] if bad else [],
                "wrong_claims": [],
            }
        )
    else:  # gen_cases
        content = "Sure: " + json.dumps(
            {
                "question": "ExampleApp sync says token expired, how do I fix it?",
                "screen": "$ exampletool sync start\nError: token expired",
                "facts": ["renew the token with exampletool token renew"],
                "near_miss": "ExampleApp 1.0 on the built-in store says token expired",
                "product": "ExampleApp",
                "version": "2.3",
            }
        )
    return {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/v1/chat":
            self._send(200, chat(req))
        elif self.path == "/v1/search":
            ids = ["solutions/1002", "solutions/1001"] if "token" in req.get("query", "") else ["solutions/1002"]
            self._send(200, {"results": [{"doc_id": i} for i in ids], "filters": {}, "notes": []})
        elif self.path.endswith("/chat/completions"):
            self._send(200, completion(req))
        else:
            self._send(404, {"error": "unknown path"})

    def do_DELETE(self):
        SESSIONS.pop(self.path.rsplit("/", 1)[-1], None)
        self._send(204)

    def do_GET(self):
        self._send(200, {"ok": True})

    def log_message(self, *a):  # quiet
        pass


def serve(port: int):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return server, server.server_address[1]


if __name__ == "__main__":
    srv, p = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
    print(f"stub on http://127.0.0.1:{p}")
    srv.serve_forever()
