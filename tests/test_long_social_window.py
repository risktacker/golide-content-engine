from datetime import datetime, timedelta, timezone

from golide_engine.orchestration import reels


def _queue(monkeypatch, tmp_path, at):
    sent = []
    monkeypatch.setattr(reels, "upload_media", lambda *a, **k: "r2://x")
    bridge = type("B", (), {"create_content": lambda self, c: sent.append(c)})()
    reels.queue_long_social(bridge=bridge, store=None, production_id="p", video=tmp_path / "v.mp4", metadata={"title": "T"},
                            youtube_video_id="y", owner_voice_ref="r2://v", publish_at=at, platforms={"youtube", "facebook"})
    return datetime.fromisoformat(sent[0]["scheduled_at"].replace("Z", "+00:00"))


def test_a_long_video_waits_30_minutes_everywhere_so_he_can_watch_it(monkeypatch, tmp_path):
    now = datetime.now(timezone.utc)
    assert _queue(monkeypatch, tmp_path, (now - timedelta(hours=2)).isoformat()) >= now + timedelta(minutes=29)


def test_a_later_slot_is_kept(monkeypatch, tmp_path):
    later = (datetime.now(timezone.utc) + timedelta(hours=5)).replace(microsecond=0)
    assert _queue(monkeypatch, tmp_path, later.isoformat()) == later
