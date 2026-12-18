#!/bin/sh
# Capacity sweep: one vllm bench serve run per concurrency level.
# Usage (inside the bench pod): [LEVELS="1 2"] [TAG=name] sh sweep.sh direct|gateway
set -eu
target=$1
case $target in
  direct) url=http://qwen35-4b.models.svc:8000; auth="" ;;
  gateway) url=http://litellm.gateway.svc:4000; auth="Authorization=Bearer $(cat /secrets/key)" ;;
  *) echo "usage: $0 direct|gateway" >&2; exit 2 ;;
esac
out=/work/results/${TAG:-$target}
mkdir -p "$out"
for c in ${LEVELS:-1 2 4 8 16 32 64 128 256 512}; do
  n=$((c * 20)); [ "$n" -lt 300 ] && n=300; [ "$n" -gt 3080 ] && n=3080
  set -- --backend openai-chat --base-url "$url" --endpoint /v1/chat/completions \
    --model banking77 --tokenizer Qwen/Qwen3.5-4B \
    --dataset-name custom --dataset-path /data/prompts.jsonl --skip-chat-template \
    --num-prompts "$n" --max-concurrency "$c" --temperature 0 \
    --extra-body '{"chat_template_kwargs":{"enable_thinking":false}}' \
    --percentile-metrics ttft,e2el --metric-percentiles 50,95,99 --seed 0 \
    --save-result --result-dir "$out" --result-filename "c$c.json"
  [ -n "$auth" ] && set -- "$@" --header "$auth"
  echo "== $target c=$c n=$n"
  vllm bench serve "$@" 2>&1 | grep -E "Failed requests|Request throughput|P50 E2EL|P95 E2EL|P99 E2EL"
done
