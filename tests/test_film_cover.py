"""2026-12-25: a film's cover shows the film, never its closing logo card."""
import importlib.util
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("cv2")
spec = importlib.util.spec_from_file_location("film_cover", Path(__file__).parents[1] / "tools/film_cover.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def test_the_moments_are_different_and_never_the_closing_card():
    rng = np.random.default_rng(1)
    card = np.full((360, 640, 3), 250, np.uint8)
    scenes = [np.kron(rng.integers(0, 255, (9, 16, 3), np.uint8), np.ones((40, 40, 1), np.uint8)) for _ in range(4)]
    frames = [(t / 4, scenes[int(t / 16)] if t < 64 else card, 0.0) for t in range(1, 80)]
    got = c.choose(frames, 20)
    assert len(got) == 3 and all(c.apart(g, card) > 14 for g in got)
    assert all(c.apart(a, b) > 10 for i, a in enumerate(got) for b in got[i + 1:])


def test_the_ground_is_never_plain_white_and_the_name_is_escaped():
    white = np.full((360, 640, 3), 255, np.uint8)
    assert all(int(x[1:3], 16) < 200 for x in c.stage([white], white))
    assert "<b>" not in c.page("A<b>", "", [white] * 3, ("#111111", "#222222"))
