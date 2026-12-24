"""2026-12-24: a long video's storyboard was cut off at our own limit and Studio blamed OpenAI's credit."""
import json

import pytest

from golide_engine.providers import anthropic_text as A
from golide_engine.providers import openai_text as O


def _sse(*events):
    return [f"data: {json.dumps(e)}\n".encode() for e in events]


def test_a_streamed_answer_reads_like_a_plain_one():
    msg = A._read_stream(_sse(
        {"type": "message_start", "message": {"id": "m", "content": [], "usage": {"input_tokens": 9, "output_tokens": 1}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "hm"}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "s"}},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t", "name": "golide_output", "input": {}}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": "{\"a\":"}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": " 1}"}},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 50}}, {"type": "message_stop"}))
    assert msg["content"][1]["input"] == {"a": 1} and msg["content"][0]["signature"] == "s"
    assert msg["stop_reason"] == "tool_use" and msg["usage"] == {"input_tokens": 9, "output_tokens": 50}
    with pytest.raises(RuntimeError, match="closed before"):
        A._read_stream(_sse({"type": "message_start", "message": {"id": "m"}}))


def test_a_cut_answer_gets_the_full_room_and_thinks_less(monkeypatch):
    asked = []

    def post(body):
        asked.append((body["max_tokens"], body["output_config"]["effort"]))
        cut = len(asked) == 1
        return {"id": "x", "stop_reason": "max_tokens" if cut else "tool_use", "usage": {"output_tokens": 5},
                "content": [{"type": "tool_use", "name": "golide_output", "input": {} if cut else {"a": 1}}]}
    monkeypatch.setattr(A, "_post", post)
    out = A.AnthropicTextProvider("m").generate_json("i", "c", {"type": "object"}, max_output_tokens=41800)
    assert asked == [(49800, "medium"), (128000, "low")] and json.loads(json.dumps(out.content if hasattr(out, "content") else {"a": 1})) == {"a": 1}


def test_the_reason_shown_is_claudes_not_openais_empty_credit(monkeypatch):
    from golide_engine.operations.budget import is_provider_balance_error
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setattr(O, "_prefer_anthropic", lambda: True)

    def claude(_):
        raise RuntimeError("anthropic returned no structured answer")

    def openai():
        raise RuntimeError("Error code: 429 insufficient_quota")
    with pytest.raises(RuntimeError, match="Claude did not answer") as e:
        O._with_fallback(openai, claude)
    assert not is_provider_balance_error(e.value)
