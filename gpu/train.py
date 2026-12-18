"""LoRA fine-tune a small model on Banking77 and score it on part of the test split.

Runs on the GPU machine inside the Unsloth Studio venv:
    python gpu/train.py --model Qwen/Qwen3.5-4B --max-steps 30 --eval-n 100
"""

import argparse
import json
import random
import time
from pathlib import Path

import pyarrow.parquet as pq
import torch
from datasets import Dataset
from trl import SFTConfig, SFTTrainer
from unsloth import FastLanguageModel  # import before transformers/trl
from unsloth.chat_templates import train_on_responses_only

ROOT = Path(__file__).resolve().parent.parent
LABELS = json.loads((ROOT / "data" / "labels.json").read_text())
SYSTEM = "Classify the online-banking customer message. Reply with the intent name only."


def messages(text: str, label: str | None = None) -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]
    if label is not None:
        msgs.append({"role": "assistant", "content": label})
    return msgs


def render(tokenizer, msgs: list[dict], add_generation_prompt: bool) -> str:
    return tokenizer.apply_chat_template(
        msgs, tokenize=False, add_generation_prompt=add_generation_prompt, enable_thinking=False
    )


def splits(
    val_fraction: float, seed: int, labels_file: str | None = None
) -> tuple[list[dict], list[dict], list[dict]]:
    train = pq.read_table(ROOT / "data" / "banking77-train.parquet").to_pylist()
    test = pq.read_table(ROOT / "data" / "banking77-test.parquet").to_pylist()
    for i, row in enumerate(train):
        row["i"] = i
    random.Random(seed).shuffle(train)
    n_val = int(len(train) * val_fraction)
    train_rows = train[n_val:]
    if labels_file:
        # Replace the human training labels with another labeller's; rows it skipped are dropped.
        replaced = {r["i"]: r["label"] for r in map(json.loads, Path(labels_file).read_text().splitlines())}
        train_rows = [{**r, "label": replaced[r["i"]]} for r in train_rows if r["i"] in replaced]
    return train_rows, train[:n_val], test


@torch.no_grad()
def evaluate(model, tokenizer, rows: list[dict], batch_size: int = 64) -> dict:
    FastLanguageModel.for_inference(model)
    # Qwen3.5 loads a multimodal processor; padding side lives on its inner tokenizer.
    getattr(tokenizer, "tokenizer", tokenizer).padding_side = "left"
    correct = 0
    start = time.perf_counter()
    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        prompts = [render(tokenizer, messages(r["text"]), True) for r in batch]
        enc = tokenizer(text=prompts, return_tensors="pt", padding=True).to(model.device)
        out = model.generate(**enc, max_new_tokens=16, do_sample=False)
        for r, seq in zip(batch, out, strict=True):
            answer = tokenizer.decode(seq[enc["input_ids"].shape[1] :], skip_special_tokens=True).strip()
            correct += answer == LABELS[r["label"]]
    return {
        "n": len(rows),
        "accuracy": round(correct / len(rows), 4),
        "seconds": round(time.perf_counter() - start, 1),
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="Qwen/Qwen3.5-4B")
    p.add_argument("--max-steps", type=int, default=-1, help="-1 = full epochs")
    p.add_argument("--epochs", type=float, default=1.0)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--eval-n", type=int, default=200, help="test rows scored after training; 0 = all")
    p.add_argument("--out", default="outputs/run")
    p.add_argument("--seed", type=int, default=3407)
    p.add_argument("--eval-only", help="path to a saved adapter; skip training and only score it")
    p.add_argument("--labels", help="JSONL of training labels to use instead of the human ones")
    args = p.parse_args()

    train_rows, val_rows, test_rows = splits(val_fraction=0.1, seed=args.seed, labels_file=args.labels)

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=args.eval_only or args.model, max_seq_length=256, load_in_4bit=False, load_in_16bit=True
    )
    if args.eval_only:
        eval_rows = test_rows if args.eval_n == 0 else test_rows[: args.eval_n]
        print(
            json.dumps({"adapter": args.eval_only, "test": evaluate(model, tokenizer, eval_rows)}, indent=2)
        )
        return

    model = FastLanguageModel.get_peft_model(
        model,
        r=args.rank,
        lora_alpha=args.rank,
        lora_dropout=0,
        bias="none",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        use_gradient_checkpointing="unsloth",
        random_state=args.seed,
    )

    train_ds = Dataset.from_list(
        [{"text": render(tokenizer, messages(r["text"], LABELS[r["label"]]), False)} for r in train_rows]
    )

    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=train_ds,
        args=SFTConfig(
            dataset_text_field="text",
            max_length=256,
            per_device_train_batch_size=args.batch_size,
            gradient_accumulation_steps=1,
            num_train_epochs=args.epochs,
            max_steps=args.max_steps,
            learning_rate=args.lr,
            warmup_ratio=0.03,
            lr_scheduler_type="linear",
            optim="adamw_torch",
            bf16=True,
            logging_steps=10,
            seed=args.seed,
            output_dir=args.out,
            report_to="none",
        ),
    )
    trainer = train_on_responses_only(
        trainer, instruction_part="<|im_start|>user\n", response_part="<|im_start|>assistant\n"
    )

    start = time.perf_counter()
    stats = trainer.train()
    train_seconds = time.perf_counter() - start

    model.save_pretrained(f"{args.out}/adapter")
    tokenizer.save_pretrained(f"{args.out}/adapter")

    eval_rows = test_rows if args.eval_n == 0 else test_rows[: args.eval_n]
    result = {
        "model": args.model,
        "train_rows": len(train_rows),
        "val_rows": len(val_rows),
        "train_seconds": round(train_seconds, 1),
        "train_loss": round(stats.training_loss, 4),
        "test": evaluate(model, tokenizer, eval_rows),
    }
    Path(args.out, "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
