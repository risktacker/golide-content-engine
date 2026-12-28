import importlib.util
import subprocess
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
spec = importlib.util.spec_from_file_location("film_mark", Path(__file__).parents[1] / "tools/film_mark.py")
film_mark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(film_mark)


def test_a_flicker_never_changes_the_ink():
    (a, b), = film_mark.spans([False] * 10 + [True] * 2 + [False] * 10 + [True] * 10, .1)
    assert a == pytest.approx(2.2) and b == pytest.approx(3.2)


def test_the_logo_is_on_the_film_and_its_sound_and_length_stay(tmp_path):
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=640x360:d=1:r=30", "-f", "lavfi", "-i", "color=black:s=640x360:d=1:r=30",
                    "-f", "lavfi", "-i", "sine=d=2", "-filter_complex", "[0][1]concat=n=2[v]", "-map", "[v]", "-map", "2:a", "-pix_fmt", "yuv420p", str(a)], check=True)
    got = film_mark.mark(str(a), str(b))
    assert got["side"] == "right" and len(got["white"]) == 1
    v = cv2.VideoCapture(str(b))
    frames = []
    while True:
        ok, f = v.read()
        if not ok:
            break
        frames.append(f)
    assert len(frames) == 60
    assert frames[10][300:].min() < 110 and frames[50][300:].max() > 150      # dark on white, then white on black
    kinds = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(b)], capture_output=True, text=True).stdout
    assert "audio" in kinds
