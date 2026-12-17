"""Merge a LoRA adapter into its base model so vLLM can serve it as a plain model.

Usage (on the GPU machine):
    python gpu/merge.py outputs/full-e3/adapter outputs/full-e3/merged
"""

import sys

from unsloth import FastLanguageModel

adapter, out = sys.argv[1], sys.argv[2]
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=adapter, max_seq_length=256, load_in_4bit=False, load_in_16bit=True
)
model.save_pretrained_merged(out, tokenizer, save_method="merged_16bit")
print(f"merged into {out}")
