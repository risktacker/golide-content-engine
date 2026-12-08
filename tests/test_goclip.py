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
