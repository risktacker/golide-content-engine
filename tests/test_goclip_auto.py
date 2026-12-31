"""The ready edit only shows what is said, when it is said, and never on top of something else."""
from golide_engine.goclip import auto_edit as A

def said(text):
    t, out = 0.2, []
    for w in text.split():
        out.append({"start": round(t, 3), "end": round(t + .3, 3), "text": w}); t += .35
    return out

W = said("So today we look at the new Home View from Apple . It costs $349 and it does video calls, home controls, and music. "
         "That is 50 percent more than the old one and I honestly would not buy it at 1,299 dollars. In 2026 there are two of them.")

def test_figures_are_shown_as_said():
    n = lambda t: next(A.number_said(W, i) for i, w in enumerate(W) if w["text"].startswith(t))
    assert (n("$349")["prefix"], n("$349")["value"]) == ("$", 349)
    assert (n("50")["value"], n("50")["suffix"]) == (50, "%")
    assert (n("1,299")["prefix"], n("1,299")["group"]) == ("$", True)
    assert n("2026")["group"] is False
    assert n("two") is None

def test_nothing_unsaid_reaches_the_screen(tmp_path):
    no = [{"type": "number", "quote": "It costs $500"}, {"type": "list", "quote": "it does video calls,", "items": ["gaming", "video calls"]},
          {"type": "trend", "quote": "more than the old one", "label": "profits", "direction": "up"}, {"type": "picture", "quote": "from Apple", "name": "Samsung"},
          {"type": "phrase", "quote": "I love it so much"}, {"type": "dance", "quote": "from Apple"}]
    assert [A.block_from(p, W, tmp_path, 0) for p in no] == [None] * 6
    ok = A.block_from({"type": "list", "quote": "it does video calls,", "items": ["video calls", "home controls", "music"]}, W, tmp_path, 0)
    assert [i["at"] for i in ok["items"]] == sorted(i["at"] for i in ok["items"]) and len(ok["items"]) == 3
    label = A.block_from({"type": "number", "quote": "It costs $349", "label": "stock price"}, W, tmp_path, 0)["label"]
    assert "stock" not in label

def test_half_a_sentence_and_ordinary_words_get_no_picture(tmp_path):
    words = said("I checked my calendar and I cannot figure any group that this is for. It has a seven inch screen.")
    assert A.block_from({"type": "phrase", "quote": "cannot figure any group"}, words, tmp_path, 0) is None
    assert A.block_from({"type": "phrase", "quote": "I cannot figure any group that this is for"}, words, tmp_path, 0)
    assert A.block_from({"type": "picture", "quote": "checked my calendar", "name": "calendar", "wikipedia": "Calendar"}, words, tmp_path, 0) is None
    n = A.block_from({"type": "number", "quote": "a seven inch screen"}, words, tmp_path, 0)
    assert (n["value"], n["label"]) == (7, "inch screen")


def test_a_line_on_screen_never_says_the_opposite_of_the_speaker(tmp_path):
    words = said("I actually don't think this first offering is very convincing. It is like the Nest Hub or the Echo Hub. It is cheaper than the Echo Show though.")
    b = lambda **p: A.block_from(p, words, tmp_path, 0)
    assert b(type="phrase", quote="first offering is very convincing") is None
    assert b(type="phrase", quote="don't think this first offering is very convincing")
    assert b(type="trend", quote="this first offering is very convincing", label="offering", direction="up") is None
    assert b(type="versus", quote="like the Nest Hub or the Echo Hub", items=["Nest Hub", "Echo Hub"]) is None
    assert b(type="versus", quote="cheaper than the Echo Show", items=["Nest Hub", "Echo Show"])


def test_a_list_keeps_what_was_said_and_drops_the_rest(tmp_path):
    words = said("He has a bunch of smart lights and wants a smart doorbell and a smart thermostat.")
    got = A.block_from({"type": "list", "quote": "a smart doorbell", "items": ["smart lights", "smart doorbell", "robot vacuum", "smart thermostat"]}, words, tmp_path, 0)
    assert [i["text"] for i in got["items"]] == ["Smart lights", "Smart doorbell", "Smart thermostat"]


