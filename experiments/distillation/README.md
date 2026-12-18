# Training on Claude's labels

**Question:** with no human labels, how good is a small model trained on labels from Claude?

**Setup:** Claude Sonnet 5.5 labels all 10,003 Banking77 training messages through the Message Batches API, with the same prompt as its [fine-tuning baseline](../fine-tuning/). The 4B model is trained on those labels with the same settings, then scored on the human-labelled test split.

## Results

| Model | Accuracy on human test labels |
|---|---|
| Qwen3.5-4B + LoRA, human labels | 93.80% |
| Qwen3.5-4B + LoRA, Claude's labels | 84.81% |
| Claude Sonnet 5.5 itself | 84.71% |

- Labelling cost $3.33. Claude's labels match the human ones 82.9% of the time.
- The small model learns Claude's answers, mistakes included. Human labels are worth 9 points.

## Rerun

```sh
uv run python -m underdog.distill submit    # needs ANTHROPIC_API_KEY
uv run python -m underdog.distill collect   # once the batch ends
python gpu/train.py --epochs 3 --eval-n 0 --labels results/distill/train-claude.jsonl
```
