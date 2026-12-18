# Why not a bigger model

**Question:** would a larger general model do the job without fine-tuning, and does FP8 make it cheaper to serve?

**Setup:** Qwen3.8-27B in place of the production model on the same GPU, once in BF16 and once from Qwen's FP8 checkpoint. Banking77 zero-shot with the same prompt Claude gets, and a chat-shaped load of 512 tokens in and 256 out at 1 to 256 users. vLLM ran on its defaults, which leave AMD's optimized kernels (`VLLM_ROCM_USE_AITER`) off; AMD's guide recommends turning them on, so speeds on that setup will differ.

## Results

| | BF16 | FP8 |
|---|---|---|
| Banking77, zero-shot | 77.14% | 77.14% |
| Weights in GPU memory | 55.8 GiB | 34.7 GiB |
| KV cache | 723,529 tokens | 839,680 tokens |
| Tokens/s, 1 user / 256 users | 63 / 2,004 | 33 / 1,779 |

- Zero-shot, the 27B model scores below Claude (84.71%) and well below the [fine-tuned 4B model](../fine-tuning/) (93.83%).
- FP8 kept accuracy and freed memory but was slower at every load on this setup: vLLM v0.35's default FP8 kernels have no tuned config for this model on the MI300X. FP8 speed depends on the kernels the serving stack has for the GPU it runs on, so measure it there.

Raw output is in [`results/`](results/): the load test per user count, the accuracy summaries, and every scored answer (`zcat answers-bf16.jsonl.gz`).

## Rerun

Suspend Flux's `flux-system` and `serving` Kustomizations and scale `models/qwen35-4b` to 0 first, then:

```sh
sed "s|MODEL|Qwen/Qwen3.8-27B|" experiments/large-model/vllm.yaml | kubectl apply -f -   # or Qwen/Qwen3.8-27B-FP8
kubectl -n loadtest cp experiments/large-model/chat-sweep.sh bench:/work/chat-sweep.sh
kubectl -n loadtest exec bench -- env TAG=bf16 sh /work/chat-sweep.sh
kubectl -n models port-forward svc/large 8001:8000 &
uv run python -m underdog.score --model hosted_vllm/large --api-base http://localhost:8001/v1 --prompt labels
```

Then delete the `large` Deployment and Service and resume Flux.
