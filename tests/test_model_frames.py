"""Owner 2026-12-01: the model video is read for its information only; what it names is captured by us."""
from golide_engine.engine import model_frames as mf
from golide_engine.engine.story import drop_checker_notes


def test_leads_from_screens():
    screens = [{"t": 12.0, "text": "Studio | @AlanBecker | 34.5M subscribers | $31,000"},
               {"t": 40.5, "text": "higgsfield.ai/mcp | youtube.com/watch?v=abc | golidee.com"}]
    got = mf.leads(screens)
    assert got["handles"] == ["AlanBecker"]
    assert got["urls"] == ["https://higgsfield.ai/mcp"]
    assert any("$31,000" in n for n in got["numbers"])


def test_pages_only_for_what_the_script_says():
    result = {"leads": {"handles": ["AlanBecker", "StrangerChannel"], "urls": ["https://higgsfield.ai/mcp",
                                                                              "https://randomtool.io"]}}
    script = "This is Alan Becker. Go to the Higgsfield website. Our build is on @golidetrial."
    pages = mf.pages_for(script, result)
    urls = [p["url"] for p in pages]
    assert "https://www.youtube.com/@golidetrial" in urls          # said in the script
    assert "https://www.youtube.com/@AlanBecker" in urls           # seen on his screen and named aloud
    assert "https://higgsfield.ai/mcp" in urls
    assert not any("Stranger" in u or "randomtool" in u for u in urls)   # on his screen only: never captured
    assert all(p["product"] for p in pages)


def test_checker_notes_never_reach_the_narration():
    script = ("[[0]] The creator says the RPM is around $5. [skeptical] RPM is not a universal payout rate and cannot "
              "by itself prove a channel's earnings.\n\n[[1]] The official channel showed 34.5 million subscribers, but "
              "those figures establish scale, not that a new channel can reproduce it. So our niche is stickman videos.")
    out, dropped = drop_checker_notes(script)
    assert len(dropped) == 2
    assert "[[0]]" in out and "[[1]]" in out
    assert "universal" not in out and "establish" not in out
    assert "So our niche is stickman videos." in out
    plain = "YouTube pays after 1,000 subscribers. AI is a production tool, not a paycheck."
    assert drop_checker_notes(plain) == (plain, [])


def test_find_a_topic_means_another_topic(tmp_path):
    """Owner 2026-12-02: the shown pick is rejected, the old script is cleared, promos are never picked."""
    import json
    import sqlite3
    from golide_engine.orchestration.owner_changes import apply_new_topic
    from golide_engine.orchestration.pick import choose
    from golide_engine.youtube.breakouts import makeable
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE stage_runs (production_id TEXT, stage TEXT)")
    db.execute("INSERT INTO stage_runs VALUES ('p', 'script')")
    (tmp_path / "script.txt").write_text("old")
    spec = {"new_topic": {"requested_at": "t1"}, "suggested_model": {"url": "https://www.youtube.com/watch?v=0PFOp-3L1mE"},
            "selected_topic_source": "x", "platform_demand": {"verdict": "pass"}}
    path = tmp_path / "spec.json"
    assert apply_new_topic(spec, path, tmp_path, db, "p")
    assert spec["rejected_models"] == ["https://www.youtube.com/watch?v=0PFOp-3L1mE"]
    assert "suggested_model" not in spec and "selected_topic_source" not in spec
    assert not (tmp_path / "script.txt").exists()
    assert db.execute("SELECT count(*) FROM stage_runs").fetchone()[0] == 0
    assert not apply_new_topic(spec, path, tmp_path, db, "p")          # once per press
    assert json.loads(path.read_text())["research_now"] is True
    assert not makeable({"title": "YouTube Recap 2026 #YouTubePartner"})
    assert makeable({"title": "I built an AI agent that runs my business"})
    picks = [{"url": "https://www.youtube.com/watch?v=aaaaaaaaaaa", "title": "Spotify Wrapped is here"},
             {"url": "https://www.youtube.com/watch?v=bbbbbbbbbbb", "title": "Claude Code full tutorial"}]
    assert choose(picks, set())["title"] == "Claude Code full tutorial"


def test_another_topic_is_not_waiting_for_the_voice(tmp_path):
    from golide_engine.orchestration.queue import waiting_for_voice
    work = tmp_path / "productions" / "p"
    work.mkdir(parents=True)
    (work / "script.txt").write_text("old script")
    spec = {"id": "p", "new_topic": {"requested_at": "t1"}}
    assert not waiting_for_voice(spec, tmp_path)
    (work / "new-topic-done.txt").write_text("t1\n")
    assert waiting_for_voice(spec, tmp_path)
