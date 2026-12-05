"""표준 라이브러리 http.server 기반 데모 UI + /api/ask + /api/matrix."""
from __future__ import annotations
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from .rag import SpecTrace

PAGE = """<!doctype html><meta charset="utf-8"><title>SpecTrace</title>
<body style="font-family:sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem">
<h1>SpecTrace</h1><p>요구사항↔테스트 추적 질의 (근거 인용, 근거 없으면 기권)</p>
<form onsubmit="go(event)"><input id="q" style="width:75%;padding:.5rem" placeholder="예: FR-03은 어떤 테스트로 검증되나?">
<button>질문</button></form><pre id="out" style="white-space:pre-wrap"></pre>
<script>
async function go(e) {
  e.preventDefault();
  const r = await fetch("/api/ask?q=" + encodeURIComponent(q.value));
  const j = await r.json();
  out.textContent = j.text + "\\n\\n" +
    (j.abstained ? "(기권)" : "근거: " + j.citations.map(c => c.ref).join(", "));
}
</script>"""


def make_handler(mate: SpecTrace):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/api/ask":
                q = parse_qs(u.query).get("q", [""])[0]
                body = json.dumps(mate.ask(q).to_dict(), ensure_ascii=False)
                ctype = "application/json"
            elif u.path == "/api/matrix":
                body = json.dumps({"uncovered": mate.matrix.uncovered,
                                   "unlinked_tcs": mate.matrix.unlinked_tcs,
                                   "coverage": mate.matrix.coverage}, ensure_ascii=False)
                ctype = "application/json"
            else:
                body, ctype = PAGE, "text/html"
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    return H


def serve(mate: SpecTrace, port: int = 8000) -> None:
    print(f"SpecTrace on http://127.0.0.1:{port}")
    # 네트워크에 서비스로 공개하지 않는 로컬 학습 UI다. CLI처럼 메모리의 같은 인덱스와 추적표를 사용한다.
    HTTPServer(("127.0.0.1", port), make_handler(mate)).serve_forever()
