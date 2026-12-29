import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from reel_sound import cut, find  # noqa: E402

WORDS = [{"w": w, "start": i * .5, "end": i * .5 + .4} for i, w in enumerate("You record a video. It is long. GoClip opens soon.".split())]


def test_a_sentence_is_cut_whole_and_its_words_move_up():
    assert find(WORDS, "GoClip opens...soon") == (7, 9)
    spans, said, starts = cut(WORDS, ["You record...video", "GoClip opens...soon"], 6)
    assert [w["w"] for w in said] == ["You", "record", "a", "video.", "GoClip", "opens", "soon."]
    assert spans[0][1] <= WORDS[4]["start"] and spans[1][0] >= WORDS[6]["end"]
    assert starts[0] == 0 and abs(said[4]["start"] - starts[1]) < .06
