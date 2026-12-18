# Fine-tuning a small model against Claude

**Question:** can a 4B open model, fine-tuned for one job, beat a frontier model on it?

**Setup:** Qwen3.5-4B with a LoRA adapter (rank 16, all linear layers, 3 epochs) trained on the Banking77 training split. Scored on the full test split, 3,080 messages, 8 requests at a time. Claude gets the list of 77 intents in its prompt; the tuned model gets a short instruction.

## Results

| Model | Accuracy | Cost / 1k requests | Latency p50 / p95 |
|---|---|---|---|
| Claude Sonnet 5.5, zero-shot | 84.71% | $2.11 | 0.88 s / 2.88 s |
| Qwen3.5-4B + LoRA, through the gateway | **93.83%** | **$0.023** | **0.33 s / 0.39 s** |

- Self-hosted cost is GPU time at $1.99/hour. At full load it drops to about $0.002 per 1k (see [load test](../loadtest/)).
- A dedicated GPU bills even when idle: below about 950 requests per hour, the API is cheaper.
- Published reference: fine-tuned BERT 93.66%.

## Rerun

```sh
uv run python -m underdog.data                                      # download Banking77, verify SHA-256
uv run python -m underdog.score --model anthropic/claude-sonnet-5-5 # needs ANTHROPIC_API_KEY
python gpu/train.py --epochs 3 --out outputs/run                     # on the GPU machine, 4.5 minutes
```
