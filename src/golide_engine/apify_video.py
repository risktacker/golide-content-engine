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

    # YouTube now and then blocks the address Apify's downloader comes from (owner 2026-12-11: YOUTUBE_BLOCKED on a
    # TJR video). Each new run comes from another address, so a block is tried again, up to 3 runs in all.
    row, reason = None, "no file came back"
    for attempt in range(3):
        if attempt:
            print(json.dumps({"apify": "retry", "attempt": attempt + 1, "after": reason}), flush=True)
            time.sleep(60 * attempt)
        try:
            row = _one_run(req, url, quality)
        except _Blocked as blocked:
            reason = str(blocked)
            continue
        break
    if not row:
        raise RuntimeError(f"Apify could not download this video after 3 tries: {reason}")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.mp4"
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(target), row["fileUrl"]], check=True)
    return target, {"title": str(row.get("title") or ""), "creator": str(row.get("channel") or row.get("uploader") or "")}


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
