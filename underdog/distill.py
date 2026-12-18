"""Label the Banking77 training messages with Claude, as if no human labels existed.

The labels train a LoRA (gpu/train.py --labels) that is then scored on the human test labels.
Uses the Message Batches API: half price, results within 24 hours.

    uv run python -m underdog.distill submit
    uv run python -m underdog.distill collect
The API key comes from ANTHROPIC_API_KEY.
"""

import argparse
import json

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from underdog.data import ROOT, labels, load
from underdog.score import PROMPTS, extract_label

LABELS = labels()
MODEL = "claude-sonnet-5-5"
OUT = ROOT / "results" / "distill"
BATCH_FILE = OUT / "batch.json"
LABELS_FILE = OUT / "train-claude.jsonl"
# USD per million tokens for claude-sonnet-5-5, with the 50% batch discount applied.
PRICE = {"input": 1.00, "output": 5.00, "cache_read": 0.05, "cache_write": 1.25}


def submit(client: anthropic.Anthropic) -> None:
    if BATCH_FILE.exists():
        raise SystemExit(f"{BATCH_FILE} exists: collect it or delete it first")
    rows = load("train")
    system = [{"type": "text", "text": PROMPTS["labels"], "cache_control": {"type": "ephemeral"}}]
    batch = client.messages.batches.create(
        requests=[
            Request(
                custom_id=f"train-{i}",
                params=MessageCreateParamsNonStreaming(
                    model=MODEL,
                    max_tokens=1024,
                    system=system,
                    messages=[{"role": "user", "content": row["text"]}],
                ),
            )
            for i, row in enumerate(rows)
        ]
    )
    OUT.mkdir(parents=True, exist_ok=True)
    BATCH_FILE.write_text(json.dumps({"id": batch.id, "model": MODEL, "n": len(rows)}))
    print(f"submitted {batch.id}: {len(rows)} requests")


def collect(client: anthropic.Anthropic) -> None:
    meta = json.loads(BATCH_FILE.read_text())
    batch = client.messages.batches.retrieve(meta["id"])
    if batch.processing_status != "ended":
        counts = batch.request_counts
        status = batch.processing_status
        raise SystemExit(f"{status}: {counts.processing} processing, {counts.succeeded} done")

    rows = load("train")
    tokens = dict.fromkeys(PRICE, 0)
    out, failed, invalid, agree = [], 0, 0, 0
    for result in client.messages.batches.results(meta["id"]):
        i = int(result.custom_id.removeprefix("train-"))
        if result.result.type != "succeeded":
            failed += 1
            continue
        msg = result.result.message
        usage = msg.usage
        tokens["input"] += usage.input_tokens
        tokens["output"] += usage.output_tokens
        tokens["cache_read"] += usage.cache_read_input_tokens or 0
        tokens["cache_write"] += usage.cache_creation_input_tokens or 0
        raw = next((b.text for b in msg.content if b.type == "text"), "").strip()
        answer = extract_label(raw)
        if answer not in LABELS:
            invalid += 1
            continue
        label = LABELS.index(answer)
        agree += label == rows[i]["label"]
        out.append({"i": i, "text": rows[i]["text"], "label": label, "gold": rows[i]["label"]})

    out.sort(key=lambda r: r["i"])
    LABELS_FILE.write_text("".join(json.dumps(r) + "\n" for r in out))
    cost = sum(tokens[k] * PRICE[k] for k in PRICE) / 1e6
    summary = {
        "batch": meta["id"],
        "model": meta["model"],
        "requests": meta["n"],
        "labelled": len(out),
        "failed": failed,
        "invalid_label": invalid,
        "agreement_with_gold": round(agree / len(out), 4) if out else None,
        "tokens": tokens,
        "cost_usd": round(cost, 2),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("step", choices=["submit", "collect"])
    args = p.parse_args()
    client = anthropic.Anthropic()
    {"submit": submit, "collect": collect}[args.step](client)


if __name__ == "__main__":
    main()
