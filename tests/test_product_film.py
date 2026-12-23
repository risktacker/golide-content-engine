"""2026-12-23 (owner): the voiceless product film: music first, sounds from what is seen, no voice to follow."""
import json

import numpy as np
import pytest

pytest.importorskip("soundfile")
pytest.importorskip("scipy")
from golide_engine.edit import product_film  # noqa: E402


def test_the_mix_has_music_and_sounds_without_a_voice(tmp_path):
    import soundfile as sf
    bed = product_film.music(4, "upbeat")
    quiet = product_film.mix(bed, [], tmp_path / "a.wav")
    loud = product_film.mix(bed, [{"t": 1.0, "kind": "thud"}, {"t": 2.0, "kind": "click"}], tmp_path / "b.wav")
    a, b = sf.read(str(quiet))[0], sf.read(str(loud))[0]
    assert np.abs(a).max() > .05 and not np.allclose(a[:len(b)], b[:len(a)])


def test_the_writer_gets_one_beat_of_the_whole_film(tmp_path):
    spec = json.loads((product_film.Path(__file__).parents[1] / "config/films/tonen.json").read_text(encoding="utf-8"))
    data = product_film.prepare({**spec, "seconds": 3}, tmp_path)
    assert [b["frames"] for b in data["beats"]] == [90] and "presses C" in data["beats"][0]["said"]
    assert (tmp_path / "music.mp3").exists()


def test_the_drums_come_in_early_and_on_a_beat():
    beats, drums = product_film.beats_of(20, "upbeat")
    assert drums in beats and 3 < drums < 6 and beats[0] == 0
