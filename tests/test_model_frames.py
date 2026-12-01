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
