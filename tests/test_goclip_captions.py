"""Captions as a layer of their own (30 Dec 2026)."""
import hashlib
import re
from pathlib import Path

from golide_engine.goclip import caption_layer as C

ROOT = Path(__file__).resolve().parents[1]


def test_the_live_captions_are_the_code_that_draws_the_file():
    code = b"".join((ROOT / "remotion" / f).read_bytes() for f in ("library/styles.tsx", "library/captions.tsx", "library/kit.tsx", "preview/preview.tsx", "preview/remotion-shim.ts"))
    assert (ROOT / "app/captions/source.txt").read_text().strip() == hashlib.sha256(code).hexdigest(), "run: node tools/build_caption_preview.mjs"


def test_the_styles_are_the_same_everywhere():
    drawn = re.search(r"CAPTION_LOOKS = \[(.*?)\]", (ROOT / "remotion/library/styles.tsx").read_text()).group(1)
    asked = re.search(r"CAPTION_LOOKS = \[(.*?)\]", (ROOT / "worker/goclip.js").read_text()).group(1)
    names = lambda t: set(re.findall(r"\w+", t))
    assert names(drawn) == names(asked) == set(C.LOOKS)


def test_a_style_is_cleaned():
    assert C.style_of("pill", "#4FB8FF") == {"look": "pill", "colour": "#4fb8ff", "variant": ""}
    assert C.style_of("rm -rf", "red", "x") == {"look": "block", "colour": C.COLOUR, "variant": ""}


def test_the_layer_of_a_library_edit_knows_where_the_graphics_stand():
    line = lambda a, z, t: {"from": a, "to": z, "words": [{"text": w, "at": a} for w in t.split()]}
    plan = {"duration": 20, "captions": [line(0, 2, "hello there"), line(4, 5, "Meta"), line(6, 7, "big line"), line(9, 10, "both men")], "scenes": [
        {"from": 0, "to": 4, "shot": "plain"}, {"from": 4, "to": 6, "shot": "snap", "block": {"items": [{"text": "Meta", "at": 4}]}},
        {"from": 6, "to": 8, "shot": "stack", "block": {"items": [{"text": "big line", "at": 6}]}}, {"from": 8, "to": 12, "shot": "plain", "two": True}]}
    got = C.of_plan(plan)
    assert got["pictures"] == [{"from": 4.0, "to": 6.0, "light": True}] and got["cards"] == [{"from": 8.0, "to": 12.0}]
    assert got["without"] == [{"from": 4.0, "to": 5.0}, {"from": 6.0, "to": 8.0}]          # said by the graphic itself: not written twice


def test_what_claude_says_about_the_spans_is_checked():
    got = C.layer([], 10, {"pictures": [{"from": -2, "to": 3}, {"from": 5, "to": 5}, {"to": 4}, {"from": 8, "to": 99}], "cards": "no"[:0]})
    assert got["pictures"] == [{"from": 0.0, "to": 3.0}, {"from": 8.0, "to": 10.0}] and got["cards"] == []