def test_a_list_leaves_out_the_listener_and_the_next_verb(tmp_path):
    for text in ("I used to be the one that cuts the onions cuts the tomatoes nice mixes the flour and the cakes yes so pretty much that was my role",
                 "I used to be the one that cuts the onions, cuts the tomatoes. Nice. Mixes the flour and the cakes. Yes. So pretty much that was my role."):
        for items in (["onions cuts", "tomatoes nice mixes", "flour"], ["onions", "tomatoes", "flour", "cakes"]):
            got = A.block_from({"type": "list", "quote": "cuts the onions", "items": items}, said(text), tmp_path, 0)
            assert [i["text"] for i in got["items"]][:3] == ["Onions", "Tomatoes", "Flour"], (text[:60], items, got)
    words = said("he taught me everything customer service from handling customers sharing the smile being good to customers and the like")
    got = A.block_from({"type": "list", "quote": "sharing the smile", "items": ["handling customers", "sharing the smile being good", "being good to customers"]}, words, tmp_path, 0)
    assert [i["text"] for i in got["items"]] == ["Handling customers", "Sharing the smile", "Being good to customers"], got


def test_before_and_after_only_where_something_changed(tmp_path):
    words = said("Someone who has smart lights and is ready to go all in with a doorbell. The price went from 99 dollars to 349 dollars.")
    b = lambda **p: A.block_from(p, words, tmp_path, 0)
    assert b(type="change", quote="has smart lights and is ready to go all in", items=["smart lights", "ready to go all in"]) is None
    assert b(type="change", quote="went from 99 dollars to 349 dollars", items=["99 dollars", "349 dollars"])


def test_the_mistakes_of_24_december_are_gone(tmp_path):
    """Seen in real ready edits: "7 / Minutes And", a 6 for "Gen 6", a climbing line nobody spoke of, Google's mark on Amazon."""
    words = said("My video took seven minutes and 46 seconds. The new chip is the Snapdragon Gen 6 and I use the OnePlus 15 daily. We see a home view display today. "
                 "It is like the Google Nest Hub or the Amazon Echo Hub. It has a two -day battery life. The phone is insanely good two -day value, fast, and light. "
                 "There is a bigger difference in GPU than people say. Sales of smart speakers went up again. Prices are not going up.")
    b = lambda **p: A.block_from(p, words, tmp_path, 0)
    n = b(type="number", quote="seven minutes and 46 seconds", label="minutes")
    assert (n["value"], n["label"]) == (7, "minutes and 46 seconds")
    assert b(type="number", quote="Gen 6", label="generation") is None
    assert b(type="number", quote="OnePlus 15", label="model number") is None
    assert b(type="number", quote="two -day battery life", label="battery life")["label"] == "day battery life"
    assert b(type="trend", quote="home view display", label="home view display", direction="up") is None
    assert b(type="trend", quote="smart speakers went up", label="smart speakers", direction="up")
    assert b(type="trend", quote="Prices are not going up", label="prices", direction="up") is None
    google = A.find(words, "Google Nest Hub")
    assert words[google[0]]["start"] < A.next_name(words, google[0], "Google") <= A.next_name(words, google[0], "Google Nest Hub Max")
    until = A.next_name(words, google[0], "Google")
    assert words[A.find(words, "Amazon")[0]]["start"] == until
    items = b(type="list", quote="insanely good two -day value, fast, and light", items=["insanely good", "fast", "light", "stuff"])["items"]
    assert [i["text"] for i in items] == ["Insanely good two day value", "Fast", "Light"]
    assert not any(A.NOT.match(w) for w in ("went", "want", "percent", "important", "different")) and all(A.NOT.match(w) for w in ("don't", "isnt", "won’t", "never"))
    cams = said("They worked on doorbells and thermostats and security cameras now of that size.")
    got = A.block_from({"type": "list", "quote": "doorbells and thermostats", "items": ["doorbells", "thermostats", "security cameras"]}, cams, tmp_path, 0)
    assert got["items"][-1]["text"] == "Security cameras"
