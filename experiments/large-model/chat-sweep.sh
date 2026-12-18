#!/bin/sh
# Chat-shaped load: 512 tokens in, 256 out, one run per concurrency level.
# Usage (inside a bench pod): TAG=bf16 [LEVELS="1 8"] sh chat-sweep.sh
set -eu
out=/work/results/${TAG:?set TAG}
mkdir -p "$out"
for c in ${LEVELS:-1 4 16 32 64 128 256}; do
  n=$((c * 8)); [ "$n" -lt 32 ] && n=32
  echo "== c=$c n=$n"
  vllm bench serve --backend openai-chat --base-url http://large.models.svc:8000 \
    --endpoint /v1/chat/completions --model large --tokenizer Qwen/Qwen3.8-27B \
    --dataset-name random --random-input-len 512 --random-output-len 256 --ignore-eos \
    --num-prompts "$n" --max-concurrency "$c" --seed 0 \
    --extra-body '{"chat_template_kwargs":{"enable_thinking":false}}' \
    --percentile-metrics ttft,tpot,e2el --metric-percentiles 50,95 \
    --save-result --result-dir "$out" --result-filename "c$c.json" 2>&1 |
    grep -E "Failed requests|Request throughput|Output token throughput|P95 TTFT|P50 TPOT|P95 TPOT"
done
