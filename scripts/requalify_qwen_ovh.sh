#!/bin/bash
# Send Qwen's 237 qualification prompts to OVH in order, then apply the rules offline. Rerun to resume.
# LIVE CALLS. Use --dry-run to check the inputs without sending anything.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
MAIN="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)"   # main checkout: has .venv and cache/, also when run from a worktree
PY="$MAIN/.venv/bin/python"
CACHE="$MAIN/cache/phase3"
[ $# -eq 0 ] || [ "$*" = "--dry-run" ] || { echo "usage: $0 [--dry-run]" >&2; exit 64; }

run() {  # name, dataset, number of prompts
  echo "=== $1: up to $3 calls"
  "$PY" src/eval/paired_language_eval.py --dataset "$2" --cache-path "$CACHE/requal_ovh_$1.jsonl" \
    --provider ovh --model Qwen3.8-27B --max-calls "$3" ${DRY:+--dry-run}
}
DRY="${1:-}"
run plain_pooled     data/qwen_ovh_requal/plain_pooled.jsonl     100
run positive_control data/qwen_ovh_requal/positive_control.jsonl 49
run leak_check       data/g2_leak_check/leak_check.jsonl         48
run parallel_control data/parallel_control_topup/flash_lite.jsonl 40
[ -n "$DRY" ] || "$PY" scripts/requalify_qwen_ovh.py --cache-dir "$CACHE"
