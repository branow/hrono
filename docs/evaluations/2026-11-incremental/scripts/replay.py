"""E1 replay: sync one stored step again, on copies, with the real judge.

Usage: python3 replay.py <step> <on|off> <out-dir>
           [--judge real|fake|fake-minor]

Takes ``~/hrono-incremental/db/step-<N-1>.db`` and the pin repository, both
only by copy, moves the copy's pin to the step's commit, points the copy's
source at the pin copy (``hrono sources set``: hrono's git environment drops
``GIT_CONFIG_GLOBAL``, so an ``insteadOf`` rewrite never applies) and runs
``hrono tree sync streamlink`` against a server started on the copy. After
the sync it checks that ``source_state`` holds the step's commit and exits
with an error otherwise, so a sync to the wrong commit is never measured.

- condense, brief and brief-upper (every model but the judge) are re-pointed at
  a fake openai-compatible server in this process. Its condense answer is the
  text it was given (cut), so the judge reads the code, not canned text; its
  brief answer is one fixed paragraph. Calls are counted, nothing is paid.
- the judge is the stored one (haiku through claude-code) unless ``--judge
  fake``, which answers ``none``, or ``fake-minor``, which answers ``minor``;
  both cost nothing (a dry run of this script).
- ``off`` patches ``mechanical.same`` to say no, so the judge decides alone;
  ``on`` is the shipped gate. The patch lives in the server's command line,
  not in the product.

Writes ``<out-dir>/step<N>-<on|off>/result.json``: calls per role, the judge's
cost from hrono's price table, the verdict log with the gate that decided,
and the diffs of up to thirty ``mechanical`` verdicts for a hand check.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
WORK = Path("~/hrono-incremental").expanduser()
PLAN = REPO / "docs/evaluations/2026-11-incremental/steps-plan.tsv"
TREE = "streamlink"
SOURCE = "streamlink"
PIN = "/Users/orest/hrono-incremental/pin.git"
CALLS: dict[str, int] = {}


class Fake(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model = body.get("model", "")
        text = str(body["messages"][-1]["content"])
        CALLS[model] = CALLS.get(model, 0) + 1
        if model == "haiku":
            answer = text[-3000:]
        elif model.startswith("haiku-judge"):
            answer = "minor" if model.endswith("minor") else "none"
        else:
            answer = "This topic holds the files shown; read them for detail."
        raw = json.dumps(
            {
                "id": "x",
                "object": "chat.completion",
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": answer},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": len(text) // 4,
                    "completion_tokens": len(answer) // 4,
                    "total_tokens": (len(text) + len(answer)) // 4,
                },
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802 - the connection check lists models
        raw = json.dumps({"object": "list", "data": [{"id": "fake"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args: object) -> None:
        return


def hrono(env: dict[str, str], *args: str, stdin: str | None = None) -> str:
    done = subprocess.run(
        ["uv", "run", "-q", "--project", str(REPO), "hrono", *args],
        env=env,
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode:
        sys.exit(f"hrono {' '.join(args)} failed:\n{done.stdout}{done.stderr}")
    return done.stdout


def step_commit(step: int) -> str:
    for line in PLAN.read_text().splitlines()[1:]:
        fields = line.split("\t")
        if int(fields[0]) == step:
            return fields[1]
    sys.exit(f"no step {step}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("step", type=int)
    parser.add_argument("gate", choices=["on", "off"])
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--judge", choices=["real", "fake", "fake-minor"], default="real"
    )
    args = parser.parse_args()

    out = args.out.expanduser().resolve() / f"step{args.step}-{args.gate}"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    pin = out.parent / "pin.git"
    if not pin.exists():
        subprocess.run(
            ["rsync", "-a", "--exclude", "._*", f"{PIN}/", f"{pin}/"],
            check=True,
        )
    subprocess.run(
        ["git", "-C", str(pin), "update-ref", "refs/heads/master"]
        + [step_commit(args.step)],
        check=True,
    )
    start = WORK / "db" / f"step-{args.step - 1:02d}.db"
    shutil.copyfile(start, out / "hrono.db")
    base = sqlite3.connect(out / "hrono.db")
    last_call = base.execute(
        "select coalesce(max(id), 0) from llm_calls"
    ).fetchone()[0]
    last_verdict = base.execute(
        "select coalesce(max(id), 0) from update_log"
    ).fetchone()[0]
    base.close()

    fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    fake_url = f"http://127.0.0.1:{fake.server_port}/v1"

    env = {
        k: v
        for k, v in os.environ.items()
        if k != "CLAUDECODE" and not k.startswith("CLAUDE_CODE")
    }
    env.update(
        HRONO_HOME=str(out / "home"),
        HRONO_DB=str(out / "hrono.db"),
    )
    issued = hrono(env, "admin", "reset-token", "admin")
    token = next(
        line.split("token:", 1)[1].strip()
        for line in issued.splitlines()
        if line.strip().startswith("token:")
    )
    port = 18000 + args.step * 2 + (args.gate == "off")
    patch = (
        "import hrono.summarize.mechanical as m; m.same = lambda *a: False; "
        if args.gate == "off"
        else ""
    )
    server = subprocess.Popen(
        [
            "uv",
            "run",
            "-q",
            "--project",
            str(REPO),
            "python",
            "-c",
            patch + "from hrono.cli import app; app()",
            "serve",
            "--key-file",
            str(WORK / "hrono.key"),
            "--db",
            str(out / "hrono.db"),
            "--port",
            str(port),
        ],
        env=env,
        stdout=(out / "serve.log").open("w"),
        stderr=subprocess.STDOUT,
    )
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(120):
            try:
                urllib.request.urlopen(url + "/ui/login", timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        snap = sqlite3.connect(out / "hrono.db")
        keep = sqlite3.connect(out / "before.db")
        snap.backup(keep)
        keep.close()
        snap.close()
        hrono(
            env, "profile", "add", "replay", "--server", url, "--token", token
        )
        hrono(
            env,
            "connections",
            "set",
            "fake",
            "-f",
            "-",
            stdin=json.dumps(
                {
                    "name": "fake",
                    "provider": "openai-compatible",
                    "endpoint": fake_url,
                    "auth": {"method": "none"},
                }
            ),
        )
        hrono(
            env,
            "sources",
            "set",
            SOURCE,
            "-f",
            "-",
            stdin=json.dumps(
                {
                    "name": SOURCE,
                    "type": "git",
                    "url": str(pin),
                    "auth": {"method": "none"},
                }
            ),
        )
        # the upstream names stay the stored ones: a brief is stale when its
        # model's upstream name or params change, and every one would be
        roles = {
            "condense": "haiku",
            "brief": "sonnet",
            "brief-upper": "sonnet",
        }
        if args.judge != "real":
            roles["judge"] = (
                "haiku-judge-minor"
                if args.judge == "fake-minor"
                else "haiku-judge"
            )
        for role, model in roles.items():
            hrono(
                env,
                "models",
                "set",
                role,
                "-f",
                "-",
                stdin=json.dumps(
                    {
                        "name": role,
                        "kind": "text",
                        "connection": "fake",
                        "model": model,
                        "role": role,
                        "params": {},
                        "price": None,
                    }
                ),
            )
        said = hrono(env, "tree", "sync", TREE)
        print(said.strip())
        job = next(
            word
            for line in said.splitlines()
            for word in line.split()
            if word.startswith("job_")
        ).strip(".,;:")
        watched = hrono(env, "jobs", "watch", job)
        (out / "watch.txt").write_text(watched)
        report = hrono(env, "jobs", "get", job)
        (out / "job.txt").write_text(report)
        print(report[-1500:])
    finally:
        server.terminate()
        server.wait(timeout=30)
        fake.shutdown()
    check_commit(out, args.step)
    summarise(out, last_call, last_verdict, args)


def check_commit(out: Path, step: int) -> None:
    """Fail unless the sync left ``source_state`` at the step's commit."""
    db = sqlite3.connect(f"file:{out / 'hrono.db'}?mode=ro", uri=True)
    row = db.execute(
        "select version from source_state where source = ?", (SOURCE,)
    ).fetchone()
    db.close()
    held = row[0] if row else None
    want = step_commit(step)
    print(f"source_state {SOURCE}: {held} (step {step}: {want})")
    if held != want:
        sys.exit(
            f"the sync ended at {held}, not step {step}'s commit {want}: "
            "its numbers measure the wrong steps"
        )


