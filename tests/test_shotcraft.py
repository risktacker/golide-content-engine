from pathlib import Path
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


def test_target_follows_the_demo_card_rule():
    small = {"x": 700, "y": 300, "w": 96, "h": 96}
    below = {"x": 400, "y": 1400, "w": 700, "h": 300}
    good = {"x": 600, "y": 200, "w": 560, "h": 300}
    assert sc.pick_target([small, below, good]) == good
    assert sc.pick_target([small, below]) is None


def test_readout_puts_a_short_number_big():
    r = sc.readout("79.6k stars", "on GitHub", "https://github.com/remotion-dev/remotion")
    assert r["eyebrow"] == "github.com" and r["big"] == "79.6k" and r["line1"] == "stars"
    assert sc.readout("Make videos with code", "", "https://x.dev")["big"] == ""


def test_pages_become_the_crash_zoom_clip(tmp_path, monkeypatch):
    edit = {"scenes": [{"type": "browser_shot", "start": 0, "duration": 4.0,
                        "data": {"url": "https://a.dev", "highlights": [{"label": "125 shots", "sub": "ready"}]}},
                       {"type": "photo", "start": 4, "duration": 2, "data": {}}]}
    full = tmp_path / "p1-full.png"; full.write_bytes(b"x")
    hires = tmp_path / "p1-focus3.png"; hires.write_bytes(b"x")
    monkeypatch.setattr(sc, "capture_targets", lambda urls, out, frame_w=1920: {"p1": {
        "full": str(full), "pageH": 3000, "card": {"x": 600, "y": 200, "w": 560, "h": 300}, "hires": str(hires),
        "url": "https://a.dev"}})
    def fake_render(jobs, out, browser=None):
        for j in jobs:
            Path(j["video"]).parent.mkdir(parents=True, exist_ok=True); open(j["video"], "wb").write(b"v")
            assert j["data"]["big"] == "125" and j["frames"] == 120
    monkeypatch.setattr(sc, "render_clips", fake_render)
    monkeypatch.setattr(sc, "_asset", lambda p, public: p)
    assert sc.apply_to_edit(edit, tmp_path) == 1
    assert edit["scenes"][0]["type"] == "recipe_clip" and edit["scenes"][1]["type"] == "photo"


def test_numbers_and_things_become_repo_clips(tmp_path, monkeypatch):
    from golide_engine.edit import repo_scenes as rs
    edit = {"scenes": [{"type": "stat_counter", "start": 0, "duration": 3, "data": {"value": 125, "label": "shots"}},
                       {"type": "object3d", "start": 3, "duration": 3, "data": {"object": "chair"}},
                       {"type": "object3d", "start": 6, "duration": 3, "data": {"object": "custom"}}]}
    monkeypatch.setattr(rs, "manim_number", lambda d, dur, fmt, out, scheme=None: tmp_path / "n.mp4")
    def nothing(name, dur, fmt, out):
        raise RuntimeError("no model")
    monkeypatch.setattr(rs, "blender_thing", nothing)
    made = rs.apply_to_edit(edit, tmp_path, "long")
    assert made == {"manim": 1, "blender": 0}
    assert [s["type"] for s in edit["scenes"]] == ["recipe_clip", "object3d", "object3d"]
    job = rs.blender_job("office chair", 2.0, "short", tmp_path)
    assert job["commands"][1]["params"]["query"] == "office chair" and job["render"]["width"] == 720


def test_3d_blocks_are_premium():
    from golide_engine.edit import editor
    sc = lambda t, kind, d: {"type": kind, "start": t, "duration": d, "data": {}}
    scenes = [sc(0, "browser_shot", 3), sc(3, "object3d", 2), sc(5, "metaphor", 4), sc(9, "photo", 2), sc(11, "object3d", 3)]
    out = editor._premium_3d(scenes, [], "short")
    assert [s["type"] for s in out] == ["browser_shot", "metaphor", "photo"]
    assert out[0]["duration"] == 5 and out[2]["duration"] == 5          # the pictures before hold


def test_short_target_fits_the_square():
    wide = {"x": 600, "y": 200, "w": 560, "h": 300}      # 68% of 1920 at rest, 121% of a 1080 square
    fits = {"x": 600, "y": 200, "w": 380, "h": 290}
    assert sc.pick_target([wide], 1920) == wide and sc.pick_target([wide], 1080) is None
    assert sc.pick_target([wide, fits], 1080) == fits


def test_titles_carry_two_hashtags_and_posts_deep_links():
    from golide_engine.youtube_metadata import deep_links, social_caption, title_with_hashtags
    m = {"hashtags": ["ClaudeCode", "AI"], "format": "long"}
    t = title_with_hashtags("Claude Code Skills Explained", m)
    assert t.count("#") >= 2 and len(t) <= 100 and t.startswith("Claude Code Skills Explained")
    assert title_with_hashtags("A #b #c", m) == "A #b #c"
    s = title_with_hashtags("Five tools", {"format": "short"})
    assert s.count("#") >= 1 and "#Shorts" in s
    assert social_caption("Claude Code Skills", dict(m, description="x"), 500).split("\n")[0].count("#") >= 2
    links = deep_links("I use Perplexity and then Claude, and Perplexity again")
    assert links[0] == ("Perplexity", "https://golidee.com/ai-tools/perplexity")
