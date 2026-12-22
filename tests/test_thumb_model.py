"""Owner direction 2026-11-01: thumbnails and covers modelled on the source, with a little brand."""

from PIL import Image

from golide_engine.vector.thumb_model import BRAND_GOLD, add_mark, clean_layout, modelled_prompt, place_text

LAYOUT = {"their_text": "BILLS NEVER END", "our_text": "LOSSES NEVER END", "highlight": "never",
          "text_zone": "bottom-left", "text_lines": 2, "text_case": "upper", "text_style": "outline",
          "text_size": "large", "text_color": "#ffffff", "highlight_color": "#5fe0c0", "box_color": "",
          "subject": "MacBook Pro", "action": "a hand touching the screen", "subject_zone": "right",
          "subject_size": "large", "subject_angle": "three-quarter", "background": "scene",
          "bg_colors": ["#ffffff", "#cccccc"], "background_note": "desk", "extras": ["arrow"], "mood": "bold"}


def test_brand_gold_always_wins_and_no_faces_are_asked_for():
    layout = clean_layout(LAYOUT)
    assert layout["highlight_color"] == BRAND_GOLD
    prompt = modelled_prompt("T", "", layout, False)
    assert "no faces" in prompt.lower() and "hand touching the screen" in prompt
    assert "gold" in prompt and "arrow" in prompt
    assert "reference image" not in prompt.lower()   # the source is never handed to the image model


def test_words_and_mark_are_set_on_the_picture():
    layout = clean_layout(LAYOUT)
    blank = Image.new("RGB", (1280, 720), (40, 40, 40))
    out = add_mark(place_text(blank, layout), layout)
    assert out.size == (1280, 720) and out.tobytes() != blank.tobytes()
    assert place_text(blank, dict(layout, text_zone="none")).tobytes() == blank.tobytes()
