"""Classify one message through the gateway: the tuned model first, Claude if it fails.

Each model gets its own prompt: the tuned model was trained on the short one and
scores worse with the long one, and Claude needs the label list.

    UNDERDOG_API_KEY=... uv run python -m underdog.classify "my card has not arrived"
"""

import json
import os
import sys
import urllib.request

from underdog.score import PROMPTS, extract_label

PRIMARY = "banking77"
FALLBACK = "claude-sonnet"


def messages(prompt: str, text: str) -> list[dict]:
    return [{"role": "system", "content": PROMPTS[prompt]}, {"role": "user", "content": text}]


def request_body(text: str) -> dict:
    return {
        "model": PRIMARY,
        "messages": messages("short", text),
        "temperature": 0,
        "max_tokens": 32,
        "fallbacks": [{"model": FALLBACK, "messages": messages("labels", text)}],
    }


def classify(text: str, base_url: str, api_key: str) -> dict:
    req = urllib.request.Request(
        f"{base_url}/v1/chat/completions",
        data=json.dumps(request_body(text)).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.load(resp)
        served_by = resp.headers.get("x-litellm-model-group") or body.get("model")
    raw = (body["choices"][0]["message"]["content"] or "").strip()
    return {"intent": extract_label(raw), "served_by": served_by}


if __name__ == "__main__":
    base = os.environ.get("UNDERDOG_BASE_URL", "http://localhost:4000")
    print(json.dumps(classify(" ".join(sys.argv[1:]), base, os.environ["UNDERDOG_API_KEY"])))
