"""A new long video is announced everywhere, once, with its thumbnail and link (owner 2026-12-23)."""
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from golide_engine.distribution import announce as A
from golide_engine.distribution.loop import config

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
CFG = {"platforms": ["instagram", "facebook", "whop"], "within_hours": 72, "since": "2026-12-22T12:00:00+00:00"}


def _v(i, **k):
    return {"id": i, "snippet": {"title": k.get("title", "GPT Live 1.2"), "description": "About 7 cents a minute.\nhttps://x.y\n\nChapters\n0:00 Intro",
                                 "publishedAt": k.get("at", "2026-12-22T22:08:38Z"), "categoryId": k.get("cat", "28")},
            "status": {"privacyStatus": k.get("p", "public")}, "contentDetails": {"duration": k.get("d", "PT4M13S")}}


class YT:
    def __init__(self, videos):
        self.v = videos
        self._x = None

    def _r(self, x):
        return SimpleNamespace(execute=lambda **k: x)

    def channels(self):
        return SimpleNamespace(list=lambda **k: self._r({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]}))

    def playlistItems(self):
        return SimpleNamespace(list=lambda **k: self._r({"items": [{"contentDetails": {"videoId": v["id"]}} for v in self.v]}))

    def videos(self):
        return SimpleNamespace(list=lambda **k: self._r({"items": self.v}))


class Mem(dict):
    def put(self, k, v):
        self[k] = v


class Writer:
    calls = 0

    def generate_json(self, rules, source, schema, **k):
        Writer.calls += 1
        assert "http" not in source and "0:00" not in source
        return SimpleNamespace(value={p: {"text": f"{p}: our new video is up, 7 cents a minute", "hashtags": ["ChatGPT", "OpenAI"]} for p in schema["required"]})


def test_only_new_public_long_videos():
    yt = YT([_v("long"), _v("short", d="PT58S"), _v("private", p="private"), _v("trial", title="TRIAL: x"), _v("song", cat="10"), _v("old", at="2026-12-20T09:00:00Z")])
    assert [v["id"] for v in A.new_videos(yt, NOW, CFG)] == ["long"]


def test_once_per_platform_and_a_failure_is_retried_without_paying_again():
    Writer.calls, sent, broken = 0, [], {"whop": True}

    def send(name):
        def go(p):
            if broken.get(name):
                raise RuntimeError("HTTP 500")
            sent.append((name, p))
            return "ref"
        return go
    store, yt = Mem(), YT([_v("AAAAAAAAAAA")])
    to = {n: send(n) for n in CFG["platforms"]}
    go = lambda: A.run(store, yt, Writer(), lambda v: "https://r2/t.jpg", to, CFG, now=NOW)  # noqa: E731
    assert [r["status"] for r in go()] == ["announced", "announced", "failed"]
    broken.clear()
    assert [r["platform"] for r in go()] == ["whop"] and go() == []
    assert Writer.calls == 1 and [n for n, _ in sent] == ["instagram", "facebook", "whop"]
    by = dict(sent)
    assert "http" not in by["instagram"].text and by["instagram"].image_url
    assert "http" not in by["facebook"].text and by["facebook"].image_url and "https://youtu.be/AAAAAAAAAAA" in by["whop"].text


def test_a_made_up_number_is_sent_back():
    class Liar(Writer):
        n = 0

        def generate_json(self, rules, source, schema, **k):
            Liar.n += 1
            return SimpleNamespace(value={p: {"text": "saves 500 dollars" if Liar.n == 1 else "7 cents a minute", "hashtags": []} for p in schema["required"]})
    got = A.write(Liar(), {"title": "t", "description": "7 cents a minute"}, ["facebook"])
    assert Liar.n == 2 and "500" not in got["facebook"]["text"]


def test_every_listed_platform_has_a_sender_a_voice_and_linkedin_is_his():
    names = config()["announce"]["platforms"]
    assert not {"linkedin", "tiktok"} & set(names) and set(names) <= set(A.senders()) and set(names) <= set(A.VOICE) & set(A.LIMIT)


def test_the_loop_no_longer_hangs_on_the_static_post():
    text = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "loop-posting.yml").read_text(encoding="utf-8")
    assert "sections.static" not in text and "golide announce-run" in text


def test_the_old_static_post_is_gone():
    root = Path(__file__).resolve().parents[1]
    for gone in ("src/golide_engine/orchestration/static_automation.py", "src/golide_engine/engine/carousel.py",
                 ".github/workflows/content-distribution-scheduler.yml"):
        assert not (root / gone).exists()
    assert "static-automation-run" not in (root / "src/golide_engine/cli.py").read_text(encoding="utf-8")


