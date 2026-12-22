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
