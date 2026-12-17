"""Score a model on Banking77: accuracy, cost per 1k requests and latency.

Frontier model, cost from the provider's token prices:
    uv run python -m underdog.score --model anthropic/claude-sonnet-5-5
The provider API key comes from the environment (e.g. ANTHROPIC_API_KEY).

Self-hosted model behind vLLM, cost from the GPU hourly price and wall time:
    uv run python -m underdog.score --model hosted_vllm/underdog --api-base http://localhost:8000/v1 \
        --prompt short --gpu-usd-per-hour 1.99
"""

import argparse
import asyncio
import contextlib
import json
import statistics
import time

import litellm

from underdog.data import ROOT, labels, load

LABELS = labels()

PROMPTS = {
    # Zero-shot: the model has never seen the labels, so the prompt lists them.
    "labels": (
        "You classify online-banking customer messages into exactly one intent.\n"
        "Reply with the intent name only, copied exactly from this list:\n" + "\n".join(LABELS)
    ),
    # Fine-tuned: the same prompt the model was trained with (gpu/train.py).
    "short": "Classify the online-banking customer message. Reply with the intent name only.",
}


def extract_label(raw: str) -> str:
    """Exact label if the reply is one, else the longest label named in the reply."""
    if raw in LABELS:
        return raw
    found = [label for label in LABELS if label in raw]
    return max(found, key=len) if found else raw


async def classify(args: argparse.Namespace, row: dict, sem: asyncio.Semaphore) -> dict:
    extra = {}
    if args.temperature is not None:
        extra["temperature"] = args.temperature
    if args.api_base:
        extra["api_base"] = args.api_base
        extra["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
    async with sem:
        start = time.perf_counter()
        resp = await litellm.acompletion(
            model=args.model,
            messages=[
                {"role": "system", "content": PROMPTS[args.prompt]},
                {"role": "user", "content": row["text"]},
            ],
            max_tokens=args.max_tokens,
            num_retries=3,
            **extra,
        )
        latency = time.perf_counter() - start
    raw = (resp.choices[0].message.content or "").strip()
    answer = extract_label(raw)
    cost = None
    if not args.api_base:
        with contextlib.suppress(Exception):
            cost = litellm.completion_cost(completion_response=resp, model=args.model)
    expected = LABELS[row["label"]]
    return {
        "text": row["text"],
        "expected": expected,
        "answer": answer,
        "raw": raw,
        "correct": answer == expected,
        "valid_label": answer in LABELS,
        "latency_s": round(latency, 3),
        "cost_usd": cost,
        "input_tokens": resp.usage.prompt_tokens,
        "output_tokens": resp.usage.completion_tokens,
    }


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True, help="LiteLLM model string")
    p.add_argument("--api-base", default=None, help="OpenAI-compatible endpoint of a self-hosted model")
    p.add_argument("--prompt", default="labels", choices=PROMPTS)
    p.add_argument("--gpu-usd-per-hour", type=float, default=None, help="self-hosted cost basis")
    p.add_argument("--split", default="test", choices=["test", "train"])
    p.add_argument("--limit", type=int, default=None, help="first N rows only")
    p.add_argument("--concurrency", type=int, default=8)
    p.add_argument("--max-tokens", type=int, default=1024)
    p.add_argument("--temperature", type=float, default=None, help="omit to use the model default")
    p.add_argument("--name", default=None, help="results folder name")
    args = p.parse_args()

    rows = load(args.split, args.limit)
    sem = asyncio.Semaphore(args.concurrency)
    wall = time.perf_counter()
    results = await asyncio.gather(*(classify(args, r, sem) for r in rows))
    wall = time.perf_counter() - wall

    n = len(results)
    costs = [r["cost_usd"] for r in results if r["cost_usd"] is not None]
    if args.gpu_usd_per_hour is not None:
        # A dedicated GPU bills by the hour, busy or not: cost is the time this run held it.
        total = args.gpu_usd_per_hour * wall / 3600
    else:
        total = sum(costs) if costs else None
    latencies = [r["latency_s"] for r in results]
    summary = {
        "model": args.model,
        "split": args.split,
        "n": n,
        "concurrency": args.concurrency,
        "accuracy": round(sum(r["correct"] for r in results) / n, 4),
        "invalid_label_rate": round(sum(not r["valid_label"] for r in results) / n, 4),
        "wall_s": round(wall, 1),
        "requests_per_s": round(n / wall, 2),
        "cost_usd_total": round(total, 4) if total is not None else None,
        "cost_usd_per_1k_requests": round(1000 * total / n, 4) if total is not None else None,
        "latency_p50_s": round(statistics.median(latencies), 3),
        "latency_p95_s": round(statistics.quantiles(latencies, n=20)[18], 3) if n >= 20 else None,
    }

    name = args.name or f"{args.model.replace('/', '_')}-{args.split}-{n}"
    out = ROOT / "results" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "rows.jsonl").write_text("\n".join(json.dumps(r) for r in results) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
