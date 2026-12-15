from golide_engine.edit import shotcraft as sc


def test_words_mark_the_accent():
    assert sc.words_of("Show the *real* tool")[2] == {"text": "real", "accent": True}


def test_page_camera_lands_on_the_named_spot():
    page = {"full_height": 3000, "highlights": [{"phrase": "pricing plans", "rects": [[100, 1800, 400, 60]]}],
            "headline": [100, 80, 800, 90], "title": "Tool"}
    keys = sc.page_keys(page, 90, (1080, 1040), "pricing")
    assert keys[0]["frame"] == 0 and keys[-1]["frame"] == 89
    assert keys[1]["cy"] == 1830 and keys[1]["zoom"] > keys[0]["zoom"]


def test_captions_hold_until_the_next():
    words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4} for i, w in enumerate("one two. three four five six seven".split())]
    caps = sc.captions(words)
    assert caps[0]["text"] == "one two." and caps[0]["dur"] == caps[1]["from"] - caps[0]["from"]


def test_build_cuts_on_the_lines(tmp_path):
    lines = [{"start": 0, "end": 2}, {"start": 2, "end": 4}]
    rows = [{"kind": "title", "words": "A *b*"}, {"kind": "number", "value": "7", "label": "repos"}]
    p = sc.build(rows, lines, [{"word": "A", "start": 0, "end": 1}], public=tmp_path)
    assert [s["from"] for s in p["shots"]] == [0, 60] and p["shots"][1]["value"] == "7"