def summarise(
    out: Path, last_call: int, last_verdict: int, args: argparse.Namespace
) -> None:
    sys.path.insert(0, str(REPO / "src"))
    from hrono.usage.prices import price_for

    db = sqlite3.connect(f"file:{out / 'hrono.db'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    roles: dict[str, dict[str, float]] = {}
    for row in db.execute(
        "select role, upstream_model, input_tokens i, output_tokens o, "
        "cache_read_tokens cr, cache_creation_tokens cw from llm_calls "
        "where id > ?",
        (last_call,),
    ):
        entry = roles.setdefault(row["role"], {"calls": 0, "usd": 0.0})
        entry["calls"] += 1
        price = price_for(row["upstream_model"])
        if price and row["role"] == "judge":
            entry["usd"] += price.cost(
                row["i"] or 0, row["o"] or 0, row["cr"] or 0, row["cw"] or 0
            )
    gates: dict[str, int] = {}
    for row in db.execute(
        "select verdict, gate, count(*) n from update_log where id > ? "
        "group by 1, 2 order by 1, 2",
        (last_verdict,),
    ):
        gates[f"{row['verdict']}/{row['gate'] or '-'}"] = row["n"]
    sample = mechanical_sample(db, out, last_verdict)
    result = {
        "step": args.step,
        "gate": args.gate,
        "judge": args.judge,
        "calls": roles,
        "verdicts": gates,
        "sample": sample,
    }
    (out / "result.json").write_text(json.dumps(result, indent=2))
    print(
        json.dumps({k: v for k, v in result.items() if k != "sample"}, indent=2)
    )


def mechanical_sample(
    db: sqlite3.Connection, out: Path, last_verdict: int
) -> list[dict[str, object]]:
    """Up to thirty mechanical verdicts, each with the diff behind it.

    The files a brief was written from come from the copy taken before the
    sync (``before.db``); the new ones from the synced copy.
    """
    before = sqlite3.connect(f"file:{out / 'before.db'}?mode=ro", uri=True)
    before.row_factory = sqlite3.Row

    def text(hashes: list[str]) -> str:
        return "".join(
            bytes(
                db.execute(
                    "select body from contents where content_hash = ?", (h,)
                ).fetchone()["body"]
            ).decode("utf-8", "replace")
            for h in hashes
        )

    found: list[dict[str, object]] = []
    for row in db.execute(
        "select node_id, gate from update_log where verdict = 'mechanical' "
        "and id > ? order by id",
        (last_verdict,),
    ):
        old = json.loads(
            before.execute(
                "select files from briefs where node_id = ?", (row["node_id"],)
            ).fetchone()["files"]
        )
        new = json.loads(
            db.execute(
                "select files from briefs where node_id = ?", (row["node_id"],)
            ).fetchone()["files"]
        )
        new_by_path = {e["path"]: e for e in new.values()}
        for entry in old.values():
            fresh = new_by_path.get(entry["path"])
            if fresh is None or fresh["file"] == entry["file"]:
                continue
            diff = list(
                difflib.unified_diff(
                    text(entry["file"]).splitlines(),
                    text(fresh["file"]).splitlines(),
                    "before",
                    "after",
                    lineterm="",
                    n=1,
                )
            )
            found.append(
                {
                    "node": row["node_id"],
                    "gate": row["gate"],
                    "path": entry["path"],
                    "diff": diff[:60],
                }
            )
            break
        if len(found) == 30:
            break
    return found


if __name__ == "__main__":
    main()
