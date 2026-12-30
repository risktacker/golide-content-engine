from golide_engine.goclip import clip, pro_edit


def test_edit_sheet_times_words_from_the_clips_own_zero():
    words = [clip.Word(9.0, 9.5, "before"), clip.Word(10.2, 10.6, "Motorola"), clip.Word(10.6, 11.0, "phone"), clip.Word(21.0, 21.2, "after")]
    m = clip.Moment(**{**{f: "" for f in ("title", "hook", "reason")}, "start": 10.0, "end": 20.0, "score": 80})
    got = clip.edit_sheet(words, m, {"hook_text": "Hook"}, {"rules": "{\"must\": [\"x\"]}", "creator": "MKBHD"}, {})
    assert [w["text"] for w in got["words"]] == ["Motorola", "phone"]
    assert got["words"][0]["start"] == 0.2 and got["rules"] == {"must": ["x"]} and got["hook_text"] == "Hook"


def test_a_broken_edit_is_refused():
    clip_info = {"width": 1080, "height": 1920, "duration": 40.0, "sound": True}
    assert pro_edit.problems(dict(clip_info), clip_info, []) == []
    bad = pro_edit.problems({"width": 1920, "height": 1080, "duration": 20.0, "sound": False}, clip_info, [4.5])
    assert len(bad) == 4


def test_the_cover_is_one_real_frame_never_the_check_grid(tmp_path):
    import pytest
    cv2 = pytest.importorskip("cv2")
    import subprocess
    clip = tmp_path / "final.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=1080x1920:r=30:d=4", "-pix_fmt", "yuv420p", str(clip)], check=True)
    got = cv2.imread(str(pro_edit.cover(clip, tmp_path / "c.jpg")))
    assert got.shape[:2] == (960, 540)


def test_the_tag_shows_twice_and_leaves_the_rest_of_the_video_alone(tmp_path):
    import subprocess
    import pytest
    cv2 = pytest.importorskip("cv2")
    clip, out = tmp_path / "final.mp4", tmp_path / "brand.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=1080x1920:r=30:d=14", "-f", "lavfi", "-i",
                    "sine=d=14", "-pix_fmt", "yuv420p", str(clip)], check=True)
    pro_edit.brand(clip, out)
    a, b = pro_edit.probe(clip), pro_edit.probe(out)
    assert (b["width"], b["height"], b["sound"]) == (1080, 1920, True) and abs(a["duration"] - b["duration"]) < 0.1

    def busy(t):
        cap = cv2.VideoCapture(str(out)); cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        _, frame = cap.read(); cap.release()
        top = pro_edit.BRAND_TOP
        return frame[top:top + 64].std() > 10, frame[:top - 4].std() < 3 and frame[top + 70:].std() < 3
    assert [busy(t)[0] for t in (1, 5, 9, 13)] == [False, True, False, True]
    assert all(busy(t)[1] for t in (1, 5, 9, 13))


def test_the_tag_follows_the_brand_kit(tmp_path):
    import pytest
    Image = pytest.importorskip("PIL.Image")
    ours = Image.open(pro_edit.brand_tag(tmp_path / "a.png"))
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (400, 100), (0, 0, 255, 255)).save(logo)
    theirs = Image.open(pro_edit.brand_tag(tmp_path / "b.png", {"name": "My Clips", "lead": "", "color": "#00FF00"}, logo)).convert("RGBA")
    bare = Image.open(pro_edit.brand_tag(tmp_path / "c.png", {"name": "My Clips", "lead": ""})).convert("RGBA")
    pixels = set(theirs.getdata())
    assert ours.height == theirs.height == 64
    assert (0, 0, 255, 255) in pixels and (0, 255, 0, 255) in pixels
    assert bare.width < theirs.width and (0, 0, 255, 255) not in set(bare.getdata())     # no logo given: never ours


def test_the_blocks_come_from_the_editors_report(tmp_path):
    assert pro_edit.shots(tmp_path) == []
    (tmp_path / "report.json").write_text('{"shots": [{"at": 3.4, "what": "Grid", "from": "x"}, "bad"]}')
    assert pro_edit.shots(tmp_path) == [{"at": 3.4, "what": "Grid"}]


