"""Shorts as Instagram and Facebook Reels (and a LinkedIn video), with a real cover image.

Instagram uses the first frame as the cover when none is given, and the first
frame of a GOLIDE Black video is still empty black (the drawing has not
started). So every Reel gets a cover: the frame from the first part of the
video where the most of the illustration is on screen.
"""

from __future__ import annotations

import json

import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np


def pick_cover(video: Path, output: Path, *, search_fraction: float = 0.4) -> Path:
    """Save the most fully drawn frame from the first part of the video."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    duration = float(probe.stdout.strip() or 0)
    window = max(3.0, duration * search_fraction)
    w, h = 54, 96
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-t", f"{window:.2f}", "-i", str(video),
         "-vf", f"fps=2,scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    # Ignore the caption band at the bottom: judge the drawing area only.
    ink = frames[:, : int(h * 0.66), :]
    score = (ink > 60).mean(axis=(1, 2))
    best = int(np.argmax(score)) if len(score) else 0
    at = min(best / 2.0 + 0.25, max(0.0, duration - 0.1))
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1",
         "-q:v", "2", str(output)],
        check=True,
    )
    return output


# 2026-11-04 (owner): every video, engine or his own, can go to only some platforms. He picks
# them in Studio when he uploads the recording; no choice means everywhere except
# LinkedIn. ["none"] means nowhere: the video is emailed to him to post himself.
PLATFORMS = ("youtube", "instagram", "facebook", "linkedin", "tiktok")
# 2026-12-22 (owner: "I choose content which goes to LinkedIn... LinkedIn is special"): only when he ticks it.
# TikTok too (2026-12-23): "it depends on me when I'm choosing which social to go to".
ONLY_WHEN_TICKED = {"linkedin", "tiktok"}


def paused_platforms() -> set[str]:
    """Owner 2026-11-25: platforms switched off for every video until he turns them back on
    (config/edit-engine.json "paused_platforms"): nothing is uploaded there. GOLIDE_PAUSED_PLATFORMS (comma list,
    may be empty) overrides it, for tests and one-off runs."""
    import os
    if "GOLIDE_PAUSED_PLATFORMS" in os.environ:
        return {p.strip().lower() for p in os.environ["GOLIDE_PAUSED_PLATFORMS"].split(",") if p.strip()}
    try:
        cfg = json.loads((Path(__file__).resolve().parents[3] / "config" / "edit-engine.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {str(p).strip().lower() for p in cfg.get("paused_platforms") or []}


def _tagged(title: Any, metadata: dict[str, Any]) -> str:
    """Owner 2026-12-15: every title on every platform carries at least 2 hashtags."""
    from ..youtube_metadata import title_with_hashtags
    return title_with_hashtags(str(title or ""), metadata)


def chosen_platforms(spec: dict[str, Any]) -> set[str]:
    chosen = spec.get("platforms")
    base = set(PLATFORMS) - ONLY_WHEN_TICKED if not isinstance(chosen, list) else {str(p).strip().lower() for p in chosen} & set(PLATFORMS)
    return base - paused_platforms()


def keep_variants(payload: dict[str, Any], platforms: set[str] | None, youtube_video_id: str) -> dict[str, Any]:
    """Drop the platforms not chosen; YouTube is only recorded when it was uploaded."""
    paused = paused_platforms()          # owner 2026-11-25: switched-off platforms never get a post, on any path
    payload["variants"] = [
        v for v in payload["variants"]
        if (v["platform"] != "tiktok" if platforms is None else v["platform"] in platforms)   # TikTok only when ticked
        and v["platform"] not in paused
        and (v["platform"] != "youtube" or youtube_video_id)
    ]
    return payload


def upload_media(store, path: Path, name: str, content_type: str, bridge=None, kind: str = "video"):
    upload = store.upload_bytes(filename=name, media_kind=kind, data=path.read_bytes(),
                                content_type=content_type, retention_hours=72)
    if bridge is not None:
        try:
            bridge.register_media([{"media_ref": upload.media_ref, "media_kind": kind,
                                    "expires_at": upload.expires_at.isoformat()}])
        except Exception as exc:  # tracking only
            print({"status": "media_register_failed", "error": str(exc)})
    return upload.media_ref


def release_time(publish_at: str | None, now: datetime | None = None) -> str:
    """When the social copies go out: YouTube's release time, or now if that has passed
    (2026-10-21: a short recorded early went to Instagram and Facebook an hour before
    YouTube published it)."""
    now = now or datetime.now(timezone.utc)
    try:
        at = datetime.fromisoformat(str(publish_at).replace("Z", "+00:00"))
    except ValueError:
        return now.isoformat()
    return max(at, now).astimezone(timezone.utc).isoformat()


def clip_seconds(video: Path) -> float:
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                    capture_output=True, text=True, check=True).stdout.strip() or 0)
    except (OSError, ValueError, subprocess.CalledProcessError):
        return 0.0


def reels_payload(*, content_id: str, metadata: dict[str, Any], video_ref: str, cover_ref: str | None,
                  youtube_video_id: str, owner_voice_ref: str, publish_at: str | None = None,
                  seconds: float = 0.0) -> dict[str, Any]:
    from ..youtube_metadata import social_caption
    caption = social_caption(str(metadata.get("title", "")), metadata, 2100)
    instagram_caption = social_caption(str(metadata.get("title", "")), metadata, 2100, include_link=False)
    cover = [f"cover:{cover_ref}"] if cover_ref else []
    return {
        "id": content_id,
        "content_class": "short",
        "title": metadata.get("title", ""),
        "master_text": caption,
        "owner_voice_media_ref": owner_voice_ref,
        "media_approved": True,
        "qa_approved": True,
        "release_approved": True,
        "scheduled_at": release_time(publish_at),
        "variants": [
            {"platform": "instagram", "title": "", "body": instagram_caption, "media_ref": video_ref, "parts": cover},
            # Facebook's Reels door takes 3 to 90 seconds; a longer Short goes in as a Page video (a title marks it)
            {"platform": "facebook", "title": _tagged(metadata.get("title", ""), metadata) if seconds > 90 else "",
             "body": caption, "media_ref": video_ref, "parts": cover},
            {"platform": "linkedin", "title": "", "body": caption, "media_ref": video_ref, "parts": cover},
            {"platform": "tiktok", "title": "", "body": instagram_caption[:2000], "media_ref": video_ref, "parts": []},
            {"platform": "youtube", "title": _tagged(metadata.get("title", ""), metadata), "body": "",
             "media_ref": video_ref, "parts": [f"youtube:{youtube_video_id}"]},
        ],
    }


def publish_reels(*, bridge, store, publisher_factory, production_id: str, video: Path,
                  metadata: dict[str, Any], youtube_video_id: str, owner_voice_ref: str,
                  video_ref: str | None = None, content_id: str | None = None,
                  cover: Path | None = None, publish_at: str | None = None,
                  platforms: set[str] | None = None) -> dict[str, Any]:
    """Upload (if needed), queue the IG/FB/LinkedIn Reels for one short at YouTube's
    release time, and publish them now if that time has already come."""
    if not ((set(PLATFORMS) if platforms is None else platforms) - {"youtube"} - paused_platforms()):
        return {"social_post_id": None, "reels_status": "skipped_by_owner", "cover_ref": None}
    if video_ref is None:
        video_ref = upload_media(store, video, f"{production_id}.mp4", "video/mp4", bridge)
    cover_ref = None
    try:
        # The designed cover the renderer wrote (2026-10-08 audit: it lives next to the
        # build video, not in the release package); older renders fall back to a frame.
        if cover is None or not Path(cover).exists():
            cover = pick_cover(video, video.with_name(video.stem + "-cover.jpg"))
        cover_ref = upload_media(store, cover, f"{production_id}-cover.jpg", "image/jpeg", bridge, "image")
    except Exception as exc:  # a missing cover must not block the Reel
        print({"status": "cover_failed", "error": str(exc)})
    content_id = content_id or f"{production_id}-reels"
    bridge.create_content(keep_variants(reels_payload(
        content_id=content_id, metadata=metadata, video_ref=video_ref, cover_ref=cover_ref,
        youtube_video_id=youtube_video_id, owner_voice_ref=owner_voice_ref, publish_at=publish_at,
        seconds=clip_seconds(video),
    ), platforms, youtube_video_id))
    results = publisher_factory().run_due()
    mine = next((r for r in results if r.get("post_id") == content_id), None)
    return {"social_post_id": content_id, "reels_status": mine["status"] if mine else "not_claimed",
            "cover_ref": cover_ref}


def long_social_payload(*, content_id: str, metadata: dict[str, Any], video_ref: str,
                        youtube_video_id: str, owner_voice_ref: str, publish_at: str,
                        cover_ref: str | None = None) -> dict[str, Any]:
    """A long video at YouTube's release time as a native Facebook video, a LinkedIn
    video and (owner direction 2026-10-13) an Instagram Reel."""
    title = str(metadata.get("title", "")).strip()
    from ..youtube_metadata import social_caption
    caption = social_caption(title, metadata, 2900)
    return {
        "id": content_id,
        "content_class": "long",
        "title": title,
        "master_text": caption,
        "owner_voice_media_ref": owner_voice_ref,
        "media_approved": True,
        "qa_approved": True,
        "release_approved": True,
        "scheduled_at": publish_at,
        "variants": [
            {"platform": "youtube", "title": _tagged(title, metadata), "body": "", "media_ref": video_ref,
             "parts": [f"youtube:{youtube_video_id}"]},
            # A title marks a normal (landscape) Facebook video rather than a Reel.
            {"platform": "facebook", "title": _tagged(title, metadata), "body": caption, "media_ref": video_ref,
             "parts": [f"cover:{cover_ref}"] if cover_ref else []},
            {"platform": "linkedin", "title": "", "body": caption, "media_ref": video_ref,
             "parts": [f"cover:{cover_ref}"] if cover_ref else []},
            # Instagram captions stop at 2,200 characters.
            {"platform": "instagram", "title": "", "body": social_caption(title, metadata, 2200), "media_ref": video_ref,
             "parts": [f"cover:{cover_ref}"] if cover_ref else []},
            {"platform": "tiktok", "title": "", "body": social_caption(title, metadata, 2000, include_link=False),
             "media_ref": video_ref, "parts": []},
        ],
    }


def queue_long_social(*, bridge, store, production_id: str, video: Path, metadata: dict[str, Any],
                      youtube_video_id: str, owner_voice_ref: str, publish_at: str,
                      cover: Path | None = None, platforms: set[str] | None = None) -> dict[str, Any]:
    """Upload the long video and queue Instagram, Facebook and LinkedIn for the release time."""
    if platforms is not None and not (platforms - {"youtube"}):
        return {"social_post_id": None, "status": "skipped_by_owner", "publish_at": publish_at}
    # 2026-12-26: the same 30 minutes to look at it first as on YouTube (his own videos have no slot: they went out at once)
    from ..youtube.uploader import release_time as youtube_time
    publish_at = youtube_time(publish_at or datetime.now(timezone.utc).isoformat()).isoformat().replace("+00:00", "Z")
    video_ref = upload_media(store, video, f"{production_id}.mp4", "video/mp4", bridge)
    cover_ref = None
    if cover is not None and Path(cover).exists():
        try:
            cover_ref = upload_media(store, cover, f"{production_id}-cover.jpg", "image/jpeg", bridge, "image")
        except Exception as exc:  # the video still goes out
            print({"status": "cover_failed", "error": str(exc)})
    content_id = f"{production_id}-social"
    bridge.create_content(keep_variants(long_social_payload(
        content_id=content_id, metadata=metadata, video_ref=video_ref,
        youtube_video_id=youtube_video_id, owner_voice_ref=owner_voice_ref, publish_at=publish_at,
        cover_ref=cover_ref,
    ), platforms, youtube_video_id))
    return {"social_post_id": content_id, "status": "queued", "publish_at": publish_at}
