import random
from datetime import datetime, timedelta, timezone

from golide_engine.distribution import loop
from golide_engine.distribution.adapters import MissingKeys, _facets

CFG = {"live": True, "gap_minutes": [30, 40], "hours_lusaka": [7, 23], "platforms": {
    "bluesky": {"loop": True, "kind": "short", "daily_cap": 2},
    "tiktok": {"loop": True, "kind": "card", "daily_cap": 2},
    "youtube": {"loop": False}}}
NOON = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)      # 12:00 Lusaka


class Mem:
    def __init__(self):
        self.d = {}

    def get(self, k, default):
        return self.d.get(k, default)

    def put(self, k, v):
        self.d[k] = v


def drafter(name, kind, recent):
    return [{"text": f"{name} tip {i} #AI #Tools", "replies": [], "link": "https://golidee.com/ai-tools/claude",
             "title": "t", "headline": "h" if kind == "card" else "", "points": []} for i in range(3)]


def test_turns_gaps_caps_and_missing_keys():
    store, posted = Mem(), []

    def publish(name, post):
        if name == "tiktok":
            raise MissingKeys("missing BUFFER_API_KEY")
        posted.append((name, post.text))
        return "ref"
    rep = loop.run(store, publish, drafter, lambda item, n: "https://img", now=NOON, rng=random.Random(1), cfg=CFG)
    assert {r["platform"]: r["status"] for r in rep} == {"bluesky": "posted", "tiktok": "waiting_for_keys"}
    st = store.d["loop/state.json"]
    gap = datetime.fromisoformat(st["bluesky"]["next_at"]) - NOON
    assert timedelta(minutes=30) <= gap <= timedelta(minutes=40)
    assert datetime.fromisoformat(st["tiktok"]["next_at"]) - NOON == timedelta(hours=3)
    assert loop.run(store, publish, drafter, lambda i, n: None, now=NOON + timedelta(minutes=10), cfg=CFG) == []
    loop.run(store, publish, drafter, lambda i, n: None, now=NOON + timedelta(minutes=45), rng=random.Random(2), cfg=CFG)
    loop.run(store, publish, drafter, lambda i, n: None, now=NOON + timedelta(minutes=95), cfg=CFG)
    assert len(posted) == 2                                     # the day's cap
    assert len(store.d["loop/queue-bluesky.json"]) == 1         # drafted once, used in order


def test_quiet_hours_and_dry_run():
    store = Mem()
    night = datetime(2026, 12, 16, 23, 0, tzinfo=timezone.utc)   # 01:00 Lusaka
    assert loop.run(store, lambda n, p: "x", drafter, lambda i, n: None, now=night, cfg=CFG) == []
    dry = dict(CFG, live=False)
    rep = loop.run(store, lambda n, p: 1 / 0, drafter, lambda i, n: None, now=NOON, cfg=dry,
                   ready=lambda n: None)
    assert all(r["status"] == "drafted" for r in rep) and store.d["loop/dry-bluesky.json"][0]["text"].startswith("bluesky")


def test_no_drafting_without_keys():
    calls = []
    rep = loop.run(Mem(), lambda n, p: "x", lambda *a: calls.append(a) or [], lambda i, n: None, now=NOON, cfg=CFG,
                   ready=lambda n: "missing KEY")
    assert not calls and all(r["status"] == "waiting_for_keys" for r in rep)


def test_bluesky_facets_are_byte_offsets():
    f = _facets("Try it — https://golidee.com #AI")
    link = next(x for x in f if x["features"][0]["$type"].endswith("#link"))
    assert "Try it — ".encode().__len__() == link["index"]["byteStart"]


