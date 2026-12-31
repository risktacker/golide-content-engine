"""A 360p source is repaired, a good one is never touched (30 Dec 2026)."""
import subprocess

import pytest

from golide_engine.goclip import sharp


def film(path, size, seconds=.2):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=s={size}:r=10:d={seconds}", "-f", "lavfi", "-i", f"sine=d={seconds}", "-pix_fmt", "yuv420p", str(path)], check=True)


def test_the_repaired_part_follows_the_man_of_each_shot():
    faces = [[(100, 90, 60)]] * 5 + [[(560, 90, 60)]] * 5 + [None] * 5
    assert sharp.bands(faces, [0, 50, 100], 150, 10, 640, 360) == [0, 374, 187]


def test_a_good_source_is_left_alone(tmp_path):
    film(tmp_path / "a.mp4", "1280x720")
    assert sharp.sharpen(tmp_path / "a.mp4", tmp_path / "b.mp4") is False and not (tmp_path / "b.mp4").exists()


def test_a_small_source_comes_out_1080_high(tmp_path):
    pytest.importorskip("openvino")
    from golide_engine.goclip.clip import probe
    film(tmp_path / "a.mp4", "320x180")
    assert sharp.sharpen(tmp_path / "a.mp4", tmp_path / "b.mp4")
    info = probe(tmp_path / "b.mp4")
    assert (info["width"], info["height"]) == (1920, 1080)


def test_the_camera_never_slides_over_a_cut_of_the_source():
    from golide_engine.goclip.clip import shot_path
    path = shot_path([100.0] * 5 + [160.0] * 5, [0, 22], 50, 5, 200)
    assert len(path) == 50 and set(path[:22]) == {100.0} and set(path[22:]) == {160.0}
