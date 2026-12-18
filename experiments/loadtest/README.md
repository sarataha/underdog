# Load test

**Question:** how much traffic does one GPU take, and what runs out first?

**Setup:** `vllm bench serve` from pods inside the cluster, sending every Banking77 test message (about 41 tokens in, 5 out) at 1 to 2,048 requests in flight, straight to vLLM and through the gateway.

## Results

| Path | Peak requests/s | p95 at peak | GPU cost / 1k at peak |
|---|---|---|---|
| vLLM direct | ~600 | 4 s | $0.0009 |
| Gateway, 1 pod | 44 | 0.37 s | $0.013 |
| Gateway, 4 pods | ~157 | 1.6 s | $0.0035 |
| Gateway, 8 pods | ~255 | 1.2 s | $0.0022 |

- One LiteLLM worker is CPU-bound at about 44 requests/s, so the gateway saturates before the GPU. Pods now run one worker each and scale on CPU, 2 to 12, sharing limits through Redis.
- vLLM's scheduler runs on one CPU core, which is full at ~600 requests/s while the GPU waits. The LoRA adapter costs about 24% of that.
- The vLLM row needed four load generators in parallel; one could not saturate it.

## Rerun

```sh
uv run python experiments/loadtest/prompts.py > experiments/loadtest/prompts.jsonl
kubectl create namespace loadtest
kubectl -n loadtest create configmap loadtest-prompts --from-file=prompts.jsonl=experiments/loadtest/prompts.jsonl
kubectl -n loadtest create secret generic loadtest-key --from-file=key=<app key file>
kubectl apply -f experiments/loadtest/bench.yaml
kubectl -n loadtest cp experiments/loadtest/sweep.sh bench:/work/sweep.sh
kubectl -n loadtest exec bench -- sh /work/sweep.sh direct    # or: gateway
kubectl delete namespace loadtest && kubectl -n models delete networkpolicy allow-loadtest
```
