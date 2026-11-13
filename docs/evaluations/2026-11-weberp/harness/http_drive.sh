#!/bin/bash
# Drive webERP syncs through `hrono serve` and the CLI, on a COPY.
#
#   http_drive.sh WORK COPY [COMMIT]
#
# COPY is a folder sync_replay.py left (hrono.db, webERP.git, cache/), e.g. a
# copy of snap-842d073 synced once with the three files that re-diff every
# sync excluded. WORK is replaced by a copy of it. The mirror's master is
# pinned to COMMIT (default 842d073, "no source change"), the `claude`
# connection is pointed at fake_openai.py, and three syncs run: one, a server
# restart, two more. Each prints topics that changed parent, model calls by
# model, and tree_batch's topic_space and baseline.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
W=$1; SRC=$2; COMMIT=${3:-842d073742e0e4ca3479894e9af84f34b153d1e9}
HR=${HRONO:-hrono}; KEY=${KEY_FILE:-$HOME/hrono-weberp/hrono.key}
FP=${FAKE_PORT:-18791}; P=${PORT:-18792}
export HRONO_HOME=$W/home
rm -rf "$W"; cp -R "$SRC" "$W"; rm -f "$W"/hrono.db-shm "$W"/hrono.db-wal
mkdir -p "$HRONO_HOME"
git --git-dir="$W/webERP.git" update-ref refs/heads/master "$COMMIT"
git --git-dir="$W/webERP.git" symbolic-ref HEAD refs/heads/master
sqlite3 "$W/hrono.db" <<SQL
UPDATE registry SET config=json_set(config,'$.url','$W/webERP.git')
 WHERE collection='sources';
UPDATE registry SET config=json('{"name":"claude","provider":"openai-compatible","auth":{"method":"none"},"endpoint":"http://127.0.0.1:$FP/v1"}')
 WHERE collection='connections' AND name='claude';
SQL
TOKEN=$($HR admin reset-token admin --db "$W/hrono.db" | grep -oE '[A-Za-z0-9_-]{30,}' | tail -1)
python3 "$HERE/fake_openai.py" $FP "$W/calls.jsonl" & FAKE=$!
start() {
  (cd "$W" && exec $HR serve --key-file "$KEY" --db "$W/hrono.db" --port $P >>"$W/serve.log" 2>&1) & SRV=$!
  for _ in $(seq 1 120); do curl -sf http://127.0.0.1:$P/health >/dev/null && return; sleep 1; done
  echo "server not up"
}
stop() { kill $SRV; wait $SRV 2>/dev/null; }
flag() { sqlite3 "$W/hrono.db" "select 'topic_space='||topic_space||' baseline='||ifnull(baseline,'null') from tree_batch where tree='weberp'"; }
parents() { sqlite3 "$W/hrono.db" "select child_id||' '||parent_id from node_children order by child_id" > "$1"; }
calls() { if [ -s "$W/calls.jsonl" ]; then sort "$W/calls.jsonl" | uniq -c | tr '\n' ' '; echo; else echo 0; fi; : > "$W/calls.jsonl"; }
one() {
  parents "$W/before"
  id=$($HR tree sync weberp 2>&1 | grep -oE 'job_[0-9a-f]+' | head -1)
  $HR jobs watch "$id" >/dev/null 2>&1
  $HR jobs get "$id" --json | python3 -c "import json,sys; j=json.load(sys.stdin); print(j['status'], 'changed', (j.get('result') or {}).get('changed'))"
  parents "$W/after"
  echo "moved: $(join "$W/before" "$W/after" | awk '$2!=$3{print $1}' | tr '\n' ' ')"
  echo "calls: $(calls)"; flag
}
start
$HR profile add drive --server http://127.0.0.1:$P --token "$TOKEN" >/dev/null
echo "== before"; flag
echo "== sync 1"; one
echo "== restart"; stop; start; flag
echo "== sync 2"; one
echo "== sync 3"; one
stop; kill $FAKE; wait 2>/dev/null
