"""2026-12-24: a client's full video, 1 to 5 minutes with our AI voice."""
from golide_engine.edit import client_video as c


def said(text, step=0.4):
    return [{"word": w, "start": round(i * step, 2), "end": round(i * step + 0.3, 2)} for i, w in enumerate(text.split())]


def test_scenes_are_whole_sentences_and_cover_every_frame():
    words = said("You open the app and nothing works. " * 3 + "Then you find the one button that fixes it all for you today. " * 3 + "Done.")
    made = c.beats(words)
    assert all(b["said"].endswith(".") for b in made) and all(b["seconds"] >= c.SHORTEST for b in made)
    assert sum(b["frames"] for b in made) == round((words[-1]["end"] + c.HOLD) * c.FPS)
    assert made[0]["start"] == 0 and (made[0]["role"], made[-1]["role"]) == ("opening", "ending")
    assert len({b["id"] for b in made}) == len(made)


def test_a_long_sentence_is_cut_at_a_comma():
    made = c.beats(said("word " * 34 + "here, " + "word " * 20 + "end."))
    assert len(made) == 2 and made[0]["said"].endswith("here,")


def test_the_words_fit_the_minutes():
    assert c.script_problems("word " * 300, 2) == []
    assert c.script_problems("word " * 200, 2) and c.script_problems("word " * 400, 2)
    assert c.script_problems("word " * 149 + "[sad]", 1)


def test_captions_file():
    srt = c.captions(said("Hello there my friend. Good to see you."))
    assert srt.startswith("1\n00:00:00,000 --> 00:00:01,500\nHello there my friend.") and "\n2\n" in srt
