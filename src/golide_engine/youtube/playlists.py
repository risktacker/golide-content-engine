"""Every video goes to its playlist by itself (owner 2026-12-27): "every clip go to GoClip shorts playlist. every normal short by golide go
to Golide shorts. every long form video go to Technology playlist." Free: the same YouTube permission the titles use.

`python -m golide_engine.youtube.playlists` lists the channel's playlists and what is in each. Reads only."""
from __future__ import annotations

import json
import re

NAMES = {"clip": "GoClip shorts", "short": "Golide shorts", "long": "Technology"}


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).casefold())


def _all(call, **kw) -> list[dict]:
    rows, page = [], None
    while True:
        got = call().list(**kw, maxResults=50, **({"pageToken": page} if page else {})).execute()
        rows += got.get("items", [])
        page = got.get("nextPageToken")
        if not page:
            return rows


def mine(youtube) -> list[dict]:
    return _all(youtube.playlists, part="snippet,contentDetails,status", mine=True)


def add(youtube, kind: str, video_id: str) -> str:
    """Put one video in its playlist, once. A playlist that cannot be read or written never stops a video."""
    name = NAMES[kind]
    try:
        found = next((p for p in mine(youtube) if _key(p["snippet"]["title"]) == _key(name)), None)
        if found is None:                       # another channel, or he renamed it: nothing is made up
            result = "no such playlist on this channel"
        elif youtube.playlistItems().list(part="id", playlistId=found["id"], videoId=video_id).execute().get("items"):
            result = "already there"
        else:
            youtube.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": found["id"], "resourceId": {"kind": "youtube#video", "videoId": video_id}}}).execute()
            result = "added"
    except Exception as exc:  # noqa: BLE001 - the video is up; the playlist is a detail
        result = f"failed: {str(exc)[:200]}"
    print(json.dumps({"status": "playlist", "playlist": name, "video": video_id, "result": result}))
    return result


def main() -> None:
    from .auth import services
    youtube, _ = services()
    for p in mine(youtube):
        print("PLAYLIST", p["id"], p["status"]["privacyStatus"], p["contentDetails"]["itemCount"], "|", p["snippet"]["title"])
        for i in _all(youtube.playlistItems, part="snippet", playlistId=p["id"]):
            print("   ITEM", i["snippet"]["resourceId"]["videoId"], "|", i["snippet"]["title"])


if __name__ == "__main__":
    main()
