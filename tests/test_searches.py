"""A title carries a phrase people really type (owner 2026-12-27)."""
from golide_engine.youtube.searches import searched_title

OLD = "Watch Tower Arms Catch a Starship Super Heavy Booster"
FACTS = "SpaceX launched Starship Flight 16; Mechazilla caught the booster."
BOX = lambda seed: ["starship flight 16", "starship flight 16 live"] if "starship" in seed.lower() else []


def _ask(*answers):
    left, packets = list(answers), []
    def ask(rules, packet, schema):
        packets.append(packet)
        return left.pop(0)
    ask.packets = packets
    return ask


def test_the_searched_words_the_voice_never_said_are_backed_by_the_facts():
    good = "SpaceX Starship Flight 16: Mechazilla Catches the Booster"
    ask = _ask({"phrase": "starship flight 16", "title": good})
    assert searched_title(ask, OLD, ["Starship"], "The booster is caught.", FACTS, look=BOX) == good
    assert "starship flight 16 live" in ask.packets[0]


def test_an_invented_search_or_number_is_sent_back_once_then_the_old_title_stays():
    bad = {"phrase": "starship secrets", "title": "Starship Secrets Nobody Told You"}
    wrong_number = {"phrase": "starship flight 16", "title": "Starship Flight 16 Did It 99 Times"}
    ask = _ask(bad, wrong_number)
    assert searched_title(ask, OLD, ["Starship"], "The booster is caught.", FACTS, look=BOX) == OLD
    assert "not in SEARCHES" in ask.packets[1]


def test_no_searches_or_no_fit_or_no_model_changes_nothing():
    assert searched_title(None, OLD, ["zzz"], "", look=BOX) == OLD
    assert searched_title(_ask({"phrase": "", "title": ""}), OLD, ["Starship"], "", look=BOX) == OLD
    def down(*a): raise RuntimeError("no credit")
    assert searched_title(down, OLD, ["Starship"], "", look=BOX) == OLD
