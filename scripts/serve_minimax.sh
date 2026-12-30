#!/usr/bin/env bash
# Run in the MiniMax SGLang environment on the host that sees the same video paths.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
MODEL_PATH="$(realpath -e -- "${MODEL_PATH:-$ROOT/weights/MiniMax-H3}")"
test -d "$MODEL_PATH/Ref2VA/transformer" || { echo 'Missing Ref2VA weights' >&2; exit 1; }
test "$(basename "$MODEL_PATH")" = 'MiniMax-H3' || { echo 'Model folder must end in /MiniMax-H3' >&2; exit 1; }
export HF_HUB_OFFLINE=1
unset PLANNER_BASE_URL PLANNER_API_KEY PLANNER_MODEL OPENAI_API_KEY
mkdir -p "$ROOT/runs/.server"
cd "$ROOT/runs/.server"
exec sglang serve --model-path "$MODEL_PATH" --model-variant ref2va \
  --num-gpus 4 --tp-size 4 --ulysses-degree 1 --encoder-parallel auto \
  --performance-mode speed --host 127.0.0.1 --port "${PORT:-30011}"
