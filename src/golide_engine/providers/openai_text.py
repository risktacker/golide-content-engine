from __future__ import annotations

import json

from .base import ProviderOutput
from .openai_client import client, usage_from_response


# The output budget includes the model's hidden reasoning, so a busy prompt (web search,
# headlines, long schemas) can run out mid-answer. 2026-10-19: the topic finder was cut
# off at 3,000 tokens and the short failed. A cut-off answer is now retried with a
# bigger budget instead of failing.
MAX_OUTPUT_CAP = 32000
BUDGET_RETRIES = 2


def _cut_off(response) -> bool:
    if getattr(response, "status", None) != "incomplete":
        return False
    details = getattr(response, "incomplete_details", None)
    reason = getattr(details, "reason", None) if details is not None else None
    return reason in (None, "max_output_tokens")


def _fallback_due(error: Exception) -> bool:
    """OpenAI cannot answer for a reason that will not pass by retrying: no credit left (insufficient_quota), billing,
    a rejected or missing key, the service down. Then the call goes to Anthropic (owner 2026-12-01)."""
    text = f"{type(error).__name__} {error}".lower()
    return any(k in text for k in ("insufficient_quota", "quota", "billing", "credit", "authentication", "api key",
                                   "not configured", "permission", "401", "402", "403", "429", "500", "502", "503",
                                   "overloaded", "unavailable", "connection"))


def _prefer_anthropic() -> bool:
    """config/providers.json text.prefer = "anthropic" puts Anthropic first (from 12 December, owner 2026-12-01)."""
    try:
        from pathlib import Path
        cfg = json.loads((Path(__file__).resolve().parents[3] / "config" / "providers.json").read_text())
        return str(cfg.get("text", {}).get("prefer", "openai")) == "anthropic"
    except (OSError, ValueError):
        return False


def _anthropic_model(effort: str | None = None) -> str:
    """The Claude model for a call: text.fallback_models by effort (high = scripts and storyboards), else
    text.fallback_model."""
    try:
        from pathlib import Path
        cfg = json.loads((Path(__file__).resolve().parents[3] / "config" / "providers.json").read_text()).get("text", {})
        return str((cfg.get("fallback_models") or {}).get(str(effort or "medium")) or cfg.get("fallback_model") or "")
    except (OSError, ValueError):
        return ""


def whole_text(value):
    """Text with no half characters (2026-12-25, Tony Dinh's video stopped here: a page's text was cut in the middle of a fancy
    letter, and a request with half a character is refused). Halves that belong together are joined, a lone one goes."""
    if isinstance(value, str):
        return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "ignore")
    if isinstance(value, dict):
        return {k: whole_text(v) for k, v in value.items()}
    return [whole_text(v) for v in value] if isinstance(value, list) else value


def _with_fallback(openai_call, anthropic_call, effort: str | None = None):
    from . import anthropic_text
    if _prefer_anthropic() and anthropic_text.available():
        try:
            return anthropic_call(anthropic_text.AnthropicTextProvider(_anthropic_model(effort)))
        except Exception as error:  # noqa: BLE001 - OpenAI is still there behind it
            print(json.dumps({"status": "text_fallback", "from": "anthropic", "to": "openai", "error": str(error)[:200]}))
            try:
                return openai_call()
            except Exception as behind:  # noqa: BLE001
                # 2026-12-24: OpenAI (no credit) stood behind a Claude answer that was cut off, and Studio said "add API
                # credit". The reason shown is the one that counts: why Claude did not answer
                if _fallback_due(behind):
                    raise RuntimeError(f"Claude did not answer: {str(error)[:300]}") from behind
                raise
    try:
        return openai_call()
    except Exception as error:  # noqa: BLE001
        if not (_fallback_due(error) and anthropic_text.available()):
            raise
        print(json.dumps({"status": "text_fallback", "from": "openai", "to": "anthropic", "error": str(error)[:200]}))
        return anthropic_call(anthropic_text.AnthropicTextProvider(_anthropic_model(effort)))


def _create(kwargs: dict, grow: bool = True):
    """One Responses call; a cut-off answer is retried with double the output budget (unless grow=False: a call with a
    hard cost cap, owner 2026-11-22 "I ain't paying for retries")."""
    response = client().responses.create(**kwargs)
    for _ in range(BUDGET_RETRIES if grow else 0):
        if not _cut_off(response) or kwargs["max_output_tokens"] >= MAX_OUTPUT_CAP:
            break
        kwargs = {**kwargs, "max_output_tokens": min(MAX_OUTPUT_CAP, kwargs["max_output_tokens"] * 2)}
        print(json.dumps({"status": "output_budget_raised", "max_output_tokens": kwargs["max_output_tokens"]}))
        response = client().responses.create(**kwargs)
    return response


