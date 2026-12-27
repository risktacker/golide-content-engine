"""Big tech news leads only while it is trending: several channels, 48 hours, real views (owner 2026-12-27)."""
from datetime import datetime, timedelta, timezone

from golide_engine.youtube import trending

NOW = datetime(2026, 12, 27, 6, tzinfo=timezone.utc)


def _video(vid, title, channel, hours, views, seconds=600):
    return {"id": vid, "snippet": {"title": title, "channelId": channel, "channelTitle": channel, "categoryId": "28",
                                   "publishedAt": (NOW - timedelta(hours=hours)).isoformat()},
            "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": f"PT{seconds}S"}}


NEWS = [_video("a", "Tesla Roadster is finally here", "c1", 10, 400_000), _video("b", "The Tesla Roadster explained", "c2", 12, 300_000),
        _video("c", "I drove the Tesla Roadster", "c3", 9, 90_000), _video("d", "Gemini tips for work", "c4", 20, 90_000),
        _video("e", "Tesla Roadster from last week", "c5", 90, 9_000_000)]


def _patch(monkeypatch, videos):
    monkeypatch.setattr(trending.yt, "_chart_videos", lambda *a: list(videos))
    monkeypatch.setattr(trending.yt, "_channel_upload_ids", lambda *a, **k: {})
    monkeypatch.setattr(trending.yt, "_search_ids", lambda *a, **k: {})
    monkeypatch.setattr(trending.yt, "_fetch", lambda *a, **k: [])
    monkeypatch.setattr(trending.yt, "_call", lambda *a, **k: {})


def test_a_story_of_three_channels_in_48_hours_is_trending_and_an_old_or_lonely_one_is_not(monkeypatch):
    _patch(monkeypatch, NEWS)
    rows = trending.trending(None, NOW, {})
    assert {r["url"][-1] for r in rows} == {"a", "b", "c"}
    assert rows[0]["trend"]["channels"] == 3 and rows[0]["trend"]["per_hour"] >= trending.PER_HOUR


def test_two_channels_are_not_a_trend(monkeypatch):
    _patch(monkeypatch, NEWS[:2])
    assert trending.trending(None, NOW, {}) == []


def test_the_small_question_can_say_no_and_a_failure_leaves_the_model_channels(monkeypatch):
    _patch(monkeypatch, NEWS)
    assert trending.first(None, lambda *a: {"best": [], "why": "ordinary day"}, [], NOW) == []
    got = trending.first(None, lambda *a: {"best": [1, 99], "why": "launch"}, ["Old title"], NOW)
    assert len(got) == 1 and got[0]["style"] == "goli" and got[0]["trend"]["name"]
    def down(*a): raise RuntimeError("quota")
    assert trending.first(None, down, [], NOW) == [] and trending.first(None, None, [], NOW) == []


def test_the_morning_pick_puts_the_trend_before_the_model_channels(monkeypatch):
    from golide_engine.orchestration import pick
    model = {"url": "https://www.youtube.com/watch?v=MMMMMMMMMMM", "title": "Claude tutorial"}
    news = {"url": "https://www.youtube.com/watch?v=NNNNNNNNNNN", "title": "Tesla Roadster", "trend": {"name": "Tesla Roadster", "channels": 3, "per_hour": 70000}}
    monkeypatch.setattr("golide_engine.youtube.breakouts.find_breakouts", lambda *a, **k: [model])
    monkeypatch.setattr("golide_engine.orchestration.history.used_source_videos", lambda *a: set())
    monkeypatch.setattr(pick, "our_titles", lambda *a: [])
    monkeypatch.setattr(pick, "name_it", lambda p, ask: p)
    class Bridge:
        sent = {}
        def link_slots(self): return [{"job_id": "a", "format": "long", "scheduled_at": "1"}]
        def suggest(self, job, p): self.sent[job] = p; return True
    for rows, first in (([news], news), ([], model)):
        monkeypatch.setattr("golide_engine.youtube.trending.first", lambda *a, rows=rows: rows)
        pick.run(Bridge(), None, NOW, ask=lambda *a: {})
        assert Bridge.sent["a"]["url"] == first["url"]
    assert "trend" not in Bridge.sent["a"]


def test_a_holiday_is_no_tech_trend_and_one_name_never_fills_the_list(monkeypatch):
    xmas = [_video(f"x{i}", "This is Christmas", f"x{i}", 5, 900_000) for i in range(5)]
    many = [_video(f"t{i}", f"Tesla Roadster take {i}", f"t{i}", 10, 200_000) for i in range(12)]
    _patch(monkeypatch, xmas + many)
    rows = trending.trending(None, NOW, {})
    assert len(rows) == trending.PER_STORY and all("Tesla" in r["title"] for r in rows)


def test_a_name_and_its_number_told_by_the_same_videos_are_one_story_and_a_story_without_a_long_video_says_so(monkeypatch, capsys):
    shorts = [_video(f"s{i}", f"Astra 6.3 {w}", f"s{i}", 10, 200_000, 40) for i, w in enumerate(("arrives", "tested", "shocks", "wins"))]
    _patch(monkeypatch, shorts)
    assert [s["search"] for s in trending.stories(shorts, NOW) if "Astra" in s["search"]] in (["Astra 6.3"], ["6.3 Astra"])
    assert trending.trending(None, NOW, {}) == []
    assert "trending_no_long_video" in capsys.readouterr().out
