"""2026-12-25 (owner): made now, kept in our storage, published on its day; and the AI voice for his own script."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from golide_engine.orchestration import kept
from golide_engine.orchestration.external import link_lines
from golide_engine.orchestration.queue import due_specs, pick_due_spec, waiting_for_voice


class Store:
    def __init__(self, folder):
        self.folder = folder

    def put_object(self, key, data, kind=""):
        (self.folder / key).parent.mkdir(parents=True, exist_ok=True)
        (self.folder / key).write_bytes(data)

    def resolve(self, ref, expires_seconds=0):
        return (self.folder / ref[5:]).as_uri()


def test_kept_then_released_on_its_day(tmp_path):
    root, now = tmp_path / "root", datetime.now(timezone.utc)
    at = (now + timedelta(days=8)).isoformat().replace("+00:00", "Z")
    spec = {"id": "v1", "generate_at": now.isoformat(), "production_authorized": True, "voice_choice": "ai", "release": {"scheduled_at": at, "keep": True}}
    pack, build = root / "release-packages/v1", root / "build/v1"
    for d in (pack, build, root / "productions/v1", root / "production-queue"):
        d.mkdir(parents=True)
    for name, data in {"v.mp4": b"film", "t.jpg": b"thumb", "s.srt": b"1", "m.json": b'{"title": "Derrick"}'}.items():
        (pack / name).write_bytes(data)
    (pack / "package-manifest.json").write_text(json.dumps({"files": {"video": {"file": "v.mp4"}, "thumbnail": {"file": "t.jpg"},
                                                                     "metadata": {"file": "m.json"}, "spoken_captions": {"file": "s.srt"}}}))
    (build / "video-cover.jpg").write_bytes(b"c")
    path, store = root / "production-queue/v1.json", Store(tmp_path / "r2")
    assert kept.should_keep(spec)
    assert kept.keep(spec, path, root, store) == "kept-videos/v1.mp4"
    saved = json.loads(path.read_text())
    assert kept.is_kept(saved) and not kept.should_keep(saved) and not pack.exists() and not build.exists()
    assert due_specs(path.parent, now) == []                                  # nothing before its day
    day = now + timedelta(days=8) - timedelta(hours=7)
    assert pick_due_spec(due_specs(path.parent, day), root) == path
    kept.restore(saved, root, store)
    assert (pack / "v.mp4").read_bytes() == b"film" and (build / "video-cover.jpg").exists()
    assert json.loads((tmp_path / "r2/kept-videos/v1.json").read_text())["format"] == "own"


def test_a_video_without_a_date_is_not_kept():
    assert not kept.should_keep({"release": {"scheduled_at": "2030-01-01T00:00:00Z"}})
    assert not kept.should_keep({"release": {"scheduled_at": "2020-01-01T00:00:00Z", "keep": True}})


def test_the_ai_voice_never_waits_for_a_recording(tmp_path):
    (tmp_path / "productions/v1").mkdir(parents=True)
    (tmp_path / "productions/v1/script.txt").write_text("x")
    assert waiting_for_voice({"id": "v1", "owner_voice_required": True}, tmp_path)
    assert not waiting_for_voice({"id": "v1", "owner_voice_required": True, "voice_choice": "ai"}, tmp_path)


def test_links_are_separate_lines():
    assert link_lines([{"label": "Claude", "url": "https://claude.ai"}, {"url": "http://no"}]) == ["Claude: https://claude.ai"]


def test_its_day_gets_no_second_video(tmp_path):
    from golide_engine.orchestration.schedule import materialize_due
    config = Path(__file__).resolve().parents[1] / "config/automation-schedule.json"
    now = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)                       # a Saturday, a long-video day
    assert [p for p in materialize_due(tmp_path / "a", config, now) if "-long-" in p.name]
    (tmp_path / "b").mkdir()
    (tmp_path / "b/golide-external-x.json").write_text(json.dumps({"format": "long", "release": {"keep": True, "scheduled_at": "2027-01-02T17:30:00Z"}}))
    assert not [p for p in materialize_due(tmp_path / "b", config, now) if "-long-" in p.name]


def test_links_he_took_out_leave_only_the_description(tmp_path):
    from golide_engine.release.package import sha256
    pack, work = tmp_path / "release-packages/v1", tmp_path / "productions/v1"
    pack.mkdir(parents=True); work.mkdir(parents=True)
    meta = {"title": "T", "description": "First line\n\nClaude: https://claude.ai\nOur Claude page: https://golidee.com/ai-tools/claude\n\nMore", "link": "https://claude.ai"}
    for p in (pack / "m.json", work / "upload-metadata.json"):
        p.write_text(json.dumps(meta))
    (pack / "package-manifest.json").write_text(json.dumps({"files": {"metadata": {"file": "m.json", "sha256": "old", "bytes": 1}}}))
    kept.unlink({"id": "v1", "external": {"drop_links": ["https://claude.ai"], "swap_lines": {"First line": "Better line"}}}, tmp_path)
    for p in (pack / "m.json", work / "upload-metadata.json"):
        got = json.loads(p.read_text())
        assert got["description"].startswith("Better line\n") and "https://claude.ai" not in got["description"] and "golidee.com/ai-tools/claude" in got["description"] and got["link"] == "https://golidee.com"
    assert json.loads((pack / "package-manifest.json").read_text())["files"]["metadata"]["sha256"] == sha256(pack / "m.json")


def test_a_waiting_video_gets_our_pages_first_and_the_credit_last():
    from golide_engine.orchestration.kept import credits_last
    text = "What it is.\n\nNate Herk on YouTube: https://www.youtube.com/@nateherk\nClaude on GOLIDE: https://golidee.com/x\n\nMusic: a"
    assert credits_last(text) == "What it is.\n\nClaude on GOLIDE: https://golidee.com/x\n\nMusic: a\n\nNate Herk on YouTube: https://www.youtube.com/@nateherk"
    assert credits_last("Nothing here") == "Nothing here"
