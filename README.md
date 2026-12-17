# underdog

A small open model, fine-tuned for one job, against a frontier model at that job.

**Job:** sort online-banking customer messages into 77 intents ([Banking77](https://huggingface.co/datasets/PolyAI/banking77)).
**Hardware:** one AMD MI300X.

## Results

Full test split, 3,080 messages.

| Model | Accuracy | Cost / 1k requests | Latency p50 / p95 |
|---|---|---|---|
| Claude Sonnet 5.5, zero-shot | 84.71% | $2.11 | 0.88 s / 2.88 s |
| Qwen3.5-4B + LoRA on vLLM | **93.73%** | **$0.020** | **0.27 s / 0.38 s** |

- Self-hosted cost is GPU time at $1.99/hour, at 8 concurrent requests. At 128 it drops to $0.003 per 1k.
- A dedicated GPU bills even when idle: below about 950 requests per hour, the API is cheaper.
- Published reference: fine-tuned BERT 93.66%.

## Quickstart

```sh
uv sync
uv run python -m underdog.data     # download Banking77, verify SHA-256
uv run pytest
uv run python -m underdog.score --model anthropic/claude-sonnet-5-5   # needs ANTHROPIC_API_KEY
```

## Train and serve (GPU machine)

```sh
python gpu/train.py --epochs 3 --out outputs/run
python gpu/merge.py outputs/run/adapter outputs/run/merged

docker run -d --device /dev/kfd --device /dev/dri --group-add video --ipc=host --security-opt seccomp=unconfined \
  -p 127.0.0.1:8000:8000 -v "$PWD/outputs/run/merged:/model:ro" \
  vllm/vllm-openai-rocm:v0.35.0 --model /model --served-model-name underdog --max-model-len 512
```

Score it through an SSH tunnel to port 8000:

```sh
uv run python -m underdog.score --model hosted_vllm/underdog \
  --api-base http://localhost:8000/v1 --prompt short --temperature 0 --gpu-usd-per-hour 1.99
```

Training setup: LoRA rank 16 on all linear layers, 3 epochs, batch 32, learning rate 2e-4, bf16. Takes 4.5 minutes.

## Layout

```
underdog/  data download and scoring
gpu/       machine setup, training, adapter merge
tests/     unit tests, run in CI
```

## Licence

Code: MIT. Data: Banking77 by PolyAI, CC BY 4.0.
