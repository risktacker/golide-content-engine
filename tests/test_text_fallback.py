"""Owner 2026-12-01: when OpenAI cannot answer (no credit), the same call goes to Anthropic instead of failing."""
from golide_engine.providers import anthropic_text, openai_text
from golide_engine.providers.base import ProviderOutput


def test_openai_out_of_credit_falls_back_to_anthropic(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")

    def broke(*a, **k):
        raise RuntimeError("Error code: 429 - insufficient_quota: You exceeded your current quota")
    monkeypatch.setattr(openai_text, "_create", broke)
    monkeypatch.setattr(anthropic_text.AnthropicTextProvider, "generate_json",
                        lambda self, *a, **k: ProviderOutput({"ok": True}, "msg_1", 10, 0, 5))
    out = openai_text.OpenAITextProvider("m", "low").generate_json("i", "c", {"type": "object"})
    assert out.value == {"ok": True}


def test_other_errors_still_raise_without_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(openai_text, "_create", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("insufficient_quota")))
    try:
        openai_text.OpenAITextProvider("m", "low").generate_json("i", "c", {"type": "object"})
    except RuntimeError:
        return
    raise AssertionError("should have raised")


def test_forced_tool_answer_is_read(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(anthropic_text, "_post", lambda body: {"id": "m", "usage": {"input_tokens": 3, "output_tokens": 2},
                        "content": [{"type": "tool_use", "name": "golide_output", "input": {"a": 1}}]})
    out = anthropic_text.AnthropicTextProvider().generate_json("i", "c", {"type": "object"})
    assert out.value == {"a": 1} and out.input_tokens == 3
