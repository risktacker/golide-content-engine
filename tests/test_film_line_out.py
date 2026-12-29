import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("film_line_out", Path(__file__).parents[1] / "tools" / "film_line_out.py")
flo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flo)
SRT = "1\n00:00:01,000 --> 00:00:02,000\nYou pay for the minutes.\n\n2\n00:00:02,200 --> 00:00:04,000\nFree gives you 20 minutes\n\n3\n00:00:04,000 --> 00:00:05,000\nwith a small GoClip tag.\n\n4\n00:00:05,400 --> 00:00:06,000\nGoClip opens soon.\n"


def test_the_sentence_goes_and_the_rest_moves_up():
    rows = flo.cues(SRT)
    a, b = flo.span(rows, "Free gives you", "GoClip tag")
    assert (a, b) == (1, 2)
    left = flo.without(rows, [(a, b, 2.1, 5.2)])
    assert [r[2] for r in left] == ["You pay for the minutes.", "GoClip opens soon."]
    assert flo.stamp(left[1][0]) == "00:00:02,300"
