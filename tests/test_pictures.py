import io
import json

from PIL import Image

from golide_engine.engine import pictures


def _pic(seed, size=(1280, 720)):
    import random
    r = random.Random(seed)
    im = Image.new("RGB", (9, 8))
    im.putdata([(r.randrange(256),) * 3 for _ in range(72)])
    out = io.BytesIO()
    im.resize(size).save(out, "JPEG", quality=95)
    return out.getvalue()


class Tube:
    def __init__(self, titles):
        self.titles, self.asked = titles, 0

    def search(self):
        return self

    def list(self, **k):
        self.asked += 1
        self.k = k
        return self

    def execute(self, **k):
        return {"items": [{"id": {"kind": "youtube#channel"}, "snippet": {"title": self.titles[0]}}] + [{"id": {"videoId": f"{self.asked}v{n}"}, "snippet": {"title": t, "description": "", "channelTitle": "c"}}
                          for n, t in enumerate(self.titles)]}


def _get(url):
    if "commons" in url:
        return json.dumps({"query": {"pages": {"1": {"index": 1, "title": "File:OpusClip office.jpg", "imageinfo": [
            {"mime": "image/jpeg", "width": 2000, "url": "https://up/x.jpg", "thumburl": "https://up/opus"}]},
            "2": {"index": 2, "title": "File:Something else.jpg", "imageinfo": [{"mime": "image/jpeg", "width": 2000, "url": "https://up/no"}]}}}}).encode()
    if "maxres2" in url or "https://up/opus" in url:
        return _pic(url)
    raise OSError("404")


def test_eight_are_reached_by_searching_and_a_namesake_is_not_taken(tmp_path):
    src = tmp_path / "s"
    src.mkdir()
    (src / "01-photo.png").write_bytes(_pic("a"))
    (src / "01-top.png").write_bytes(_pic("b"))
    sources = [{"ok": True, "url": "https://news.com/a", "title": "News", "headline": [1, 2, 3, 4], "photos": ["01-photo.png"], "top": "01-top.png"}]
    names = ["OpusClip", "Alexandra Botez", "Andrea Botez", "Content Rewards", "GoClip"]
    tube = Tube([*names, *(f"{n} again" for n in names), "Somebody else"])
    got = pictures.collect(sources, src, tmp_path / "real", lambda: [{"name": n, "query": n, "also": "", "kind": "event"} for n in names], tube, get=_get)
    assert len(got) >= pictures.NEED and sum(g["kind"] == "photo" for g in got) >= pictures.NEED
    assert not any("Somebody" in g["shows"] or "Something" in g["shows"] for g in got)
    assert all((tmp_path / "real" / g["file"]).exists() for g in got) and any(g["shows"].endswith("News") for g in got)
    assert not any("[1, 2" in g["shows"] for g in got)
    assert tube.asked <= pictures.SEARCHES


def test_the_same_or_a_blank_picture_is_never_kept_twice(tmp_path):
    a = pictures.Album(tmp_path)
    assert a.add(_pic(1), "x", "https://a.com", "photo") and not a.add(_pic(1, (900, 506)), "x", "https://b.com", "photo")
    flat = io.BytesIO()
    Image.new("RGB", (1280, 720), "white").save(flat, "JPEG")
    assert not a.add(flat.getvalue(), "x", "u", "photo") and not a.add(_pic(2, (300, 200)), "x", "u", "photo")


def test_a_picture_goes_to_its_scenes_and_never_a_third_time():
    items = [{"file": "r01.jpg", "shows": "Alex", "source": "a.com", "kind": "photo", "size": [1, 1]}]
    beats = [{"id": f"b{n}", "said": "x"} for n in range(4)]
    pictures.deal(items, beats, lambda text: [{"id": f"b{n}", "pictures": [1, 1, 9]} for n in range(4)])
    assert [bool(b.get("real")) for b in beats] == [True, True, False, False] and len(beats[0]["real"]) == 1


def test_a_stranger_talking_about_a_product_is_not_the_product():
    video = lambda title, channel, d="": {"title": title, "channelTitle": channel, "description": d}  # noqa: E731
    opus, botez = {"name": "OpusClip", "kind": "product"}, {"name": "Botez Sisters", "kind": "person"}
    assert pictures._theirs(opus, video("New editor", "OpusClip")) and not pictures._theirs(opus, video("OpusClip tutorial 2026", "Bob"))
    assert pictures._theirs(botez, video("We played hustlers", "BotezLive", "the Botez sisters")) and not pictures._theirs(botez, video("Botez Sisters drama", "Bob"))
    assert pictures._theirs({"name": "Starship", "kind": "event"}, video("Starship lands", "Space fan"))
