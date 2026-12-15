"""Owner 2026-12-15: every video already on the channel gets at least 2 hashtags in its title (its own hashtags from the
description, else its tags). Dry run by default: prints old -> new for every video. --apply updates them and prints the
old titles (the log is the way back)."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.youtube.auth import services          # noqa: E402
from golide_engine.youtube_metadata import title_with_hashtags  # noqa: E402

apply = "--apply" in sys.argv
MOST = 120          # 50 quota units per change: at most 6,000 a run, the day's uploads keep their room
youtube, _ = services()
ch = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0]
uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
ids, token = [], None
while True:
    page = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=token).execute()
    ids += [i["contentDetails"]["videoId"] for i in page["items"]]
    token = page.get("nextPageToken")
    if not token:
        break


def seconds(iso: str) -> int:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    return 0 if not m else int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


changed = 0
for k in range(0, len(ids), 50):
    items = youtube.videos().list(part="snippet,contentDetails,status", id=",".join(ids[k:k + 50])).execute()["items"]
    for it in items:
        sn = it["snippet"]
        old = sn["title"]
        if old.count("#") >= 2:
            continue
        meta = {"hashtags": re.findall(r"#(\w+)", sn.get("description", "")), "keywords": (sn.get("tags") or [])[:6],
                "format": "short" if seconds(it["contentDetails"].get("duration")) <= 180 else "long"}
        new = title_with_hashtags(old, meta)
        if new == old or not new.startswith(old.rstrip()):
            continue            # a published title's own words are never cut to make room
        if changed >= MOST:
            continue
        changed += 1
        print(json.dumps({"video_id": it["id"], "privacy": it["status"].get("privacyStatus"), "old": old, "new": new}))
        if apply:
            body = {f: sn[f] for f in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if f in sn}
            body["title"] = new
            youtube.videos().update(part="snippet", body={"id": it["id"], "snippet": body}).execute()
print(json.dumps({"status": "applied" if apply else "dry_run", "videos": len(ids), "titles_changed": changed}))
