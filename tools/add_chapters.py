"""Timestamps into a published video's description (owner 2027-01-02: "those timestamps are SEO themselves").

Usage: python tools/add_chapters.py <video_id> "0:00 Title;0:31 Title;..."   the rest of the description stays as it is
       python tools/add_chapters.py --captions <production id> ...            the spoken lines of kept videos, to out/<id>.srt"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path


def captions(ids: list[str]) -> int:
    from golide_engine.storage.r2 import r2_store_from_environment
    store = r2_store_from_environment()
    Path("out").mkdir(exist_ok=True)
    for pid in ids:
        with urllib.request.urlopen(store.resolve(f"r2://kept-videos/{pid}.srt", expires_seconds=600), timeout=120) as r:
            Path(f"out/{pid}.srt").write_bytes(r.read())
    return 0


def main(video_id: str, rows: str) -> int:
    from golide_engine.vector.chapters import with_chapters
    from golide_engine.youtube.auth import services
    from golide_engine.youtube_metadata import validate_chapters
    lines = [r.strip() for r in rows.split(";") if r.strip()]
    validate_chapters(lines)
    youtube, _ = services()
    sn = youtube.videos().list(part="snippet", id=video_id).execute()["items"][0]["snippet"]
    sn["description"] = with_chapters(sn.get("description") or "", lines)
    body = {"id": video_id, "snippet": {k: sn[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in sn}}
    youtube.videos().update(part="snippet", body=body).execute()
    print(youtube.videos().list(part="snippet", id=video_id).execute()["items"][0]["snippet"]["description"])
    return 0


if __name__ == "__main__":
    raise SystemExit(captions(sys.argv[2:]) if sys.argv[1] == "--captions" else main(*sys.argv[1:3]))
