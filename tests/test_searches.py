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


COURSE_TITLE = "Claude for Beginners: 12 Concepts Explained, No Coding Needed"


def test_a_title_that_reads_like_a_course_is_sent_back_and_never_goes_out():
    from golide_engine.youtube.searches import course_words
    good = "Claude 2.0: The Only 12 Concepts You Need to Know"
    look = lambda seed: ["claude for beginners", "claude 2.0", "claude tutorial"]
    ask = _ask({"phrase": "claude 2.0", "title": "Claude 2.0 Explained: 12 Concepts"}, {"phrase": "claude 2.0", "title": good})
    script = "People call it Claude 2.0. Here are 12 concepts."
    assert searched_title(ask, COURSE_TITLE, ["claude"], script, look=look) == good
    assert "claude for beginners" not in ask.packets[0] and "reads like a course" in ask.packets[1]
    assert searched_title(_ask({"phrase": "", "title": good}), COURSE_TITLE, ["zzz"], script, look=lambda s: []) == good
    def down(*a): raise RuntimeError("no credit")
    left = searched_title(down, COURSE_TITLE, ["claude"], script, look=look)
    assert left == "Claude: 12 Concepts, No Coding Needed" and not course_words(left)


def test_ordinary_words_are_no_course_and_the_year_ahead_may_be_said():
    from datetime import date

    from golide_engine.youtube.searches import _years, course_words
    for title in ("Of Course Apple Did It Again", "Boris Cherny Built Claude Code. Here's How He Uses It", "The Only 12 Concepts You Need to Know in 2027"):
        assert course_words(title) == []
    assert _years(date(2026, 12, 28)) == {"2026", "2027"} and _years(date(2027, 3, 1)) == {"2027"}
