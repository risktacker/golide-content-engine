"""Upload a kept video again as a new one, with his words and a new thumbnail (owner 2027-01-01: the first upload never went out).

Usage: python tools/upload_kept.py <production id> <thumbnail png>
The words are in config/uploads/<production id>.json. It goes up private, waits until YouTube has made the full HD version,
gets its thumbnail and captions, and only then turns public. YouTube only: the other platforms have it already."""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path


def already_up(youtube, title: str) -> str | None:
    """The id of a video with this very title among our last 15 that is not private: never the same one twice."""
    mine = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    uploads = mine["contentDetails"]["relatedPlaylists"]["uploads"]
    rows = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=15).execute().get("items", [])
    ids = [r["contentDetails"]["videoId"] for r in rows]
    for v in youtube.videos().list(part="snippet,status", id=",".join(ids)).execute().get("items", []) if ids else []:
        if v["snippet"]["title"].strip() == title.strip() and v["status"]["privacyStatus"] != "private":
            return v["id"]
    return None


def main(pid: str, picture: str) -> int:
    from googleapiclient.http import MediaFileUpload
    from PIL import Image

    from golide_engine.storage.r2 import r2_store_from_environment
    from golide_engine.youtube import playlists
    from golide_engine.youtube.auth import services

    words = json.loads(Path(f"config/uploads/{pid}.json").read_text(encoding="utf-8"))
    youtube, _ = services()
    old = words.get("replaces")
    for v in youtube.videos().list(part="status", id=old).execute().get("items", []) if old else []:
        if v["status"]["privacyStatus"] == "public":
            raise SystemExit(f"the old upload {old} is still public")
    twin = already_up(youtube, words["title"])
    if twin:
        raise SystemExit(f"this video is already up: {twin}")
    store = r2_store_from_environment()
    for ext in ("mp4", "srt"):
        try:
            with urllib.request.urlopen(store.resolve(f"r2://kept-videos/{pid}.{ext}", expires_seconds=1800), timeout=600) as r:
                Path(f"kept.{ext}").write_bytes(r.read())
        except OSError:
            if ext == "mp4":
                raise
    Image.open(picture).convert("RGB").save("picked.jpg", quality=92)
    status = {"selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}
    done = youtube.videos().insert(
        part="snippet,status", media_body=MediaFileUpload("kept.mp4", chunksize=-1, resumable=True),
        body={"snippet": {"title": words["title"], "description": words["description"], "tags": words["tags"], "categoryId": "28",
                          "defaultLanguage": "en", "defaultAudioLanguage": "en"},
              "status": {"privacyStatus": "private", **status}}).execute()
    vid = done["id"]
    print(json.dumps({"uploaded": vid}), flush=True)
    youtube.thumbnails().set(videoId=vid, media_body=MediaFileUpload("picked.jpg", mimetype="image/jpeg")).execute()
    for _ in range(40):
        item = youtube.videos().list(part="processingDetails,contentDetails", id=vid).execute()["items"][0]
        if item.get("processingDetails", {}).get("processingStatus") == "succeeded" and item["contentDetails"].get("definition") == "hd":
            break
        time.sleep(15)
    try:
        if Path("kept.srt").exists():
            youtube.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": "en", "name": "", "isDraft": False}},
                                      media_body=MediaFileUpload("kept.srt", mimetype="application/x-subrip")).execute()
    except Exception as error:  # noqa: BLE001 - YouTube writes its own captions then
        print(f"::warning title=No captions::{str(error)[:200]}")
    youtube.videos().update(part="status", body={"id": vid, "status": {"privacyStatus": "public", **status}}).execute()
    playlists.add(youtube, "long", vid)
    item = youtube.videos().list(part="status,snippet,contentDetails", id=vid).execute()["items"][0]
    print(json.dumps({"video_id": vid, "privacy": item["status"]["privacyStatus"], "upload": item["status"].get("uploadStatus"),
                      "title": item["snippet"]["title"], "definition": item["contentDetails"]["definition"]}))
    return 0 if item["status"]["privacyStatus"] == "public" else 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
