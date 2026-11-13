"""One fake openai-compatible model server for the tests that run a sync.

``hrono serve`` talks to it over real HTTP for every model a sync uses: the
embedding model, and the condense, brief, upper and judge text models. What it
answers is fixed and cheap; what it COUNTS is the point, because a sync that
changed nothing must make no call and a sync that changed a file must make
exactly the calls the change earns.

A text model is told apart by its upstream name (``FakeModels.CONDENSE`` and
the rest), so a test registers one model per role and reads ``calls`` per
role.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler

from tests.stub_server import serving

DIMS = 24
EMBED = "fake-embed"
CONDENSE = "fake-condense"
BRIEF = "fake-brief"
UPPER = "fake-upper"
JUDGE = "fake-judge"
_ROLES = {CONDENSE: "condense", BRIEF: "brief", UPPER: "upper", JUDGE: "judge"}


class FakeModels:
    """What the server answers and counts; shared with the handler."""

    def __init__(self) -> None:
        self.verdict = "none"  # what the judge says
        self.talk_back = False  # a brief that answers the caller, not the task
        self.calls: Counter[str] = Counter()
        self.embedded: list[str] = []  # every text it was asked to embed
        self._lock = threading.Lock()

    def total(self) -> int:
        """Text-model calls so far (embeddings are counted apart)."""
        return sum(self.calls.values())

    def reset(self) -> None:
        with self._lock:
            self.calls.clear()
            self.embedded.clear()

    def count(self, role: str) -> None:
        with self._lock:
            self.calls[role] += 1

    def embed(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            self.embedded.extend(texts)
        return [vector(text) for text in texts]

    def answer(self, model: str, prompt: str) -> str:
        role = _ROLES.get(model, "other")
        self.count(role)
        if role == "judge":
            return self.verdict
        if role == "condense":
            return f"Condensed. {_tail(prompt)}"
        if self.talk_back:
            return "There's no task here: paste the file and I'll summarise it."
        digest = hashlib.sha256(prompt.encode()).hexdigest()[:8]
        return (
            "# What this topic holds\n\nThis topic covers "
            f"{_tail(prompt, 120)} (written from input {digest})."
        )


def _tail(text: str, size: int = 300) -> str:
    return re.sub(r"\s+", " ", text[-size:]).strip()


def vector(text: str) -> list[float]:
    """A bag of hashed words, unit length: texts that share words are close."""
    out = [0.0] * DIMS
    for word in re.findall(r"[a-z]{3,}", text.lower()):
        slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % DIMS
        out[slot] += 1.0
    norm = math.sqrt(sum(x * x for x in out)) or 1.0
    return [x / norm for x in out]


def _handler(models: FakeModels) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, payload: object) -> None:
            raw = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:  # noqa: N802 - the connection check
            self._send({"object": "list", "data": [{"id": EMBED}]})

        def do_POST(self) -> None:  # noqa: N802
            body = json.loads(
                self.rfile.read(int(self.headers["Content-Length"]))
            )
            if self.path.endswith("/embeddings"):
                texts = body["input"]
                vectors = models.embed(
                    [texts] if isinstance(texts, str) else list(texts)
                )
                self._send(
                    {
                        "object": "list",
                        "model": body["model"],
                        "data": [
                            {"object": "embedding", "index": i, "embedding": v}
                            for i, v in enumerate(vectors)
                        ],
                        "usage": {"prompt_tokens": 1, "total_tokens": 1},
                    }
                )
                return
            text = models.answer(
                str(body["model"]), str(body["messages"][-1]["content"])
            )
            self._send(
                {
                    "id": "fake",
                    "object": "chat.completion",
                    "model": body["model"],
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": text},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 10,
                        "completion_tokens": 5,
                        "total_tokens": 15,
                    },
                }
            )

        def log_message(self, *args: object) -> None:
            return

    return Handler


@contextmanager
def fake_models() -> Iterator[tuple[str, FakeModels]]:
    """Serve a ``FakeModels`` on a free port; yield its endpoint and it."""
    models = FakeModels()
    with serving(_handler(models)) as base:
        yield f"{base}/v1", models
