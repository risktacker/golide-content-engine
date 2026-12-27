"""Published videos get the searched name everywhere and lose nothing (owner 2026-12-24)."""
import json
from pathlib import Path

from golide_engine.goclip.publish import add_names


class Yt:
    def __init__(self, snippet): self.snippet, self.sent = snippet, None
    def videos(self): return self
    def list(self, part, id): self.out = {"items": [{"snippet": self.snippet}]}; return self
    def update(self, part, body): self.sent = body; self.out = {}; return self
    def execute(self, **k): return self.out


def go(snippet, **row):
    yt = Yt(snippet)
    assert add_names(lambda *a: {}, [{"id": "x", "account": "a", "names": ["MKBHD", "Marques Brownlee"], **row}], client=lambda c: yt) == 0
    return yt.sent


def test_the_name_is_added_and_nothing_is_lost():
    s = go({"title": "Home View", "description": "What it does.\n\nCredit: https://youtu.be/x\n\n#apple #shorts", "categoryId": "22", "tags": ["apple", "marques brownlee"], "defaultLanguage": "en"},
           title="MKBHD: Home View #mkbhd")["snippet"]
    assert s["title"] == "MKBHD: Home View #mkbhd" and s["description"].startswith("MKBHD: What it does.") and s["description"].endswith("#apple #shorts #MKBHD")
    assert "https://youtu.be/x" in s["description"] and s["tags"] == ["MKBHD", "Marques Brownlee", "apple"] and s["defaultLanguage"] == "en"


def test_a_video_that_has_it_is_left_alone_and_an_empty_description_works():
    assert go({"title": "MKBHD x #mkbhd", "description": "MKBHD says. #mkbhd", "tags": ["MKBHD", "Marques Brownlee"], "categoryId": "22"}) is None
    assert go({"title": "T", "description": "", "categoryId": "22"})["snippet"]["description"] == "MKBHD\n\n#MKBHD"


def test_every_title_in_the_list_carries_its_name():
    for v in json.loads(Path("config/title-updates.json").read_text())["videos"]:
        assert len(v["title"]) <= 100
        if v["title"]:
            words = " ".join(w for w in v["title"].split() if not w.startswith("#")).lower()
            assert any(n.lower() in words for n in v["names"]) and "#" in v["title"], v
