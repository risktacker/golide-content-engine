"""Owner 2026-12-24: a script needs a storyteller; Shorts are stories and get the time a story needs."""
import json
from datetime import datetime, timezone
from pathlib import Path

from golide_engine.engine import storyteller as st
from golide_engine.engine.content_rules import length_target
from golide_engine.engine.story import CLOSE_MODEL, delivery_problems, script_offer, story_instructions
from golide_engine.orchestration import owner_changes as oc, pick
from golide_engine.orchestration.reels import reels_payload
from golide_engine.youtube import breakouts as bo


class DB:
    def execute(self, *a):
        return None


def _spec(tmp_path, fmt="long"):
    spec = {"id": "p1", "format": fmt, "title": "slot",
            "replace_model": {"url": "https://www.youtube.com/watch?v=aaaaaaaaaaa", "requested_at": "1",
                              "transcript": "booster engine cutoff " * 40}}
    path = tmp_path / "p1.json"
    path.write_text(json.dumps(spec))
    work = tmp_path / "work"
    work.mkdir()
    return spec, path, work


def _asker(told):
    def ask(rules, packet, schema, tokens, label):
        return {"told": told(packet), "why": "x", "subject": "Starship flight 16 catch"}
    return ask


class YT:
    """Only what model_from_link reads."""
    def videos(self):
        return self

    def list(self, **k):
        return self

    def execute(self):
        return {"items": []}


def test_a_broadcast_is_replaced_by_a_creator_who_tells_the_same_event(tmp_path, monkeypatch):
    spec, path, work = _spec(tmp_path)
    found = {"url": "https://www.youtube.com/watch?v=bbbbbbbbbbb", "title": "How SpaceX Caught It", "channel": "C",
             "views": 9, "duration_seconds": 700, "description": ""}
    monkeypatch.setattr(bo, "find_breakouts", lambda *a, **k: [found])
    assert oc.apply_replace(spec, path, work, DB(), "p1", YT(), transcript=lambda u: "so here is what happened " * 120,
                            ask=_asker(lambda p: "here is what happened" in p))
    assert spec["source_breakout"]["url"] == found["url"] == spec["replace_model"]["url"]
    assert spec["replace_model"]["pasted_url"].endswith("aaaaaaaaaaa")
    assert spec["model_transcript"].startswith("so here is")
    # Studio's copy still holds his pasted link: the choice survives the next claim
    spec["replace_model"] = {"url": "https://www.youtube.com/watch?v=aaaaaaaaaaa", "requested_at": "1"}
    assert oc.keep_replaced(spec, path, work) and spec["replace_model"]["url"] == found["url"]


def test_with_nobody_telling_it_the_broadcast_is_never_condensed(tmp_path, monkeypatch):
    spec, path, work = _spec(tmp_path)
    monkeypatch.setattr(bo, "find_breakouts", lambda *a, **k: [])
    oc.apply_replace(spec, path, work, DB(), "p1", YT(), transcript=lambda u: "", ask=_asker(lambda p: False))
    assert "model_transcript" not in spec


def test_a_told_video_stays_his_choice(tmp_path):
    spec, path, work = _spec(tmp_path)
    oc.apply_replace(spec, path, work, DB(), "p1", YT(), transcript=lambda u: "", ask=_asker(lambda p: True))
    assert spec["source_breakout"]["url"].endswith("aaaaaaaaaaa") and spec["model_transcript"]


def test_listener_keeps_only_places_that_are_in_the_script():
    ask = lambda *a: {"story": "s", "lost": [{"words": "Booster is coming in hot", "problem": "who says it"},
                                               {"words": "never said", "problem": "x"}]}
    assert [x["words"] for x in st.listen(ask, "Wow. Booster is coming in hot!")["lost"]] == ["Booster is coming in hot"]


def test_screen_talk_goes_back_and_condensing_wants_one_storyteller():
    assert any("screen" in p for p in delivery_problems("Ship is there on the right hand side of your screen. " * 1))
    assert "ONE STORYTELLER" in CLOSE_MODEL
    assert "just saw" not in script_offer("long") and "golidee" in script_offer("long")


def test_a_short_is_as_long_as_its_story():
    assert length_target("short")["words_max"] == 380
    ricks, theory = length_target("short", 60), length_target("short", 171)
    assert ricks["words_max"] < 170 and 360 <= theory["words_min"] and theory["words_max"] <= 410
    assert length_target("short", 900) == length_target("short")          # a long video condensed to a Short


def test_a_short_already_our_length_is_retold_not_copied():
    model = "you are jensen huang the ceo of nvidia and you are the king of the ai gold rush"
    assert st.copied(model, model) == 1.0
    assert st.copied("picture running the one shop every miner has to walk into and nobody else sells the tools", model) == 0
    text = story_instructions("short", 150, retell=True)
    assert "RETELL IT" in text and "A STORY, NEVER A REVIEW" in text
    assert "RETELL IT" not in story_instructions("long", 900, close_model=True)


def test_story_channels_have_no_end_date():
    sources = bo.load_sources()
    later = datetime(2027, 6, 1, tzinfo=timezone.utc)
    assert "@afterhourtheories" in bo.focus_channels(sources, later, "short")
    assert "@nateherk" not in bo.focus_channels(sources, later, "short")
    assert "@nateherk" in bo.focus_channels(sources, later, "long")


def test_the_pick_for_a_short_is_the_story(monkeypatch):
    vids = [{"url": f"https://www.youtube.com/watch?v={c * 11}", "title": t, "views": v}
            for c, t, v in (("c", "New app review", 9), ("d", "How He Lost $6 Billion", 5))]
    monkeypatch.setattr(bo, "find_breakouts", lambda *a, **k: list(vids))
    sent = {}

    class Bridge:
        def link_slots(self):
            return [{"job_id": "s1", "format": "short", "scheduled_at": "1"}]

        def suggest(self, job, picked):
            sent[job] = picked["title"]
            return True
    pick.run(Bridge(), None, ask=lambda *a: {"best": [1], "why": "story"})
    assert sent == {"s1": "How He Lost $6 Billion"}


def test_a_short_over_90_seconds_goes_to_facebook_as_a_video():
    def fb(seconds):
        payload = reels_payload(content_id="x", metadata={"title": "T", "tags": ["ai", "nvidia"]}, video_ref="r2://v.mp4",
                                cover_ref=None, youtube_video_id="y", owner_voice_ref="", seconds=seconds)
        return next(v for v in payload["variants"] if v["platform"] == "facebook")["title"]
    assert fb(60) == "" and fb(150)


def test_story_ends_open_and_close_on_the_story_only_when_switched_on():
    from golide_engine.edit import shotkit
    edit = {"format": "long", "scenes": [
        {"type": "host", "start": 0, "duration": 3.6, "data": {"place": "studio"}},
        {"type": "steps", "start": 3.6, "duration": 50, "data": {}},
        {"type": "host", "start": 53.6, "duration": 6, "data": {"place": "studio"}},
        {"type": "follow_cta", "start": 59.6, "duration": 3, "data": {}}]}
    assert shotkit.protected({**edit, "story_ends": False}) == {0, 2, 3}
    assert shotkit.protected({**edit, "story_ends": True}) == {3}
    assert shotkit.story_ends({"format": "short", "story_ends": True}) is False
