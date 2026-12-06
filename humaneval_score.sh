#!/bin/sh
# Score a humaneval_run.py folder. EvalPlus executes the model's code, so this runs it in a podman container with
# no network, a memory and process cap, and only the results folder writable.
#   sh humaneval_score.sh results/<yymmdd>-humaneval-<label>
# Needs: podman, and a Python venv with evalplus==0.3.1 at ./evalplus-venv (python3 -m venv evalplus-venv &&
# evalplus-venv/bin/pip install evalplus==0.3.1). The venv is mounted read-only into a Debian container.
set -e
OUT=$(realpath "${1:?usage: humaneval_score.sh <results folder>}")
HERE=$(cd "$(dirname "$0")" && pwd)
S=$(ls "$OUT"/humaneval/*.jsonl | grep -v -e raw -e eval_results | head -1)
[ -n "$S" ] || { echo "no samples in $OUT/humaneval"; exit 1; }
mkdir -p "$HERE/cache-evalplus"
echo "$(date +%H:%M:%S) scoring $S"
podman run --rm --network none --memory 16g --pids-limit 4096 \
  -v "$HERE/evalplus-venv":"$HERE/evalplus-venv":ro \
  -v "$HERE/cache-evalplus":/cache -e XDG_CACHE_HOME=/cache \
  -v "$OUT":"$OUT" \
  docker.io/library/debian:trixie-slim \
  "$HERE/evalplus-venv/bin/python" -m evalplus.evaluate --dataset humaneval --samples "$S" --parallel 8 \
  2>&1 | grep -vE 'it/s\]|%\|' | tail -12
echo "$(date +%H:%M:%S) done"
