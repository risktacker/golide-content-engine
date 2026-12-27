"""2026-12-25 (owner): a video about a famous person shows the real one."""
import io
from types import SimpleNamespace as N

from PIL import Image

from golide_engine.engine import people


def _jpg(size=(1280, 720)):
    b = io.BytesIO(); Image.new("RGB", size, (90, 60, 40)).save(b, "JPEG"); return b.getvalue()


class Call:
    def __init__(self, answer): self.answer = answer
    def execute(self, **k): return self.answer


class YouTube:
    def search(self): return self
    def channels(self): return N(list=lambda **k: Call({"items": [
        {"id": "real", "statistics": {"subscriberCount": "900000"}, "snippet": {"title": "Derrick Downey Jr.", "customUrl": "@derrick", "thumbnails": {"high": {"url": "https://x/a=s800-c"}}}},
        {"id": "fan", "statistics": {"subscriberCount": "40"}, "snippet": {"title": "Derrick Downey Jr. fans", "thumbnails": {}}}]}))
    def list(self, **k):
        if k["type"] == "channel":
            return Call({"items": [{"snippet": {"channelId": c, "title": t}} for c, t in (("real", "Derrick Downey Jr."), ("fan", "Derrick Downey Jr. fans"), ("no", "Robert"))]})
        return Call({"items": [{"id": {"videoId": f"v{i}"}, "snippet": {"title": t}} for i, t in enumerate(("Maxine the squirrel is back", "Cooking for squirrels", "Third"))]})


def _found(tmp_path):
    got = people.find([{"name": "Derrick Downey Jr.", "main": True}], YouTube(), tmp_path, get=lambda u: _jpg((800, 800) if "x/" in u else (1280, 720)))
    next(e for e in got if e["kind"] == "page").update(ok=True, top="t.png", full="f.png")
    return got


def test_his_channel_his_face_and_his_videos(tmp_path):
    got = _found(tmp_path)
    assert [e["kind"] for e in got] == ["face", "still", "still", "page"]
    assert all(e["url"] == "https://www.youtube.com/@derrick" for e in got) and (tmp_path / "person1-face.png").exists()


LINES = [N(text=t) for t in ("This man is famous for feeding squirrels.", "In 2026 he put an app on the App Store.", "His name is Derrick Downey Jr.",
                             "More than a million people follow him", "to watch squirrels visit his patio.", 'Type this. "I am not a developer."')]


def test_they_stand_where_he_is_spoken_of(tmp_path):
    sources = [{"url": "https://claude.ai", "ok": True}] + _found(tmp_path)
    raw = {"scenes": [{"type": "metaphor", "first_line": i, "last_line": i} for i in range(5)] + [{"type": "prompt", "first_line": 5, "last_line": 5}]}
    for _ in range(2):                              # every round of repairs places them again, the same way
        assert people.place(raw, LINES, sources, []) == 4
        got = {i: (r["type"], sources[r["source"]]["kind"]) for i, r in enumerate(raw["scenes"]) if r.get("_person") is True}
        assert got == {0: ("photo", "still"), 2: ("photo", "face"), 3: ("source", "page"), 4: ("photo", "still")}
    assert raw["scenes"][5]["type"] == "prompt"


def test_the_misfit_check_leaves_him_alone(tmp_path):
    from golide_engine.edit.scene_writer import drop_misfit_pages
    face = _found(tmp_path)[0]
    edit = {"scenes": [{"type": "photo", "start": 0.0, "duration": 3.0, "data": {"url": face["url"], "image": str(tmp_path / face["photo"])}}],
            "plan_misses": [{"first_line": 0, "last_line": 0}]}
    assert drop_misfit_pages(edit, [{"word": "he", "start": 0.1}], [face], [N(start=0.0, end=3.0)]) == []


def test_only_the_changed_lines_are_written_again(tmp_path, monkeypatch):
    import json
    from golide_engine.edit import scene_writer as w
    sent = []
    monkeypatch.setattr(w, "put", lambda job, name, data, kind="": sent.append(name))
    old = [{"id": "b1", "frames": 90, "said": "a"}, {"id": "b2", "frames": 90, "said": "b"}]
    (tmp_path / "beats.json").write_text(json.dumps({"beats": old}))
    for i in ("b1", "b2"):
        (tmp_path / f"{i}.mp4").write_bytes(b"x")
    assert w.reuse("v", {"beats": [old[0], {"id": "b2", "frames": 60, "said": "b"}]}, tmp_path) == 1 and sent == ["b1.mp4"]


def test_a_founder_without_a_channel_keeps_his_wikipedia_picture(tmp_path, monkeypatch):
    from golide_engine.engine import source_capture
    page = lambda slug: [{"ok": True, "photo": "901-photo.png", "photos": ["901-photo.png"], "subject": "x", "url": f"https://en.wikipedia.org/wiki/{slug}", "picture_only": True}]
    class Nobody(YouTube):
        def list(self, **k): return Call({"items": []})
    ask = [{"name": "Dario Amodei", "main": True}]
    monkeypatch.setattr(source_capture, "subject_pictures", lambda names, folder, start: page("Dario_Amodei"))
    got = people.find(ask, Nobody(), tmp_path)
    assert [(e["person"], e["kind"]) for e in got] == [("Dario Amodei", "face")]
    monkeypatch.setattr(source_capture, "subject_pictures", lambda names, folder, start: page("Amodei"))
    assert people.find(ask, Nobody(), tmp_path) == []


def test_a_namesake_is_never_shown(tmp_path, monkeypatch):
    import json
    from golide_engine.engine import source_capture
    wiki = {"ok": True, "photo": "901-photo.png", "photos": ["901-photo.png"], "subject": "x", "url": "https://en.wikipedia.org/wiki/Derrick_Downey_Jr", "picture_only": True}
    monkeypatch.setattr(source_capture, "subject_pictures", lambda names, folder, start: [dict(wiki)])
    news = {"ok": True, "url": "https://gvwire.com/a", "title": "How AI helped", "lead": "Derrick Downey Jr., founder", "photo": "02-photo.png", "photos": ["02-photo.png"]}
    ask = [{"name": "Derrick Downey Jr.", "main": True}]
    no = lambda name, about: False
    got = people.find(ask, YouTube(), tmp_path, get=lambda u: json.dumps({"extract": "A snowboarder."}).encode(), same=no, pages=[news])
    assert [(e["kind"], e["photo"], e["url"]) for e in got] == [("face", "02-photo.png", "https://gvwire.com/a")]
    pages = [dict(wiki, subject="Derrick Downey Jr.")]
    assert people.strangers(pages, ask, got) == 1 and pages[0]["ok"] is False
    assert people.find(ask, YouTube(), tmp_path, get=lambda u: json.dumps({"extract": "x"}).encode(), same=no, pages=[]) == []
