"""The name people search is in the title, the hashtags, the description and the tags (owner 2026-12-24)."""
from golide_engine.youtube_metadata import title_with_hashtags, with_main_name

SCRIPT = "Banks still run on COBOL, and ChatGPT was asked to read it."


def test_a_title_without_the_name_gets_it_everywhere():
    m = with_main_name({"main_name": "COBOL", "format": "short", "title": "We don't touch that system", "description": "Why banks pay millions.\n\nMore.",
                        "hashtags": ["#banks", "#Cobol"], "tags": ["old code"], "keywords": ["bank software"]}, SCRIPT)
    assert m["title"] == "COBOL: We don't touch that system"
    assert m["description"].startswith("COBOL: Why banks") and m["tags"][0] == m["keywords"][0] == "COBOL"
    assert m["hashtags"] == ["#COBOL", "#banks"]
    assert title_with_hashtags(m["title"], m) == "COBOL: We don't touch that system #Shorts #COBOL #banks"


def test_a_title_that_has_it_stays_and_a_name_nobody_said_is_never_added():
    has = {"main_name": "ChatGPT", "format": "long", "title": "ChatGPT Reads Old Code", "description": "ChatGPT tried it.", "hashtags": ["#AI"], "tags": [], "keywords": []}
    m = with_main_name(has, SCRIPT)
    assert m["title"] == has["title"] and m["description"] == has["description"] and "#ChatGPT" in title_with_hashtags(m["title"], m)
    assert with_main_name({**has, "main_name": "MrBeast"}, SCRIPT)["title"] == has["title"]
    long = with_main_name({**has, "main_name": "COBOL", "title": "word " * 19 + "end"}, SCRIPT)
    assert len(long["title"]) <= 100 and long["title"].startswith("COBOL: ")


def test_a_person_is_named_never_called_the_creator():
    """Owner 2026-12-26: "Claude Code's Creator Just Revealed How He ACTUALLY Uses It" pulls nobody."""
    said = "Boris built Claude Code, and he uses it in 5 windows."
    m = with_main_name({"main_name": "Claude Code", "person": "Boris Cherny", "format": "long", "title": "Claude Code's Creator Shows How He Uses It",
                        "description": "How Claude Code is used.", "hashtags": ["#AI"], "tags": [], "keywords": []}, said)
    assert m["title"] == "Boris Cherny: Claude Code's Creator Shows How He Uses It"
    assert "Boris Cherny" in m["tags"] and "#BorisCherny" in m["hashtags"] and "#ClaudeCode" in m["hashtags"]
    good = "Boris Cherny Built Claude Code. Here's How He Uses It"
    assert with_main_name({**m, "title": good}, said)["title"] == good
    assert with_main_name({**m, "title": "Claude Code", "person": "Sam Altman"}, said)["title"] == "Claude Code"     # not in the story


def test_the_card_gets_our_title_once_and_a_bad_answer_changes_nothing(monkeypatch):
    monkeypatch.setattr("golide_engine.youtube.searches.urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    from golide_engine.orchestration.pick import name_it, run
    asked = []
    def ask(*a):
        asked.append(a)
        return {"title": "Boris Cherny Built Claude Code. Here's How He Uses It", "names": ["Boris Cherny", "Claude Code"]}
    card = {"url": "https://www.youtube.com/watch?v=vtI-k9Zt_LI", "title": "Claude Code's Creator"}

    class Bridge:
        sent = {}
        def link_slots(self): return [{"job_id": "a", "format": "long", "suggested_model": dict(card)}]
        def suggest(self, job, pick): self.sent[job] = pick; return True
    run(Bridge(), None, ask=ask)
    assert Bridge.sent["a"]["our_title"].startswith("Boris Cherny") and Bridge.sent["a"]["url"] == card["url"]
    name_it(Bridge.sent["a"], ask)
    assert len(asked) == 1
    assert name_it(card, lambda *a: {"title": "How He Uses It Every Day", "names": []}) is card


def test_the_title_he_saw_reaches_the_writer_only_for_that_video():
    from golide_engine.orchestration.production import model_video_metadata
    pick = {"url": "https://www.youtube.com/watch?v=vtI-k9Zt_LI", "our_title": "Boris Cherny Built Claude Code"}
    assert "Boris Cherny Built" in model_video_metadata(None, {"suggested_model": pick, "source_breakout": {"url": pick["url"]}})
    assert model_video_metadata(None, {"suggested_model": pick, "replace_model": {"url": "https://youtu.be/AAAAAAAAAAA"}}) == ""
