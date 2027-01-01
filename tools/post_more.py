"""Sends a finished video that is already on YouTube to more platforms (owner 2026-12-23: the GPT-Live video was public
only on YouTube). Title and text come from YouTube; the file must be the same length as the YouTube video; the post id is
the same every time, so a second run never posts it twice.
python tools/post_more.py <youtube id> <short|long> <platforms> <r2://... | checkpoint:<production id>>"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path


def metadata(snippet: dict) -> dict:
    text = snippet.get("description", "")
    lines = [l for l in re.split(r"\n\s*Chapters\b", text)[0].splitlines()
             if "http" not in l and not l.startswith(("#", "Music:"))]
    return {"title": re.sub(r"\s*#[A-Za-z]\w*", "", snippet["title"]).strip(),
            "seo_body": re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip(),
            "hashtags": re.findall(r"(?m)#[A-Za-z]\w+", "\n".join(l for l in text.splitlines() if l.startswith("#")))[:7],
            "keywords": [], "chapters": re.findall(r"(?m)^\d+:\d\d .+$", text),
            "link": next(iter(re.findall(r"https://golidee\.com/(?!#)\S+", text)), "")}


def seconds(path: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                                capture_output=True, text=True, check=True).stdout.strip())


def the_file(where: str, want: float, store) -> Path:
    if where.startswith("r2://"):
        out = Path("post-more.mp4")
        urllib.request.urlretrieve(store.resolve(where, expires_seconds=3600), out)
        found = [out]
    else:
        pid = where.split(":", 1)[1]
        found = [p for root in ("release-packages", "productions", "build") for p in sorted((Path(root) / pid).rglob("*.mp4"))
                 if p.stat().st_size > 3_000_000]
    for p in found:
        sound = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(p)],
                               capture_output=True, text=True).stdout
        print(json.dumps({"file": str(p), "seconds": round(seconds(p), 1), "sound": bool(sound.strip())}))
        if "audio" in sound and abs(seconds(p) - want) <= 1.6:
            return p
    raise SystemExit(f"no file of {want} s with sound was found: nothing was posted")


def main(video_id: str, kind: str, platforms: str, where: str) -> None:
    from golide_engine.distribution.announce import seconds as yt_seconds, thumbnail
    from golide_engine.orchestration import reels
    from golide_engine.orchestration.studio_social import StudioSocialPublisher
    from golide_engine.storage.r2 import r2_store_from_environment
    from golide_engine.studio_bridge import StudioBridge
    from golide_engine.youtube.auth import services
    chosen = {p.strip().lower() for p in platforms.split(",") if p.strip()}
    if not chosen or chosen - set(reels.PLATFORMS) or "youtube" in chosen:
        raise SystemExit("platforms: " + ", ".join(p for p in reels.PLATFORMS if p != "youtube"))
    item = services()[0].videos().list(part="snippet,contentDetails,status", id=video_id).execute()["items"][0]
    if item["status"]["privacyStatus"] != "public":
        raise SystemExit("the video is not public on YouTube")
    store, bridge = r2_store_from_environment(), StudioBridge("https://studio.golidee.com")
    path = the_file(where, yt_seconds(item["contentDetails"]["duration"]), store)
    meta = metadata(item["snippet"])
    video_ref = reels.upload_media(store, path, f"{video_id}.mp4", "video/mp4", bridge)
    cover = Path("cover.jpg")
    cover.write_bytes(thumbnail(video_id))
    cover_ref = reels.upload_media(store, cover, f"{video_id}-cover.jpg", "image/jpeg", bridge, "image") if kind == "long" else None
    from datetime import datetime, timezone
    post_id = f"more-{video_id.strip('-').lower()}-" + "-".join(sorted(chosen))
    common = {"content_id": post_id, "metadata": meta, "video_ref": video_ref, "youtube_video_id": "",
              "owner_voice_ref": "elevenlabs:narration", "publish_at": datetime.now(timezone.utc).isoformat(), "cover_ref": cover_ref}
    if kind == "short":
        common["seconds"] = reels.clip_seconds(path)
    payload = (reels.long_social_payload if kind == "long" else reels.reels_payload)(**common)
    bridge.create_content(reels.keep_variants(payload, chosen, ""))
    results = StudioSocialPublisher(bridge=bridge).run_due()
    print(json.dumps({"status": "post_more", "post_id": post_id, "results": results}))
    mine = next((r for r in results if r["post_id"] == post_id), None)
    if not mine or mine["status"] != "published":
        raise SystemExit(f"not everywhere: {mine}")


if __name__ == "__main__":
    main(*[a for a in sys.argv[1:] if a != "--"][:4])
