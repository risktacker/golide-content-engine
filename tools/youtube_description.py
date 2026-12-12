"""Add one line to the descriptions of chosen videos (owner 2026-12-12: the Starter Kit link on the course videos).

Usage: python tools/youtube_description.py "<line>" <video_id> [<video_id> ...]
The line goes right after the description's first paragraph, once (a video that already has it is left alone)."""
from __future__ import annotations

import sys

from golide_engine.youtube.auth import services


def main() -> int:
    line, ids = sys.argv[1].strip(), sys.argv[2:]
    youtube, _ = services()
    items = youtube.videos().list(part="snippet", id=",".join(ids)).execute().get("items", [])
    for item in items:
        sn = item["snippet"]
        desc = sn.get("description") or ""
        if line in desc:
            print(item["id"], "already has it")
            continue
        head, sep, rest = desc.partition("\n\n")
        sn["description"] = f"{head}\n\n{line}\n\n{rest}".rstrip() + "\n" if sep else f"{desc}\n\n{line}\n"
        body = {"id": item["id"], "snippet": {k: sn[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage") if k in sn}}
        youtube.videos().update(part="snippet", body=body).execute()
        print(item["id"], "updated:", sn["title"])
    missing = set(ids) - {i["id"] for i in items}
    for m in missing:
        print(m, "not found")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
