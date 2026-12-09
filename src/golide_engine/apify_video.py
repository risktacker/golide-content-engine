"""YouTube downloads through Apify (owner 2026-12-09), used by GoClip and the engine's model-video reader."""
from __future__ import annotations

import json
import os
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
        raise RuntimeError(f"Apify could not download this video: {reason}")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.mp4"
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(target), row["fileUrl"]], check=True)
    return target, {"title": str(row.get("title") or ""), "creator": str(row.get("channel") or row.get("uploader") or "")}
