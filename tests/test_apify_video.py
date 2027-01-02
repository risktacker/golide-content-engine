"""Link downloads: one refusal is never the end, and the reason he reads is plain (owner 2026-12-24)."""
import io
import json
import urllib.error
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
    monkeypatch.setattr(av, "picture_height", lambda address: 360 if "small" in address else 1080)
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


def test_a_1080p_that_is_360p_is_not_taken(monkeypatch, tmp_path):
    """30 Dec 2026: a podcast was edited from 640 x 360 because nobody looked at what came."""
    small, big = [{"fileUrl": "https://small", "title": "T", "channel": "C"}], [{"fileUrl": "https://big", "title": "T", "channel": "C"}]
    started = world(monkeypatch, [small, big])
    assert av.apify_download("https://youtu.be/x", tmp_path)[1] == {"title": "T", "creator": "C"} and len(started) == 2
    no = [{"error": "BLOCKED"}]
    world(monkeypatch, [small, no, no, no, no])
    assert av.apify_download("https://youtu.be/x", tmp_path)[1]["low"] == 360          # nobody has it bigger: taken, and the job can say so
    monkeypatch.setenv("APIFY_LINK_CAP_USD", "0.1")
    started = world(monkeypatch, [small, small])
    assert av.apify_download("https://youtu.be/x", tmp_path)[1]["low"] == 360 and len(started) == 2       # a customer's link: two agree, no third is paid


def test_a_used_up_month_is_said_as_it_is(monkeypatch, tmp_path):
    """30 Dec 2026: the downloader's monthly limit was reached and it looked like YouTube had blocked us."""
    monkeypatch.setenv("APIFY_TOKEN", "x")

    def refused(request, timeout=0):
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"error":{"message":"Monthly usage hard limit exceeded"}}'))
    monkeypatch.setattr(urllib.request, "urlopen", refused)
    with pytest.raises(RuntimeError, match="used up for this month"):
        av.apify_download("https://youtu.be/x", tmp_path)


def test_a_broken_file_goes_on_to_the_next_downloader(monkeypatch, tmp_path):
    """2 Jan 2027: the first downloader said "done" and handed over a file that could not be opened; nobody else was asked."""
    bad, good = [{"fileUrl": "https://bad", "title": "T", "channel": "C"}], [{"fileUrl": "https://good", "title": "T", "channel": "C"}]
    def scene(answers):
        started, last = world(monkeypatch, answers), []
        monkeypatch.setattr(av, "_bring", lambda address, target, part: (last.append(address), target)[1])
        monkeypatch.setattr(av, "picture_height", lambda a: 0 if "bad" in (a if a.startswith("https") else last[-1]) else 1080)
        return started
    started = scene([bad, good])
    assert av.apify_download("https://youtu.be/x", tmp_path)[1]["title"] == "T" and len(started) == 2
    monkeypatch.setenv("APIFY_LINK_CAP_USD", "0.1")
    started = scene([bad, bad])
    with pytest.raises(RuntimeError, match="Upload the video file"):
        av.apify_download("https://youtu.be/x", tmp_path)
    assert len(started) == 2          # a customer's link never pays for a third


def test_nobody_reads_a_command_line_as_the_reason():
    import subprocess
    from golide_engine.goclip.clip import plain
    assert plain(RuntimeError("not enough minutes left")) == "not enough minutes left"
    for e in (subprocess.CalledProcessError(1, ["ffprobe", "/home/runner/source.mp4"]), KeyError("streams"), RuntimeError("curl: (22) /tmp/x")):
        assert plain(e).startswith("Something went wrong on our side")
