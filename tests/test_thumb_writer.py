"""Written thumbnails (owner 2026-12-23): one finish, few words, nothing made up, asked twice and never replaced silently."""
import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

from golide_engine.vector import thumb_writer as W

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (1280, 720), (10, 20, 60)).save(buf, "PNG")
    return buf.getvalue()


def test_glass_and_molten_never_mix():
    C = pytest.importorskip("check_thumb")
    both = '<Icon n="logo-openai-molten-2b7bff" /><Icon n="eye-glass-2b7bff" />'
    made = ["logo-openai-molten-2b7bff", "eye-glass-2b7bff"]
    assert any("mixed" in p for p in C.finish_problems({"finish": "molten"}, both, made))
    one = '<Icon n="logo-openai-molten-2b7bff" /><Icon n="eye-molten-2b7bff" />'
    assert C.finish_problems({"finish": "molten"}, one, ["logo-openai-molten-2b7bff", "eye-molten-2b7bff"]) == []
    assert C.finish_problems({"finish": "glass"}, one, ["logo-openai-molten-2b7bff", "eye-molten-2b7bff"])


def test_a_key_number_is_never_flat_type():
    C = pytest.importorskip("check_thumb")
    assert C.flat_numbers('<Head size={330} style={{color: "#fc0"}}>7¢</Head>'.replace("}}>", "}>").replace("={{", "={"))
    assert C.flat_numbers('<Head size={142}>GPT Live 1.2</Head><Icon n="text-7c-molten-ffb800" />') == []


def test_every_logo_is_an_object_of_the_finish():
    C = pytest.importorskip("check_thumb")
    assert C.flat_logos('<Img src={staticFile("github.svg")} />') and C.flat_logos('<Img src={staticFile("openai-logo.png")} />')
    assert C.flat_logos('<Icon n="logo-openai-molten-2b7bff" /><Img src={staticFile("ic/logo-claude-glass-2b7bff.png")} />') == []
    for example in (ROOT / "remotion" / "thumb" / "example").glob("*.tsx"):
        assert C.flat_logos(example.read_text(encoding="utf-8")) == []


def test_words_are_few_and_said():
    C = pytest.importorskip("check_thumb")
    assert C.word_problems({"words": ["GPT Live 1.2", "Sees"]}, "OpenAI dropped GPT-Live-1.2") == []
    assert C.word_problems({"words": ["Costs $500"]}, "it costs 7 cents a minute")
    assert C.word_problems({"words": ["one two three four five six seven eight nine ten"]}, "")


def test_long_only_and_the_switch():
    cfg = json.loads((ROOT / "config" / "edit-engine.json").read_text(encoding="utf-8"))
    assert W.switched_on(cfg, "long") and not W.switched_on(cfg, "short") and not W.switched_on({}, "long")


def test_it_is_asked_twice_then_stops(monkeypatch, tmp_path):
    asked, box = [], {}
    monkeypatch.setattr(W, "put", lambda job, name, data, kind="": box.__setitem__(name, data))
    monkeypatch.setattr(W, "get", lambda job, name: box.get(name))
    monkeypatch.setattr(W, "start", lambda job: (asked.append(job), box.__setitem__("failed.json", b'{"error": "x"}')))
    with pytest.raises(RuntimeError, match="not made"):
        W.make("p", {"title": "t"}, [], tmp_path / "t.png", poll_seconds=0)
    assert len(asked) == 2 and not (tmp_path / "t.png").exists()


def test_the_picture_and_its_style_come_back(monkeypatch, tmp_path):
    box = {}
    monkeypatch.setattr(W, "put", lambda job, name, data, kind="": box.__setitem__(name, data))
    monkeypatch.setattr(W, "get", lambda job, name: box.get(name))
    monkeypatch.setattr(W, "start", lambda job: box.update({"thumb.png": _png(), "thumb.json": json.dumps(
        {"layout": "goli-cards", "finish": "molten", "colour": "#2b7bff"}).encode()}))
    style = W.make("p", {"title": "t"}, [], tmp_path / "t.png", poll_seconds=0)
    assert style == "scene:goli-cards|molten|#2b7bff" and Image.open(tmp_path / "t.png").size == (1280, 720)


def test_a_finished_video_gives_its_story():
    story = W.story_of("golide-long-2026-12-22")
    assert "7 cents" in story["script"] and "cBf_vImVP10" in story["model_url"]
