"""YouTube downloads through Apify (owner 2026-12-09), used by GoClip and the engine's model-video reader."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path


APIFY_ACTOR = "johnvc~youtube-download-api"


def apify_download(url: str, folder: Path, quality: str = "1080p", name: str = "source") -> tuple[Path, dict]:
    """A YouTube video through Apify (owner 2026-12-09): its downloader fetches YouTube from its own network, so no
    cookies; on the free plan's monthly $5 (no card) it costs about $0.01 per 1,000 video minutes. GoClip asks for
    1080p, the engine's model-video reader for 360p."""
    import time
    import urllib.request

    token = os.environ["APIFY_TOKEN"].strip()
    api = "https://api.apify.com/v2"

    def req(method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"{api}{path}", data=data, method=method,
                                   headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=120) as resp:
            return json.loads(resp.read().decode() or "{}")

    # YouTube now and then blocks the address Apify's downloader comes from (owner 2026-12-11: YOUTUBE_BLOCKED three
    # times on a TJR video). The cheap downloader goes first; when YouTube blocks it, the backup downloader takes the
    # video from another network and, only if that is blocked too, over a rented residential connection (charged only
    # when it delivers). Each backup run is capped (owner 2026-12-11: $1.50 a video).
    try:
        row = _one_run(req, url, quality)
    except _Blocked as blocked:
        print(json.dumps({"apify": "backup downloader", "after": str(blocked)}), flush=True)
        # the backup takes files up to its own size limit (230 MB): a video too big for it is taken again at the next
        # lower quality, down to 360p (owner 2026-12-11: "nobody's caring about the quality, they're caring about the
        # information"). A refused run is free.
        steps = [q for q in ("1080p", "720p", "480p", "360p") if int(q[:-1]) <= int(quality.rstrip("p"))] or [quality]
        for i, step in enumerate(steps):
            try:
                row = _backup_run(req, url, step)
                break
            except _TooBig as big:
                if i == len(steps) - 1:
                    raise RuntimeError(f"The video is too big for the backup downloader even at 360p ({big}). "
                                       f"Record or trim the part you need and upload it") from None
                print(json.dumps({"apify": "too big", "at": step, "next": steps[i + 1]}), flush=True)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.mp4"
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(target), row["fileUrl"]], check=True)
    return target, {"title": str(row.get("title") or ""), "creator": str(row.get("channel") or row.get("uploader") or "")}


BACKUP_ACTOR = "solidcode~youtube-video-downloader"
BACKUP_CAP_USD = 1.5


def _backup_run(req, url: str, quality: str) -> dict:
    """solidcode's downloader: $0.036 a video minute at 1080p, residential fallback from $0.015/MB only when it
    delivers, failed downloads free. Returns a row shaped like the main downloader's (fileUrl, title, channel)."""
    import time

    cap = BACKUP_CAP_USD if quality.startswith("1080") else 0.5
    run = req("POST", f"/acts/{BACKUP_ACTOR}/runs?memory=4096&maxTotalChargeUsd={cap}",
              {"urls": [url], "quality": quality.rstrip("p"), "format": "video", "residentialProxyMode": "fallback"})["data"]
    deadline = time.time() + 3 * 3600
    while run.get("status") in ("READY", "RUNNING"):
        if time.time() > deadline:
            raise RuntimeError("the backup download took longer than 3 hours")
        run = req("GET", f"/actor-runs/{run['id']}?waitForFinish=60")["data"]
    items = req("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
    items = items if isinstance(items, list) else []
    row = next((i for i in items if i.get("downloadUrl") and i.get("status", "success") == "success"), None)
    if not row:
        reason = next((i.get("failureReason") or i.get("error") or i.get("failureCode") for i in items if i), None)
        if re.search(r"larger than|too large|size limit|MB limit", str(reason), re.I):
            raise _TooBig(str(reason))
        raise RuntimeError(f"The backup downloader could not take this video: {reason or str(run.get('status')).lower()}. "
                           f"Upload the video instead")
    print(json.dumps({"apify": "backup downloaded", "quality": quality, "paid_mb": row.get("paidMegabytes"),
                      "size_mb": round((row.get("fileSizeBytes") or 0) / 1e6)}), flush=True)
    return {"fileUrl": row["downloadUrl"], "title": row.get("title"), "channel": row.get("uploader")}


class _TooBig(RuntimeError):
    """The backup downloader's file is over its size limit at this quality."""


class _Blocked(RuntimeError):
    """YouTube refused the download for this run's address: worth another run."""


def _one_run(req, url: str, quality: str) -> dict:
    import time

    run = req("POST", f"/acts/{APIFY_ACTOR}/runs?memory=4096&maxTotalChargeUsd=0.5",
              {"videoUrls": [url], "format": "video", "quality": quality, "videoCodec": "smallest"})["data"]
    deadline = time.time() + 3 * 3600
    while run.get("status") in ("READY", "RUNNING"):
        if time.time() > deadline:
            raise RuntimeError("Apify's download took longer than 3 hours")
        run = req("GET", f"/actor-runs/{run['id']}?waitForFinish=60")["data"]
    if run.get("status") != "SUCCEEDED":
        raise RuntimeError(f"Apify's download {str(run.get('status')).lower()} ({run.get('statusMessage') or 'no reason given'})")
    items = req("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
    items = items if isinstance(items, list) else []
    row = next((i for i in items if i.get("fileUrl")), None)
    if not row:
        reason = next((i.get("error") or i.get("errorCode") or i.get("status") for i in items if i), "no file came back")
        raise (_Blocked if re.search(r"BLOCK|BOT|SIGN.?IN|429|FORBIDDEN|UNAVAILABLE", str(reason), re.I) else RuntimeError)(
            f"Apify could not download this video: {reason}")
    return row
