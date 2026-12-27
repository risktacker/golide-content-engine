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


def tidy(youtube, plan: dict) -> None:
    """One job written down first: {"add": {playlist id: [video ids]}, "order": {playlist id: [video ids]},
    "delete": {playlist id: its exact title}}. Only public videos are
    added, never twice; a playlist is deleted only when its title is still the one written down. Its videos are not touched."""
    lists = {p["id"]: p["snippet"]["title"] for p in mine(youtube)}
    for pid, ids in plan.get("add", {}).items():
        inside = {i["snippet"]["resourceId"]["videoId"] for i in _all(youtube.playlistItems, part="snippet", playlistId=pid)}
        public = set()
        for k in range(0, len(ids), 50):
            rows = youtube.videos().list(part="status", id=",".join(ids[k:k + 50]), maxResults=50).execute().get("items", [])
            public |= {r["id"] for r in rows if r["status"]["privacyStatus"] == "public"}
        for v in dict.fromkeys(ids):
            if v in inside or v not in public:
                print("SKIPPED", lists.get(pid), v, "already there" if v in inside else "not public or deleted")
                continue
            try:
                youtube.playlistItems().insert(part="snippet", body={"snippet": {
                    "playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": v}}}).execute()
                print("ADDED", lists.get(pid), v)
            except Exception as exc:  # noqa: BLE001 - the rest still go in
                print("FAILED", lists.get(pid), v, str(exc)[:160])
    for pid, ids in plan.get("order", {}).items():
        for at, v in enumerate(ids):           # read again after each move: YouTube shifts the others by itself
            rows = sorted(_all(youtube.playlistItems, part="snippet", playlistId=pid), key=lambda r: r["snippet"]["position"])
            if at == 0:
                print("POSITIONS BEFORE", [r["snippet"]["title"] for r in rows])
            row = next((r for r in rows if r["snippet"]["resourceId"]["videoId"] == v), None)
            if row is None or row["snippet"]["position"] == at:
                continue
            youtube.playlistItems().update(part="snippet", body={"id": row["id"], "snippet": {
                "playlistId": pid, "resourceId": row["snippet"]["resourceId"], "position": at}}).execute()
            print("MOVED", row["snippet"]["title"], "to", at + 1)
    for pid, title in plan.get("delete", {}).items():
        if lists.get(pid) != title:
            print("NOT DELETED", pid, "is", lists.get(pid))
            continue
        youtube.playlists().delete(id=pid).execute()
        print("DELETED", title)


def main() -> None:
    import os

    from .auth import services
    youtube, _ = services()
    if os.getenv("PLAN"):
        tidy(youtube, json.loads(os.environ["PLAN"]))
    for p in mine(youtube):
        print("PLAYLIST", p["id"], p["status"]["privacyStatus"], p["contentDetails"]["itemCount"], "|", p["snippet"]["title"])
        for i in _all(youtube.playlistItems, part="snippet", playlistId=p["id"]):
            print("   ITEM", i["snippet"]["resourceId"]["videoId"], "|", i["snippet"]["title"])


if __name__ == "__main__":
    main()
