"""Write the load-test prompts: every Banking77 test message with the fine-tuned model's instruction.

uv run python experiments/loadtest/prompts.py > experiments/loadtest/prompts.jsonl
"""

import json

from underdog.data import load
from underdog.score import PROMPTS

# vllm bench's custom dataset sends one user message, so the instruction goes in front of it.
for row in load("test"):
    print(json.dumps({"prompt": PROMPTS["short"] + "\n\n" + row["text"], "output_tokens": 32}))
