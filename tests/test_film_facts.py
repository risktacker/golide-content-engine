"""2026-12-24: a client film started in Studio from a website alone."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("film_facts", Path(__file__).parents[1] / "tools/film_facts.py")
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)
GOOD = {"product": "Posy", "about": "A 3D pot of flowers", "kind": "consumer app", "for": "friends", "problem": "hard to say", "facts": ["a", "b", "c", "d"]}


def test_only_a_whole_answer_passes():
    assert f.check(GOOD) == []
    assert f.check({**GOOD, "facts": ["a"]}) and f.check({**GOOD, "problem": ""}) and f.check({**GOOD, "about": "x" * 71})


def test_the_brief_needs_a_website():
    assert f.brief({"site": "https://posy.garden"}) == [] and f.brief({"site": "posy"}) and f.brief({})


def test_what_he_typed_wins_and_his_note_reaches_the_writer():
    d = f.join({"site": "https://posy.garden", "contact": "me@posy.garden", "note": "Show the pot"}, {**GOOD, "contact": "x@posy.garden"})
    assert d["contact"] == "me@posy.garden" and "Show the pot" in d["facts"][-1] and d["site"] == "https://posy.garden"
