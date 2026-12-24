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
