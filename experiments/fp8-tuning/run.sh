#!/bin/sh
# Builds the tuning script from vLLM v0.35.0 plus tune.patch, then starts the tuning pod.
# Usage: sh run.sh [extra tuner args, e.g. --batch-size 64]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
curl -sfL -o "$work/tune.py" \
  https://raw.githubusercontent.com/vllm-project/vllm/v0.35.0/benchmarks/kernels/benchmark_w8a8_block_fp8.py
(cd "$work" && patch -s tune.py < "$here/tune.patch")
kubectl -n models create configmap fp8-tune-script --from-file=tune.py="$work/tune.py" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n models delete pod fp8-tune --ignore-not-found
sed "s|value: \"\"|value: \"$*\"|" "$here/tune.yaml" | kubectl apply -f -