class OpenAITextProvider:
    def __init__(self, model: str = "gpt-5.6-sol", reasoning_effort: str = "high"):
        self.model = model
        self.reasoning_effort = reasoning_effort

    def _run(self, instructions: str, content: str, web_search: bool = False, max_output_tokens: int = 12000) -> ProviderOutput:
        kwargs = {
            "model": self.model,
            "reasoning": {"effort": self.reasoning_effort},
            "instructions": instructions,
            "input": content,
            "max_output_tokens": max_output_tokens,
        }
        if web_search:
            kwargs["tools"] = [{"type": "web_search"}]

        def openai_call():
            response = _create(kwargs)
            input_tokens, cached, output_tokens = usage_from_response(response)
            return ProviderOutput(response.output_text, response.id, input_tokens, cached, output_tokens)
        return _with_fallback(openai_call, lambda a: a.run(instructions, content, web_search, max_output_tokens),
                              self.reasoning_effort)

    def generate_json(self, instructions: str, content: str, schema: dict, web_search: bool = False,
                      max_output_tokens: int = 12000, reasoning_effort: str | None = None,
                      images: list[str] | None = None, grow: bool = True) -> ProviderOutput:
        """``images``: image URLs or data URLs the model looks at with the text (2026-11-01)."""
        instructions, content = whole_text(instructions), whole_text(content)
        payload = content
        if images:
            payload = [{"role": "user", "content": [{"type": "input_text", "text": content}]
                        + [{"type": "input_image", "image_url": url} for url in images]}]
        kwargs = {
            "model": self.model,
            "reasoning": {"effort": reasoning_effort or self.reasoning_effort},
            "instructions": instructions,
            "input": payload,
            "max_output_tokens": max_output_tokens,
            "text": {"format": {"type": "json_schema", "name": "golide_output", "strict": True, "schema": schema}},
        }
        if web_search:
            kwargs["tools"] = [{"type": "web_search"}]

        def openai_call():
            response = _create(kwargs, grow)
            input_tokens, cached, output_tokens = usage_from_response(response)
            return ProviderOutput(json.loads(response.output_text), response.id, input_tokens, cached, output_tokens)
        return _with_fallback(openai_call, lambda a: a.generate_json(instructions, content, schema, web_search,
                                                                    max_output_tokens, images=images,
                                                                    reasoning_effort=reasoning_effort or self.reasoning_effort),
                              reasoning_effort or self.reasoning_effort)

    def research(self, brief: str) -> ProviderOutput:
        return self._run(
            "Build an evidence-led research packet. Separate verified claims from inference; include source URLs and dates.",
            brief,
            web_search=True,
        )

    def write_script(self, brief: str, research_packet: str) -> ProviderOutput:
        return self._run(
            """Write ONLY the words the G$LIDE narrator will actually speak. The owner reads this aloud in his own recorded voice, so never include production directions, labels, markdown headings, bullets, scene numbers, camera notes, visual notes, SFX notes, music notes, citations, source URLs, or prefixes such as Narrator:, Script:, Visual:, Scene:, Camera:, Shot:, B-roll:, Caption:, Music:, SFX:, or Transition:.

VOICE: sound like a confident human expert speaking naturally in his own voice: calm, grounded, slightly bassy in feel, eloquent and easy to understand. Never sound like a research paper, corporate copy, a bot, or a theatrical trailer. Prefer ordinary language over technical language. Mix short and medium sentences. Use contractions when natural. Use commas, full stops, questions, dashes and occasional ellipses deliberately so the spoken performance has breathing room, emphasis and feeling. Do not over-dramatize every sentence.

CURIOSITY: do not explain the title or core mechanism immediately. Open with a concrete consequence, contradiction, observation or question. Create a sequence of unanswered questions and partial answers so each section naturally makes the viewer want the next one. The first 30 seconds must establish why the mystery matters without fully resolving it. Use genuine questions and short pauses, but do not use repetitive clickbait phrases.

ANCHOR CONCEPTS: identify 2 to 4 essential technical terms internally. Introduce each term before defining it. First make the viewer see why the term matters, let the uncertainty sit for a while, then later pay it off using a very simple analogy or example and connect that definition back to what the viewer has already seen. Never front-load dictionary definitions. The most important concept should receive its clearest simple-language payoff late in the explanation, before the final conclusion.

EXPLANATION: one thought at a time. Explain cause and effect visually and conversationally. Technical precision still matters; never invent facts or imply evidence that the research packet does not support. If a technical term is unavoidable, explain it in plain language. Use occasional natural viewer-facing lines such as a question or 'think about that' only when they genuinely improve the flow.

STRUCTURE: hook -> stakes -> mystery -> evidence/mechanism in progressive steps -> delayed simple definitions of anchor concepts -> reveal/consequence -> concise resolution -> final question that loops naturally toward the opening. Return plain spoken narration only.""",
            f"BRIEF\n{brief}\n\nRESEARCH\n{research_packet}",
        )
