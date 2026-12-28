"""Link downloads: one refusal is never the end, and the reason he reads is plain (owner 2026-12-24)."""
import io
import json
import urllib.request

import pytest

from golide_engine import apify_video as av


def world(monkeypatch, answers):
    """answers: what each run writes, in order. Returns the downloaders that were started."""
    started, answers = [], list(answers)

    def opened(request, timeout=0):
        url = request.full_url
        if "/runs?" in url:
            started.append(url.split("/acts/")[1].split("/")[0])
            body = {"data": {"id": "r", "status": "SUCCEEDED", "defaultDatasetId": "d"}}
        else:
            body = answers.pop(0)
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setenv("APIFY_TOKEN", "x")
    monkeypatch.setattr(urllib.request, "urlopen", opened)
    monkeypatch.setattr("time.sleep", lambda s: None)
    monkeypatch.setattr(av.subprocess, "run", lambda *a, **k: None)
    return started


def test_a_blocked_video_goes_on_to_the_next_downloader(monkeypatch, tmp_path):
    started = world(monkeypatch, [[{"error": "YOUTUBE_BLOCKED"}], [{"error": "YOUTUBE_BLOCKED"}], [{"downloadUrl": "https://f", "title": "T", "channel": "C"}]])
    path, info = av.apify_download("https://youtu.be/x", tmp_path)
    assert started == [av.APIFY_ACTOR, av.APIFY_ACTOR, av.HOME_ACTOR]
    assert info == {"title": "T", "creator": "C"} and path.name == "source.mp4"


def test_when_all_refuse_the_message_is_plain_and_never_asks_for_cookies(monkeypatch, tmp_path):
    ask = "If you have YouTube cookies to hand, adding them lets the download run"
    world(monkeypatch, [[{"error": "YOUTUBE_BLOCKED"}], [], [{"error": ask}], [{"error": ask}], [{"error": "YOUTUBE_BLOCKED"}]])
    with pytest.raises(RuntimeError) as e:
        av.apify_download("https://youtu.be/x", tmp_path)
    assert "blocked this download 5 times" in str(e.value) and "ookie" not in str(e.value)


def test_too_big_for_the_backup_steps_down(monkeypatch, tmp_path):
    no = [{"error": "BLOCKED"}]
    started = world(monkeypatch, [no, no, no, [{"error": "larger than 230 MB"}], [{"downloadUrl": "https://f", "title": "T", "uploader": "C"}]])
    assert av.apify_download("https://youtu.be/x", tmp_path)[1]["creator"] == "C"
    assert started[-2:] == [av.BACKUP_ACTOR, av.BACKUP_ACTOR]


def test_another_site_takes_one_downloader_and_says_why_it_failed(monkeypatch, tmp_path):
    started = world(monkeypatch, [[{"fileUrl": "https://f", "title": "Talk", "author": "Ann"}]])
    assert av.apify_download("https://vimeo.com/1207376272", tmp_path)[1] == {"title": "Talk", "creator": "Ann"} and started == [av.MANY_SITES]
    world(monkeypatch, [[{"errorMessage": "only for subscribers"}]])
    with pytest.raises(RuntimeError, match="members only"):
        av.apify_download("https://www.tiktok.com/@a/video/1", tmp_path)
    assert not av.OTHER.match("https://youtu.be/x") and not av.OTHER.match("https://notvimeo.com/1") and not av.OTHER.match("https://evil.com/?u=vimeo.com/1")


def test_only_the_picked_part_reaches_our_machine(tmp_path):
    import subprocess
    whole = tmp_path / "whole.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=60", "-f", "lavfi", "-i", "sine=d=60", "-g", "25", "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart", str(whole)], check=True)
    out = av._bring(str(whole), tmp_path / "source.mp4", (20, 30))
    long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout)
    assert 9.5 < long < 11.5 and out.stat().st_size < whole.stat().st_size / 3
