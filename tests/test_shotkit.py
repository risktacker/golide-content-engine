"""ShotCraft's ready-made shots (owner 2026-12-16, "Wire."): picks keep the rules, finished shots never show a figure
nobody said, the repo's name, or a sample text left unswapped."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.edit import shotkit  # noqa: E402


def test_catalog_has_the_repos_shots_without_pages_or_counters():
    shots = shotkit.catalog()
    assert len(shots) >= 50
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


def _edit(fmt="long"):
    sc = lambda t, s, d, **data: {"type": t, "start": s, "duration": d, "data": data}
    return {"format": fmt, "story_ends": False, "scenes": [
        sc("host", 0.0, 2.0, place="studio"), sc("host", 2.0, 3.0, place="studio"), sc("chapter_card", 5.0, 1.5),
        sc("host", 6.5, 3.0, place="studio"), sc("steps", 9.5, 3.0), sc("host", 12.5, 3.0, place="corner"),
        sc("host", 15.5, 3.0, place="studio"), sc("host", 30.0, 4.0, place="studio")]}


def test_goli_keeps_only_his_moments():
    long = shotkit.protected(_edit())
    assert {0, 3, 7} <= long and 1 not in long and 6 not in long          # hook, after the chapter, the close
    short = shotkit.protected(_edit("short"))
    assert short == {7}                                                   # a Short: only the close


def test_goli_beside_a_full_shot_steps_out():
    e = _edit()
    e["scenes"][4] = {"type": "recipe_clip", "start": 12.0, "duration": 4.0, "data": {"full": True, "video": "x.mp4",
                                                                                      "shotcraft": "a"}}
    shotkit.goli_minimal(e, {})
    assert not any(s["data"].get("place") == "corner" for s in e["scenes"])


def test_old_blocks_take_shots_only_proof_and_capped_3d_stay():
    sc = lambda t, s, d, **k: {"type": t, "start": s, "duration": d, "data": k}
    e = {"format": "short", "scenes": [sc("metaphor", 0, 3), sc("puppet_clip", 3, 3), sc("logo_tiles", 6, 3),
                                       sc("object3d", 9, 4), sc("browser_shot", 13, 3), sc("headline", 19, 3),
                                       sc("host", 40, 5, place="studio")]}

    class Line:
        text, start, end, words = "word " * 50, 0, 60, []
    assert [c["scene"] for c in shotkit.candidates(e, [Line()])] == [0, 1, 2, 5]


def test_only_real_commands_go_into_a_terminal():
    from golide_engine.edit.tutorial import real_command
    for ok in ("claude --version", "git commit -m \"x\"", "/init", "npx hyperframes render", "mkdir my-site"):
        assert real_command(ok), ok
    for no in ("One sentence", "Test it", "MCP tools", "Point domain to site", "Change test commit push"):
        assert not real_command(no), no


def test_long_goli_capped_between_opening_and_close():
    sc = lambda t, s, d, **data: {"type": t, "start": s, "duration": d, "data": data}
    e = {"format": "long", "story_ends": False, "scenes": [sc("host", 0.0, 2.0, place="studio"), sc("chapter_card", 2.0, 1.5),
                                      sc("host", 3.5, 3.0, place="studio"), sc("chapter_card", 6.5, 1.5),
                                      sc("host", 8.0, 3.0, place="studio"), sc("host", 30.0, 4.0, place="studio")]}
    keep = shotkit.protected(e)
    assert keep == {0, 2, 5}           # the opening, ONE beat in the middle (middle_max 1), the close


def test_long_shots_big_with_goli_standing_beside():
    e = _edit()
    e["_voice_cues"] = [{"start": 12.5, "value": "A"}, {"start": 13.0, "value": "B"}]
    e["scenes"][4] = {"type": "recipe_clip", "start": 9.5, "duration": 3.0, "data": {"big": True, "video": "x.mp4", "shotcraft": "a"}}
    e["scenes"][5] = {"type": "recipe_clip", "start": 12.5, "duration": 3.0, "data": {"big": True, "video": "y.mp4", "shotcraft": "b"}}
    shotkit.goli_minimal(e, {})
    side = [s for s in e["scenes"] if s["type"] == "host" and s["data"].get("place") == "side"]
    assert len(side) == 1 and side[0]["start"] == 9.5 and side[0]["duration"] == 6.0     # one Goli for the run
    assert [c["value"] for c in side[0]["data"]["cues"]] == ["A", "B"]


def test_no_goli_fallback_missing_shots_stop_the_video(tmp_path):
    import pytest
    with pytest.raises(RuntimeError):
        shotkit.apply_to_edit(_edit(), tmp_path, [])


def test_claude_lists_sent_as_text_are_restored():
    from golide_engine.providers.anthropic_text import fit_schema
    got = fit_schema({"picks": '[{"scene": 3, "shot": "a", "next": ["b"], "why": "x"}]'}, shotkit._pick_schema())
    assert got["picks"][0]["shot"] == "a"


def test_shots_that_print_their_own_figures_are_not_offered():
    ids = {s["id"] for s in shotkit.catalog()}
    assert not ids & shotkit.OWN_FIGURES


class _Line:
    def __init__(self, text, start, end):
        self.text, self.start, self.end, self.words = text, start, end, []


def _merge_case():
    host = lambda s, d, at: {"type": "host", "start": s, "duration": d,
                             "data": {"place": "studio", "cues": [{"start": at, "value": "A"}]}}
    lines = [_Line("The opening.", 0, 3), _Line("It is more like a phone call because", 3, 5),
             _Line("it can listen and talk.", 5, 7.5), _Line("It also sees.", 7.5, 9.5), _Line("Here is the page.", 9.5, 12.5),
             _Line("Now you try it.", 12.5, 14.5), _Line("The close.", 40, 44)]
    e = {"format": "long", "story_ends": False, "scenes": [host(0, 3, 0), host(3, 2, .5), host(5, 2.5, .5), host(7.5, 2, .5),
                                      {"type": "browser_shot", "start": 9.5, "duration": 3, "data": {}}, host(12.5, 2, .5),
                                      host(40, 4, 0)]}
    return e, lines


def test_one_shot_covers_whole_sentences_and_ends_at_a_full_stop():
    e, lines = _merge_case()
    assert len(shotkit.merge_beats(e, lines)) == 2
    spans = [(s["start"], s["duration"]) for s in e["scenes"]]
    # the broken sentence is one beat and the 2 s sliver after it joins it; the page and Goli's own moments are untouched
    assert spans == [(0, 3), (3, 6.5), (9.5, 3), (12.5, 2), (40, 4)]
    assert [c["start"] for c in e["scenes"][1]["data"]["cues"]] == [.5, 2.5, 5.0]          # his mouth stays on the voice


def test_a_merged_3d_beat_is_not_a_showcase():
    e = {"format": "long", "scenes": [{"type": "object3d", "start": 0, "duration": 9, "data": {"takes_shot": True}},
                                      {"type": "object3d", "start": 9, "duration": 3, "data": {}}]}
    assert shotkit.premium_kept(e) == {1}