def test_views_come_back_and_one_broken_account_never_stops_the_rest():
    from golide_engine.goclip import publish
    sent = []

    def call(method, path, payload=None):
        if payload:
            sent.append(payload)
            return {}
        if path.endswith("/results"):
            return {"accounts": [{"id": "bad", "platform": "youtube"}, {"id": "ok", "platform": "youtube"}],
                    "results": [{"id": "r1", "platform": "youtube", "content_id": "v1", "account_id": ""},
                                {"id": "r2", "platform": "instagram", "content_id": "m1", "account_id": "ig"},
                                {"id": "r3", "platform": "instagram", "content_id": "m2", "account_id": "ig2"}]}
        if path.endswith("bad"):
            raise RuntimeError("expired")
        return {"channel_id": "C1", "name": path[-3:]}

    class Api:
        def __init__(self, answer): self.answer = answer
        def videos(self): return self
        def reports(self): return self
        def list(self, **_): return self
        def query(self, **_): return self
        def execute(self, **k): return self.answer

    def client(_cred, service="youtube", _version="v3"):
        return Api({"items": [{"id": "v1", "snippet": {"channelId": "C1", "publishedAt": "2026-12-20T00:00:00Z"},
                               "statistics": {"viewCount": "50", "likeCount": "2"}}]} if service == "youtube" else {"rows": [["v1", 71.24]]})

    def instagram(_cred, content):
        if content == "m2":
            raise RuntimeError("gone")
        return {"like_count": 4, "comments_count": 1}

    got = {r["id"]: r for r in publish.read_stats(call, client, instagram)}
    assert got["r1"] == {"id": "r1", "views": "50", "likes": "2", "comments": None, "kept_pct": 71.2}
    assert got["r2"]["likes"] == 4 and "r3" not in got and sent[0]["results"]


def test_the_kits_caption_colour_reaches_the_plain_cut(monkeypatch):
    monkeypatch.setattr(clip, "TRACKER", clip.TRACKER)
    was = clip.TRACKER
    clip.use_kit({"caption_color": "red"})
    assert clip.TRACKER == was
    clip.use_kit({"caption_color": "#12AB34"})
    assert clip.TRACKER == "&H34AB12&"


def test_two_cards_are_offered_only_when_two_cards_stand(tmp_path, monkeypatch):
    from golide_engine.goclip import talkers
    video = tmp_path / "goclip-01.mp4"
    clean, cards, seg = clip.clean_path(video), clip.cards_path(video), tmp_path / "seg.mp4"
    monkeypatch.setattr(clip, "probe", lambda _: {"width": 1920, "height": 1080})
    for kinds, offered in ((["one", "wide"], False), (["one", "two"], True)):
        clean.write_text("clean"); seg.write_text("seg"); cards.unlink(missing_ok=True)

        def frame(_, out, *_source, kinds=kinds):
            out.write_text("framed")
            return [{"from": i, "to": i + 1, "kind": k} for i, k in enumerate(kinds)]
        monkeypatch.setattr(talkers, "frame", frame)
        assert bool(clip.talker_frames(seg, clean, cards)) is offered
        assert cards.exists() is offered and clean.read_text() == "clean"      # Claude always keeps the clean clip too


def test_the_captions_lines_are_written_for_the_editor(tmp_path, monkeypatch):
    import json
    import sys
    from golide_engine.goclip import auto_edit
    (tmp_path / "public").mkdir()
    words = [{"start": i * .4, "end": i * .4 + .3, "text": w} for i, w in enumerate("The biggest flaw is weight.".split())]
    (tmp_path / "clip.json").write_text(json.dumps({"words": words, "duration": 3}))
    monkeypatch.setattr(auto_edit, "loud_words", lambda _clip, ws: [1.0] * len(ws))
    monkeypatch.setattr(sys, "argv", ["pro_edit", "lines", str(tmp_path)])
    pro_edit.main()
    lines = json.loads((tmp_path / "captions.json").read_text())
    assert [w["text"] for line in lines for w in line["words"]] == ["The", "biggest", "flaw", "is", "weight"]
