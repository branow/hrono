"""A fake OpenAI-compatible server for http_drive.sh: no network, no spend.

Usage: python fake_openai.py PORT CALLS.jsonl

It answers by the upstream model string, which stays as stored (it is part of
each brief's fingerprint, so changing it would rewrite every brief): haiku is
the judge ("major"), opus the insights review (no findings), anything else a
brief. Every call is appended to CALLS.jsonl as {"model": ...}.
"""

import hashlib
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = sys.argv[2]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model = body["model"]
        content = body["messages"][-1]["content"]
        content = content if isinstance(content, str) else json.dumps(content)
        with open(LOG, "a") as f:
            f.write(json.dumps({"model": model}) + "\n")
        tail = content[-700:]
        if model == "haiku":
            text = "major"
        elif model == "opus":
            text = '{"findings": [], "dropped": [], "looked": "nothing"}'
        else:
            text = (
                f"{tail} ({hashlib.sha256(content.encode()).hexdigest()[:8]})"
            )
        out = json.dumps(
            {
                "choices": [
                    {
                        "message": {"role": "assistant", "content": text},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
