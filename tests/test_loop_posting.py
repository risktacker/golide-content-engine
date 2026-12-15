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
            raise MissingKeys("missing UPLOAD_POST_API_KEY")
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
