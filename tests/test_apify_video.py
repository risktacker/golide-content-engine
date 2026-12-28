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
