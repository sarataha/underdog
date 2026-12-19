# Why not a bigger model

**Question:** would a larger general model do the job without fine-tuning, and does FP8 make it cheaper to serve?

**Setup:** Qwen3.8-27B in place of the production model on the same GPU, once in BF16 and once from Qwen's FP8 checkpoint, on vLLM v0.35. Each ran twice: on vLLM's defaults, and on the recommended setup from vLLM's [Qwen3.8-27B recipe](https://github.com/vllm-project/vllm/blob/main/recipes/models/Qwen/Qwen3.8-27B.yaml) for this GPU (`VLLM_ROCM_USE_AITER=1`, `VLLM_USE_RUST_FRONTEND=1`, `--attention-backend ROCM_AITER_FA`, and `--kv-cache-dtype fp8` for FP8). The recipe covers FP8 only; BF16 got the same settings without the FP8 KV cache. Load: chat-shaped, 512 tokens in and 256 out, 1 to 256 users. Accuracy: Banking77 zero-shot with the same prompt Claude gets, scored with greedy decoding (`--temperature 0`).

## Results

Output tokens per second, all users together:

| Users | BF16, defaults | BF16, recommended | FP8, defaults | FP8, recommended |
|---|---|---|---|---|
| 1 | 63 | 66 | 33 | 83 |
| 4 | 198 | 205 | 117 | 301 |
| 16 | 627 | 650 | 409 | 940 |
| 32 | 1,037 | 1,053 | 711 | 1,437 |
| 64 | 1,464 | 1,475 | 1,130 | 1,946 |
| 128 | 1,776 | 1,830 | 1,539 | 2,264 |
| 256 | 2,004 | 2,078 | 1,779 | 2,461 |

| | BF16, defaults | BF16, recommended | FP8, defaults | FP8, recommended |
|---|---|---|---|---|
| Banking77, greedy | 77.21% | 77.14% | 77.11% | 77.01% |
| KV cache | 723,529 tokens | 722,358 tokens | 839,680 tokens | 1,016,149 tokens |

- On the recommended setup FP8 is the fastest at every load: 25% above BF16 for one user and 18% at 256 users, with the same accuracy and 21 GiB less memory for weights (55.8 GiB in BF16, 34.7 GiB in FP8).
- On vLLM's defaults FP8 was the slowest: its default FP8 kernel has no tuned config for this model on this GPU. The recommended setup switches FP8 to AMD's own kernel. BF16 gains at most 5%.
- All four score within 0.2 points. Zero-shot, the 27B model is below Claude (84.71%) and well below the [fine-tuned 4B model](../fine-tuning/) (93.83%).
- The model's default sampling (temperature 1.0) moves a single run by about 2 points: the same BF16 setup scored 75.10% sampled and 77.14% greedy. The sampled runs are kept in `results/` as `accuracy-<setup>.json`; the greedy ones end in `-greedy`.

Raw output is in [`results/`](results/): the load test per user count, the accuracy summaries, and every scored answer (`zcat answers-fp8-recommended-greedy.jsonl.gz`).

## Rerun

Suspend Flux's `flux-system` and `serving` Kustomizations and scale `models/qwen35-4b` to 0 first, then:

```sh
sed "s|MODEL|Qwen/Qwen3.8-27B|" experiments/large-model/vllm.yaml | kubectl apply -f -   # or Qwen/Qwen3.8-27B-FP8
# recommended setup:
kubectl -n models set env deploy/large VLLM_ROCM_USE_AITER=1 VLLM_USE_RUST_FRONTEND=1
kubectl -n models patch deploy large --type=json -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--attention-backend=ROCM_AITER_FA"}]'
# FP8 only, also: {"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kv-cache-dtype=fp8"}
kubectl -n loadtest cp experiments/large-model/chat-sweep.sh bench:/work/chat-sweep.sh
kubectl -n loadtest exec bench -- env TAG=bf16 sh /work/chat-sweep.sh
kubectl -n models port-forward svc/large 8001:8000 &
uv run python -m underdog.score --model hosted_vllm/large --api-base http://localhost:8001/v1 --prompt labels --temperature 0
```

Then delete the `large` Deployment and Service and resume Flux.
