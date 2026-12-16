"""ShotCraft's ready-made shots (owner 2026-12-16, "Wire."): picks keep the rules, finished shots never show a figure
nobody said, the repo's name, or a sample text left unswapped."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.edit import shotkit  # noqa: E402


def test_catalog_has_the_repos_shots_without_pages_or_counters():
    shots = shotkit.catalog()
    assert len(shots) >= 100
    assert all(s["words"] and not s["page"] and not s["static"] for s in shots)
    assert not any(s["id"] in shotkit.SWAP_BREAKS for s in shots)
    assert not any(shotkit.invents_numbers(s) for s in shots)


def test_picks_no_repeat_back_to_back_and_two_uses_at_most():
    shots = {"a": {}, "b": {}}
    scenes = [{"scene": i} for i in range(6)]
    picks = [{"scene": 0, "shot": "a"}, {"scene": 1, "shot": "a"}, {"scene": 2, "shot": "b"}, {"scene": 3, "shot": "a"},
             {"scene": 4, "shot": "a"}, {"scene": 5, "shot": "zzz"}]
    kept = shotkit.check_picks(picks, scenes, shots)
    assert [k["scene"] for k in kept] == [0, 2, 3]


def test_screen_refuses_unsaid_numbers_repo_name_and_samples():
    assert shotkit.screen_problems("14 DAYS vs 1 PROMPT", "it takes weeks", ["weeks"], [])
    assert shotkit.screen_problems("made with video-shotcraft", "x", [], [])
    assert shotkit.screen_problems("Storyboard keyframes", "x", ["Install"], ["Storyboard keyframes"])
    assert not shotkit.screen_problems("Install it in 10 minutes 01 02", "install it in 10 minutes", ["Install"], [])


def test_palette_keeps_dark_shots_dark():
    assert shotkit.palette("midnight", "sky") == "skynight"
    assert shotkit.palette("porcelain", "sky") == "sky"
    assert shotkit.palette("ember", "paper") == "graphite"
