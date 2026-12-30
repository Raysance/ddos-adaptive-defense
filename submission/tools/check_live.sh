#!/usr/bin/env bash
# Smoke test using four ordinary health checks and a private, socket-only Redis.
set -euo pipefail
cd "$(dirname "$0")"
base=../02_基础防御
out=${1:-live-check}
if [ "$(id -u)" -eq 0 ]; then echo "Run as a regular user with sudo access." >&2; exit 2; fi
for cmd in redis-server redis-cli tshark nft ip curl nginx python3; do command -v "$cmd" >/dev/null; done
if ! sudo -n true 2>/dev/null; then sudo -v; fi
if sudo -n ip netns list | grep -Eq '^d9-(server|client|switch)( |$)'; then
    echo "Stop the project lab first." >&2
    exit 2
fi
umask 077
mkdir -- "$out"
work=$(mktemp -d /tmp/d9store.XXXXXXXX)
socket="$work/redis.sock"
started=no
cleanup() {
    if [ "$started" = yes ]; then sudo -n python3 -B "$base/labctl.py" down || true; fi
    if [ -S "$socket" ]; then redis-cli -s "$socket" shutdown nosave >/dev/null || true; fi
    if [ -n "${redis_pid:-}" ]; then kill "$redis_pid" 2>/dev/null || true; wait "$redis_pid" || true; fi
    rm -f -- "$work/redis.sock" "$work/redis.log"
    rmdir -- "$work" || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
redis-server --bind 127.0.0.1 --port 0 --unixsocket "$socket" --unixsocketperm 700 \
    --dir "$work" --save '' --appendonly no --daemonize no >"$work/redis.log" 2>&1 &
redis_pid=$!
for _ in {1..80}; do if [ -S "$socket" ]; then break; fi; sleep .1; done
redis-cli -s "$socket" ping | grep -qx PONG
sudo -n python3 -B "$base/labctl.py" up >"$out/lab.txt"
started=yes
sudo -n ip netns exec d9-server python3 -B live_guard.py --seconds 10 --redis-socket "$socket" \
    >"$out/guard.txt" &
monitor=$!
for _ in {1..100}; do
    if grep -q '^Listening' "$out/guard.txt"; then break; fi
    kill -0 "$monitor"
    sleep .1
done
grep -q '^Listening' "$out/guard.txt"
sleep 2
for _ in 1 2 3 4; do
    sudo -n ip netns exec d9-client curl --noproxy '*' --max-time 2 -fsS \
        -o /dev/null -w '%{http_code}\n' http://10.99.0.30/health >>"$out/health.txt"
    sleep 1
done
wait "$monitor"
sudo -n python3 -B "$base/labctl.py" down
started=no
python3 -B mixed_replay.py --nft-check --redis-socket "$socket" >"$out/mixed-link.txt"
for group in live capture; do
    redis-cli -e -s "$socket" --raw LRANGE "d9:$group" 0 -1 >"$out/$group.jsonl"
done
python3 -B - "$out" <<'PY'
import json
import sys
from pathlib import Path
path = Path(sys.argv[1])
def lines(file):
    return (path / file).read_text().splitlines()
live = list(map(json.loads, lines('live.jsonl')))
capture = list(map(json.loads, lines('capture.jsonl')))
guard = list(map(json.loads, lines('guard.txt')[1:]))
assert [r['second'] for r in live] == list(range(5, 11))
assert [r['second'] for r in capture] == list(range(5, 16))
assert lines('health.txt') == ['200'] * 4
assert all(d['nft_verified'] == 0 for d in guard)
assert live == [dict(second=d['second'], decisions=d['decisions']) for d in guard]
assert all(any(d['decisions'][p] for d in live) for p in ('http', 'syn'))
counts = [sum(item['block'] for items in d['decisions'].values() for item in items) for d in capture]
assert counts == [int(line.split()[-1]) for line in lines('mixed-link.txt')[2:-1]]
print('Live: four HTTP 200 responses, HTTP and SYN observed. Redis:', len(live), 'batches.')
print('Recorded input: Redis:', len(capture), 'batches. Verified nftables entries:', sum(counts))
PY
