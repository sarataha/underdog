from underdog.classify import FALLBACK, PRIMARY, request_body
from underdog.score import PROMPTS


def test_each_model_gets_its_own_prompt():
    body = request_body("my card has not arrived")
    assert body["model"] == PRIMARY
    assert body["messages"][0]["content"] == PROMPTS["short"]
    [fallback] = body["fallbacks"]
    assert fallback["model"] == FALLBACK
    assert fallback["messages"][0]["content"] == PROMPTS["labels"]


def test_user_text_reaches_both_models():
    body = request_body("my card has not arrived")
    assert body["messages"][-1] == {"role": "user", "content": "my card has not arrived"}
    assert body["fallbacks"][0]["messages"][-1] == body["messages"][-1]
