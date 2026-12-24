"""Anthropic as the fallback text model (owner 2026-12-01: "if usage is done in OpenAI, it has to try Anthropic
instead of failing"; from 12 December Anthropic becomes the first choice). The same calls as OpenAITextProvider:
plain text, a JSON answer in a strict schema (a forced tool whose input is the schema), web search, images.
Plain HTTPS, no extra package; key in ANTHROPIC_API_KEY."""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request

from .base import ProviderOutput

API = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_TOKENS_CAP = 128000      # the models' own limit (2026-12-24: our 64,000 cut a long video's storyboard off 6 times)
# thinking before answering (owner 2026-12-01: "turn them on"), sized like the OpenAI reasoning effort it stands in for
THINKING = {"high": 16000, "medium": 8000, "low": 3000}


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _post(body: dict) -> dict:
    """One call, read as a stream (2026-12-24: an answer of up to 128,000 tokens takes minutes, and a connection that
    stays silent that long is dropped). Gives back the same message a plain call would."""
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("ANTHROPIC_API_KEY is not configured")
    req = urllib.request.Request(API, data=json.dumps({**body, "stream": True}).encode(), method="POST", headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return _read_stream(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"anthropic {e.code}: {e.read().decode()[:400]}") from None


def _read_stream(lines) -> dict:
    msg, blocks, tool_json, done = {}, {}, {}, False
    for raw in lines:
        line = raw.decode("utf-8").strip()
        if not line.startswith("data:"):
            continue
        ev = json.loads(line[5:])
        kind = ev.get("type")
        if kind == "message_start":
            msg = dict(ev["message"])
        elif kind == "content_block_start":
            blocks[ev["index"]] = dict(ev["content_block"])
        elif kind == "content_block_delta":
            block, d = blocks[ev["index"]], ev["delta"]
            if d["type"] == "text_delta":
                block["text"] = block.get("text", "") + d["text"]
            elif d["type"] == "input_json_delta":
                tool_json[ev["index"]] = tool_json.get(ev["index"], "") + d["partial_json"]
            elif d["type"] == "thinking_delta":
                block["thinking"] = block.get("thinking", "") + d["thinking"]
            elif d["type"] == "signature_delta":
                block["signature"] = block.get("signature", "") + d["signature"]
            elif d["type"] == "citations_delta":
                block["citations"] = (block.get("citations") or []) + [d["citation"]]
        elif kind == "message_delta":
            msg.update({k: v for k, v in ev.get("delta", {}).items() if v is not None})
            msg["usage"] = {**(msg.get("usage") or {}), **{k: v for k, v in (ev.get("usage") or {}).items() if v is not None}}
        elif kind == "message_stop":
            done = True
        elif kind == "error":
            raise RuntimeError(f"anthropic: {json.dumps(ev.get('error'))[:400]}")
    if not done:
        raise RuntimeError("anthropic: the connection closed before the answer was complete")
    for i, text in tool_json.items():
        try:
            blocks[i]["input"] = json.loads(text) if text else {}
        except ValueError:          # cut off at the token limit: stop_reason says so and the answer is asked again
            blocks[i]["input"] = {}
    msg["content"] = [blocks[i] for i in sorted(blocks)]
    return msg


def _image(url: str) -> dict:
    if url.startswith("data:"):
        head, data = url.split(",", 1)
        return {"type": "image", "source": {"type": "base64", "media_type": head[5:].split(";")[0], "data": data}}
    return {"type": "image", "source": {"type": "url", "url": url}}


def _usage(resp: dict) -> tuple[int, int, int]:
    u = resp.get("usage") or {}
    return int(u.get("input_tokens", 0)), int(u.get("cache_read_input_tokens", 0) or 0), int(u.get("output_tokens", 0))


def fit_schema(value, schema):
    """Claude sometimes sends a list or object inside its tool answer as JSON text ("picks": "[{...}]"); the shape the
    schema asks for is restored (2026-12-22: the shot director's picks came back as text and the video lost its shots)."""
    if not isinstance(schema, dict):
        return value
    kind = schema.get("type")
    if isinstance(value, str) and kind in ("array", "object"):
        try:
            value = json.loads(value)
        except ValueError:
            return value
    if isinstance(value, dict) and isinstance(schema.get("properties"), dict):
        return {k: fit_schema(v, schema["properties"].get(k, {})) for k, v in value.items()}
    if isinstance(value, list) and isinstance(schema.get("items"), dict):
        return [fit_schema(v, schema["items"]) for v in value]
    return value


class AnthropicTextProvider:
    def __init__(self, model: str = DEFAULT_MODEL):
        self.model = model or DEFAULT_MODEL

    def _content(self, content, images=None):
        if isinstance(content, list):         # an OpenAI-style input list: its text and images
            parts = []
            for msg in content:
                for c in msg.get("content", []):
                    if c.get("type") == "input_text":
                        parts.append({"type": "text", "text": c["text"]})
                    elif c.get("type") == "input_image":
                        parts.append(_image(c["image_url"]))
            return parts
        return [{"type": "text", "text": str(content)}] + [_image(u) for u in (images or [])]

    def run(self, instructions: str, content, web_search: bool = False, max_output_tokens: int = 12000) -> ProviderOutput:
        body = {"model": self.model, "max_tokens": min(MAX_TOKENS_CAP, max(1024, max_output_tokens) + THINKING["medium"]),
                "system": instructions, "messages": [{"role": "user", "content": self._content(content)}],
                "thinking": {"type": "adaptive"}, "output_config": {"effort": "medium"}}
        if web_search:
            body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}]
        resp = _post(body)
        text = "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")
        i, c, o = _usage(resp)
        return ProviderOutput(text, resp.get("id"), i, c, o, {"provider": "anthropic", "model": self.model})

    def generate_json(self, instructions: str, content, schema: dict, web_search: bool = False,
                      max_output_tokens: int = 12000, images: list[str] | None = None,
                      reasoning_effort: str | None = "medium") -> ProviderOutput:
        tool = {"name": "golide_output", "description": "Return the answer in exactly this structure.", "input_schema": schema}
        msgs = [{"role": "user", "content": self._content(content, images)}]
        think = THINKING.get(str(reasoning_effort or "medium"), 8000)
        mx = min(MAX_TOKENS_CAP, max(2048, max_output_tokens) + think)
        total = [0, 0, 0]
        last_id, cut_before = None, False
        for attempt in range(3):
            body = {"model": self.model, "max_tokens": mx, "system": instructions + "\n\nGive the final answer by calling "
                    "the golide_output tool once.", "messages": msgs, "tools": [tool]}
            if web_search and attempt == 0:          # search first, then answer in the schema
                body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}, tool]
            # it thinks first; a model that thinks may not be forced to a tool, so it is asked to use it (and asked
            # again if it answers in words)
            # 2026-12-16: the current models take adaptive thinking with an effort level, not a token budget
            body["thinking"] = {"type": "adaptive"}
            body["output_config"] = {"effort": str(reasoning_effort or "medium") if str(reasoning_effort) in THINKING else "medium"}
            if cut_before:          # it ran out of room: think less, so the answer itself fits
                body["output_config"] = {"effort": "low"}
            body["tool_choice"] = {"type": "auto"}
            resp = _post(body)
            last_id = resp.get("id")
            for k, v in enumerate(_usage(resp)):
                total[k] += v
            cut = resp.get("stop_reason") == "max_tokens"
            for b in resp.get("content", []):
                if b.get("type") == "tool_use" and b.get("name") == "golide_output" and not cut:
                    return ProviderOutput(fit_schema(b.get("input"), schema), last_id, *total, {"provider": "anthropic", "model": self.model})
            if cut:
                # 2026-12-22: an answer cut off at the token limit came back as an empty tool call (the shot director's
                # 78 picks): it is asked again with twice the room, never accepted half-written
                print(json.dumps({"status": "anthropic_answer_cut", "max_tokens": mx, "attempt": attempt}))
                mx, cut_before = MAX_TOKENS_CAP, True
                continue
            # keep what it found (search results stay in the conversation) and ask for the answer itself
            msgs = msgs + [{"role": "assistant", "content": resp.get("content") or [{"type": "text", "text": "..."}]},
                           {"role": "user", "content": [{"type": "text", "text": "Now give the final answer with the golide_output tool."}]}]
        raise RuntimeError("anthropic returned no structured answer")
