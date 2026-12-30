"""The other man of a podcast with one man on each camera (30 Dec 2026)."""
import numpy as np

from golide_engine.goclip import listener as L


def test_the_shots_of_one_camera_are_put_together():
    rng = np.random.default_rng(1)
    a, b = (rng.uniform(0, 255, 64 * 36).astype(np.float32) for _ in range(2))
    film = np.stack([a] * 20 + [b] * 8 + [a] * 12 + [b] * 4) + rng.normal(0, 3, (44, 64 * 36)).astype(np.float32)
    found = L.shots(film, 100)
    assert [(s["from"], s["to"]) for s in found] == [(100, 105), (105, 107), (107, 110), (110, 111)]
    assert [len(c) for c in L.cameras(found)] == [2, 2]


def test_only_a_still_mouth_is_a_listener():
    t = np.arange(0, 8, .08)
    stir = [(x, .01 if 2 <= x < 5 else .1) for x in t]                  # he speaks, listens for 3 s, speaks again
    (a, z), = L.still(stir, .1, .1, 8)
    assert 1.9 < a < 2.8 and 4.2 < z < 5.1
    assert L.still([(x, .1) for x in t], .1, .1, 8) == []


def test_each_moment_stands_once_and_he_is_alone_in_between():
    got = L.places(40, [(0, 40)], [3.0, 2.4, 2.0, 1.6, 4.0, 5.5])
    assert len({i for _, _, i in got}) == len(got) >= 3
    assert got[0][0] >= 1.5 and sum(z - a for a, z, _ in got) <= .45 * 40 + .01
    assert all(b[0] - a[1] >= 2.4 for a, b in zip(got, got[1:]))
    assert all(z - a <= [3, 2.4, 2, 1.6, 4, 5.5][i] / L.SLOW + .02 for a, z, i in got)      # never longer than what was filmed
    assert L.places(40, [(0, 3)], [3.0]) == [] and L.places(40, [(0, 40)], []) == []


def test_the_frames_are_split_where_he_stands():
    who = object()
    plan = L.lay([{"from": 0, "to": 20, "row": ("one", who, None)}], [{"seconds": 3.2}], 20)
    assert [g["row"][0] for g in plan] == ["one", "two", "one"] and plan[0]["to"] == plan[1]["from"] and plan[1]["to"] == plan[2]["from"] and plan[-1]["to"] == 20