def test_we_are_the_ones_in_the_video():
    from golide_engine.engine.story import CLOSE_MODEL, delivery_problems
    told = lambda t: any("narrates" in p for p in delivery_problems(t))  # noqa: E731
    assert told("The user said it was fast. Then the creator shows a chart.") and told("In his video it breaks.")
    assert not told("We asked it to count squats. Jensen Huang said demand is up. Every user wants this.")
    assert "word for word" in CLOSE_MODEL and "WE ARE THE ONES" in CLOSE_MODEL and "the creator called it" not in CLOSE_MODEL


def test_the_modelled_creator_is_credited_with_a_link():
    from golide_engine.orchestration.production import model_credit
    yt = SimpleNamespace(videos=lambda: SimpleNamespace(list=lambda **k: SimpleNamespace(
        execute=lambda **k: {"items": [{"snippet": {"channelTitle": "Nate Herk"}}]})))
    spec = {"source_breakout": {"url": "https://www.youtube.com/watch?v=cBf_vImVP10"}}
    assert model_credit(yt, spec) == "Inspired by Nate Herk: https://youtu.be/cBf_vImVP10"
    assert model_credit(None, spec) == "" and model_credit(yt, {}) == ""


def test_tiktok_goes_through_buffer_and_a_draft_stays_unpublished(monkeypatch):
    from golide_engine.distribution import adapters as D
    asked = []

    def req(url, data=None, headers=None, **k):
        if url.endswith("/uploads/url"):
            assert data["url"].startswith("https://r2/v.mp4")
            return {"id": "vid1", "status": "processing"}
        if "uploads" in url:
            assert data == b"jpg" and headers["Upload-Length"] == "3"
            return {"id": "asset1", "status": "ready"}
        q = data["query"]
        if "createPost" in q:
            asked.append(data["variables"]["i"])
            return {"data": {"createPost": {"post": {"id": "post1"}}}}
        if "assets(input" in q:
            return {"data": {"assets": {"edges": [{"node": {"id": "vid1", "status": "ready"}}]}}}
        if "channels" in q:
            return {"data": {"channels": [{"id": "x", "service": "youtube"}, {"id": "tt", "service": "tiktok"}]}}
        if "organizations" in q:
            return {"data": {"account": {"organizations": [{"id": "org"}]}}}
        return {"data": {"post": state}}
    state = {"status": "error", "error": {"message": "expired"}}
    monkeypatch.setenv("BUFFER_API_KEY", "k")
    monkeypatch.setattr(D, "_req", req)
    monkeypatch.setattr(D, "_picture", lambda u: b"jpg")
    monkeypatch.setattr("time.sleep", lambda s: None)
    p = D.Post(platform="tiktok", text="new video", title="T", image_url="https://r2/t.jpg")
    assert D.tiktok(p, draft=True) == "post1"
    assert asked[0]["saveToDraft"] and asked[0]["channelId"] == "tt" and asked[0]["assets"] == [{"image": {"id": "asset1"}}]
    import pytest
    with pytest.raises(RuntimeError, match="expired"):
        D.tiktok(p)
    # a Short or a clip is a video post: Buffer fetches it, TikTok's link comes back
    from golide_engine.providers.base import PublishRequest
    from golide_engine.providers.social_factory import provider_from_studio_credentials
    state.update(status="sent", error=None, externalLink="https://www.tiktok.com/@g/video/1")
    monkeypatch.setenv("GOLIDE_ENABLE_SOCIAL_PUBLISH", "1")
    done = provider_from_studio_credentials("tiktok", {"api_key": "k"}).publish(
        PublishRequest(post_id="p", variant_id="v", platform="tiktok", body="b", media_ref="https://r2/v.mp4?sig=1"))
    assert done.url.endswith("/video/1") and asked[-1]["assets"] == [{"video": {"id": "vid1"}}] and not asked[-1]["saveToDraft"]


def test_facebook_and_threads_get_a_real_picture_never_a_link_card(monkeypatch):
    video, copy = {"id": "AAAAAAAAAAA", "title": "T"}, {"text": "Our new video is up", "hashtags": ["AI"]}
    p = A.post_for("threads", video, copy, "https://r2/t.jpg")
    assert "http" not in p.text and p.image_url and p.replies == ["Watch the full video: https://youtu.be/AAAAAAAAAAA"]
    from golide_engine.distribution import adapters
    assert A.senders()["threads"] is adapters.threads and not hasattr(adapters, "threads_card")
