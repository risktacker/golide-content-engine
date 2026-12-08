"""Owner 2026-12-08: word-by-word headline on the big lines; the laptop push-in into the real page."""
from golide_engine.edit import compose


def test_headline_words_pop_on_their_times(tmp_path):
    edit = {"format": "long", "duration": 3.0, "captions": [], "scenes": [
        {"type": "headline", "start": 0.0, "duration": 3.0, "data": {"punch": "billion", "words": [
            {"text": "Ten", "t": 0.2}, {"text": "billion", "t": 0.5}, {"text": "dollars", "t": 0.9}]}}]}
    html = compose.Composer("long").build(edit, tmp_path / "o").read_text()
    assert ">billion<" in html and "#E8C268" in html and "back.out(2)" in html


def test_laptop_with_page_pushes_into_it(tmp_path, monkeypatch):
    shot = tmp_path / "page.png"
    shot.write_bytes(b"x")
    c = compose.Composer("long")
    c.object3d(0.0, 4.0, {"object": "laptop", "parts": [], "at": 1.0, "screen": str(shot)})
    html = "".join(c.parts) + "".join(c.tweens)
    assert "-pg" in html and "scale:2.6" in html