def test_posts_start_from_news_and_links_are_tagged():
    from types import SimpleNamespace
    from golide_engine.distribution import drafts

    class Fake:
        def generate_json(self, instr, content, schema, **kw):
            assert "HAPPENING" in content and "Claude 6 ships" in content
            link = "https://golidee.com/ai-tools/claude"
            return SimpleNamespace(value={"posts": [
                {"news": "Claude 6 ships", "format": "use_it_today", "text": f"Claude 6 is out. Try it: {link} #AI #Claude",
                 "replies": [], "title": "t", "link": link, "headline": "", "points": []},
                {"news": "", "format": "just_dropped", "text": "no news #a #b", "replies": [], "title": "", "link": link,
                 "headline": "", "points": []},
                {"news": "x", "format": "just_dropped", "text": "bad link #a #b", "replies": [], "title": "",
                 "link": "https://evil.example", "headline": "", "points": []}]})
    out = drafts.draft(Fake(), "bluesky", "short", [], news=[{"title": "Claude 6 ships", "source": "HN", "url": "u"}])
    assert len(out) == 1
    assert out[0]["link"].endswith("utm_source=bluesky&utm_medium=social&utm_campaign=loop&utm_content=use_it_today")
    assert out[0]["link"] in out[0]["text"]
    assert drafts.draft(Fake(), "x", "thread", [], news=[]) == []      # nothing happening: nothing posted


def test_owner_hashtags_in_a_title_are_kept_for_the_upload():
    from golide_engine.youtube_metadata import title_with_hashtags, validate_upload_metadata
    m = {"format": "long", "title": "Claude Code Skills Explained #ClaudeCode #AI", "description": "d", "tags": []}
    try:
        validate_upload_metadata(m, {})
    except Exception as e:                # later checks may need a fuller record; the title part is what matters
        assert "hashtag" not in str(e)
    assert m["title"] == "Claude Code Skills Explained"
    assert title_with_hashtags(m["title"], m) .startswith("Claude Code Skills Explained #ClaudeCode #AI")


def test_a_missing_hashtag_or_a_loose_link_never_loses_a_draft():
    """2026-12-22: LinkedIn, Telegram and Whop were silent for days because drafts without hashtags were thrown away."""
    from types import SimpleNamespace
    from golide_engine.distribution import drafts

    class Fake:
        def generate_json(self, *a, **kw):
            return SimpleNamespace(value={"posts": [{"news": "n", "format": "just_dropped", "text": "A real tip.", "replies": [],
                    "title": "t", "link": "https://golidee.com/ai-tools/claude/?ref=1", "headline": "h", "points": [], "hashtags": []}]})
    out = drafts.draft(Fake(), "whop", "long", [], news=[{"title": "n", "source": "HN", "url": "u"}])
    assert len(out) == 1 and out[0]["text"].count("#") >= 2
    assert "https://golidee.com/ai-tools/claude?utm_source=whop" in out[0]["text"]


def test_an_empty_draft_waits_hours_not_minutes():
    store = Mem()
    loop.run(store, lambda n, p: "id", lambda *a: [], lambda i, n: None, now=NOON, cfg=CFG)
    at = datetime.fromisoformat(store.d["loop/state.json"]["bluesky"]["next_at"])
    assert at - NOON >= timedelta(hours=3)


def test_linkedin_is_never_on_the_loop():
    """Owner 2026-12-22: he chooses what goes to LinkedIn."""
    assert loop.config()["platforms"]["linkedin"]["loop"] is False


def test_the_owners_off_switch_stops_everything_before_any_spend(monkeypatch):
    """Owner 2026-12-26: "off them completely, don't delete the code"."""
    import datetime as dt
    noon = dt.datetime(2026, 12, 26, 10, tzinfo=dt.timezone.utc)
    from golide_engine.distribution import loop
    assert loop.config()["on"] is False
    assert loop.due(CFG, {}, noon) and loop.due({**CFG, "on": False}, {}, noon) == []
    from golide_engine.cli import main
    monkeypatch.setattr("sys.argv", ["golide", "loop-run"])
    assert main() == 0            # no storage, no key needed: it stops at the switch


def test_an_instagram_video_is_a_trial_even_when_the_setting_is_empty(monkeypatch):
    import json
    from golide_engine.orchestration import studio_social
    for value in ("", "off", "MANUAL"):
        monkeypatch.setattr(json, "loads", lambda s, v=value: {"instagram_trial": v})
        assert studio_social._instagram_trial() == "MANUAL"
