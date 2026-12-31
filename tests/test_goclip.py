"""GoClip (owner 2026-12-08): clips start and end on sentences, run 30-60 s, never overlap, and keep the score floor."""
from pathlib import Path

from golide_engine.goclip.clip import MAX_CLIP, MIN_CLIP, Moment, Word, captions_ass, lines_from, parse_moments, pick


def _words(n=400):
    out, t = [], 0.0
    for i in range(n):
        token = "word." if i % 9 == 8 else "word"
        out.append(Word(t, t + 0.3, token))
        t += 0.4
    return out


def test_clips_snap_to_sentences_within_length():
    lines = lines_from(_words())
    chosen = pick([Moment(10, 20, 90, "a", "", ""), Moment(12, 50, 85, "b", "", ""), Moment(80, 140, 75, "c", "", "")],
                  lines, 10, 70)
    assert chosen and all(MIN_CLIP <= c.end - c.start <= MAX_CLIP + 0.5 for c in chosen)
    starts = {round(ln.start - 0.15, 2) for ln in lines} | {0.0}
    assert all(c.start in starts for c in chosen)
    for a, b in zip(chosen, chosen[1:]):
        assert min(a.end, b.end) - max(a.start, b.start) <= 0.3 * (b.end - b.start)


def test_score_is_opus_four_parts_and_count_follows_length():
    from golide_engine.goclip.clip import clip_target
    got = parse_moments({"moments": [{"start": 1, "end": 40, "hook": 90, "flow": 80, "value": 70, "trend": 60},
                                     {"start": "x"}, {"start": 5, "end": 2}]})
    assert len(got) == 1 and got[0].score == 75 and got[0].grades["hook"] == 90
    assert pick(got, lines_from(_words()), 5, 80) == []
    assert clip_target(2) == 3 and clip_target(45) == 25 and clip_target(90) == 38 and clip_target(200) == 45


def test_captions_have_no_logo_text(tmp_path: Path):
    path = tmp_path / "c.ass"
    captions_ass(_words(30), 0, 10, path)
    body = path.read_text()
    assert "Dialogue:" in body and "GOLIDE" not in body.upper().split("[EVENTS]")[1]


def test_layout_follows_the_source():
    from golide_engine.goclip.clip import choose_layout
    w, h = 1920, 1080
    talking_head = [(960, 400, 380)] * 10
    corner_card = [(1700, 900, 150)] * 10
    screen = [None] * 10
    assert choose_layout(talking_head, w, h) == "face"
    assert choose_layout(corner_card, w, h) == "split"
    assert choose_layout(screen, w, h) == "fit"


def test_speaker_is_the_face_that_stays():
    from golide_engine.goclip.clip import main_track
    card, guest = (1700, 900, 150), (900, 500, 300)
    samples = [[card, guest]] * 3 + [[card]] * 7
    assert all(f == card for f in main_track(samples, 1920))


def test_hook_is_one_block_inside_the_frame():
    import numpy as np
    from golide_engine.goclip.clip import SAFE_W, hook_card
    art = hook_card("GOLIDE helps Claude remember your project rules with one text file and a very long tail of words")
    cols = np.where(art[:, :, 3].max(axis=0) > 0)[0]
    assert cols.max() - cols.min() <= SAFE_W
    rows = np.where(art[:, :, 3].max(axis=1) > 0)[0]
    assert len(rows) == rows.max() - rows.min() + 1  # one block, no gaps between lines


def test_long_caption_words_shrink_to_fit():
    from golide_engine.goclip.clip import _caption_size
    assert _caption_size("THE NEW") == 110
    assert _caption_size("CONVERSATIONALLY INTERNATIONAL") < 110


def test_hook_never_sits_on_the_face():
    from golide_engine.goclip.clip import HOOK_Y, hook_top
    assert hook_top(200, None) == HOOK_Y
    assert hook_top(200, (700, 1100)) == HOOK_Y          # face lower down: hook stays on top
    y = hook_top(200, (250, 800))                          # selfie face high in frame
    assert y >= 800 or y + 200 <= 250


def test_swear_words_are_masked_in_captions():
    from golide_engine.goclip.clip import clean_word
    assert clean_word("fucking") == "f******"
    assert clean_word("Shit,") == "S***,"
    assert clean_word("number") == "number"


def test_an_accent_is_not_another_language():
    """30 Dec 2026: clear English from Zambia was taken for another language: the first 30 seconds alone decided."""
    import numpy as np
    from golide_engine.goclip.clip import spoken_language

    class Ear:
        def __init__(self, said): self.said = said
        def detect_language(self, audio): return self.said[0][0], self.said[0][1], self.said
    sound = np.ones(16000 * 90, np.float32)
    assert spoken_language(Ear([("sn", .40), ("en", .30)]), sound, "") == "en"                        # close: English
    assert spoken_language(Ear([("sw", .60), ("en", .20)]), sound, "Why good husbands cheat") == "en"  # the title is English
    assert spoken_language(Ear([("sw", .60), ("en", .20)]), sound, "Kwa nini waume") == "sw"
    assert spoken_language(Ear([("es", .97), ("en", .01)]), sound, "How to cook") == "es"             # truly another language stays itself


def test_the_model_is_told_names_and_how_a_line_is_written():
    from golide_engine.goclip.clip import WRITTEN, told
    assert told("Tiwonge-raw-2-minutes.MP4", "en") == WRITTEN["en"], "a file's name is no title"
    assert told("Boris Cherny on Claude Code", "en") == "Boris Cherny on Claude Code. " + WRITTEN["en"]
    assert told("Mazungumzo ya leo", "sw") == "Mazungumzo ya leo." and told("", None) == ""
