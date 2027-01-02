"""YouTube downloads through Apify (owner 2026-12-09), used by GoClip and the engine's model-video reader."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path


APIFY_ACTOR = "johnvc~youtube-download-api"
OWN_CAP_USD = 0.25               # the most one download of the owner's own may cost (31 Dec 2026: $1.50 a try could have eaten the month)


MANY_SITES = "web.harvester~video-downloader"
OTHER = re.compile(r"^https?://([a-z]+\.)*(tiktok\.com|instagram\.com|vimeo\.com|facebook\.com|fb\.watch|x\.com|twitter\.com)/", re.I)


def _other_site(req, url: str) -> dict:
    """TikTok, Instagram, Vimeo, Facebook and X (owner 2026-12-28), one downloader for all: under 1 cent for a short video, 6 cents for 99 minutes (link-trial.yml), a failed one
    is free. Its machine time is not in the run's own cap, so the run is stopped when it passes the link's limit."""
    cap = link_cap() or 0.5
    run = req("POST", f"/acts/{MANY_SITES}/runs?memory=4096&timeout=3600&maxTotalChargeUsd={cap}", {
        "startUrls": [{"url": url}], "videoQuality": "720" if link_cap() else "1080", "maxItemsPerUrl": 1, "maxDurationSeconds": 4 * 3600, "maxFileSizeMb": 4000,
        "proxyConfiguration": {"useApifyProxy": True}, "directDownload": True})["data"]
    while run.get("status") in ("READY", "RUNNING"):
        run = req("GET", f"/actor-runs/{run['id']}?waitForFinish=20")["data"]
        if float(run.get("usageTotalUsd") or 0) > cap:
            req("POST", f"/actor-runs/{run['id']}/abort")
            raise RuntimeError("This video is too big to fetch by its link. Upload the video file")
    rows = req("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
    row = next((i for i in rows if i.get("fileUrl")), None) if isinstance(rows, list) else None
    if not row:
        why = str(next((i.get("errorMessage") for i in rows if isinstance(i, dict) and i.get("errorMessage")), "") if isinstance(rows, list) else "")
        print(json.dumps({"apify": "refused", "by": "many sites", "why": why[:300]}), flush=True)
        if re.search(r"private|login|log in|subscriber|not found|removed|deleted", why, re.I):
            raise RuntimeError("This video is private, removed or for members only, so it cannot be downloaded")
        raise RuntimeError("This link could not be downloaded. Upload the video file")
    return row


def picture_height(address: str) -> int:
    """How tall the picture really is, read from the file's first bytes; 0 when it cannot be told."""
    try:
        said = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", address], capture_output=True, text=True, timeout=120).stdout
        return min(int(v) for v in said.strip().split("x")[:2])
    except (ValueError, OSError, subprocess.SubprocessError):
        return 0


def _bring(address: str, target: Path, part: tuple[float, float] | None) -> Path:
    """The file, or only the picked part of it (owner 2026-12-28: a long video never comes to our machine whole): read out of the file where it
    stands, nothing encoded again."""
    if not part:
        subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(target), address], check=True)
        return target
    start, end = part
    target = target.with_suffix(".mkv")      # takes any codec as it is
    for tried in range(3):
        ran = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", address,
                              "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", str(target)], capture_output=True, text=True)
        if ran.returncode == 0:
            return target
    raise RuntimeError(f"The part could not be read: {ran.stderr.strip()[-200:]}")


def _good(address: str, target: Path, part: tuple[float, float] | None) -> Path:
    """The file, opened before it counts: a downloader can say "done" and hand over a broken file (2 Jan 2027, his own link failed on it)."""
    got = _bring(address, target, part)
    if not picture_height(str(got)):
        got.unlink(missing_ok=True)
        raise RuntimeError("the file that came cannot be played")
    return got


def apify_download(url: str, folder: Path, quality: str = "1080p", name: str = "source", part: tuple[float, float] | None = None) -> tuple[Path, dict]:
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

    if OTHER.match(url):
        row = _other_site(req, url)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{name}.mp4"
        try:
            return _good(row["fileUrl"], target, part), {"title": str(row.get("title") or ""), "creator": str(row.get("author") or "")}
        except (RuntimeError, subprocess.SubprocessError) as error:
            raise RuntimeError("This link could not be downloaded. Upload the video file") from error
    # YouTube blocks by address, and every run gets a new one, so one refusal says nothing about the video (owner
    # 2026-12-24: a 7-minute video failed after one try each). The cheap downloader goes twice, then the one that always
    # uses home internet addresses, then the older backup, then the cheap one once more after a pause. A failed download
    # is free; each run has its own cap (owner 2026-12-11: $1.50 a video).
    ways = [("first", _one_run, 0), ("first, new address", _one_run, 15), ("home address", _home_run, 0),
            ("backup", _smaller, 0), ("first, after a pause", _one_run, 60)]
    if link_cap():        # a customer's link: the expensive backup is never asked, and a big file is taken smaller
        ways = [w for w in ways if w[1] is not _smaller]
    row, why, small, broken, file = None, [], [], 0, None
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.mp4"
    asked = int(quality.rstrip("p") or 0)
    for say, way, wait in ways:
        if wait:
            time.sleep(wait)
        try:
            got = way(req, url, quality)
            tall = picture_height(got["fileUrl"])
            print(json.dumps({"apify": "downloaded", "by": say, "height": tall, "refused_before": len(why)}), flush=True)
            if asked >= 720 and 0 < tall < 700:       # "1080p" that comes as 360p is no 1080p (30 Dec 2026, a podcast edited from 640 x 360): the next one is asked
                small.append((tall, got)); why.append(f"only {tall}p came")
                if link_cap() and len(small) > 1:      # a customer's link: two downloaders agree, and each one costs
                    break
                continue
            try:
                file = _good(got["fileUrl"], target, part)
            except (RuntimeError, subprocess.SubprocessError):      # the next downloader is asked; a customer's link pays for 2 broken files at most
                broken += 1; why.append("a broken file came")
                print(json.dumps({"apify": "broken file", "by": say}), flush=True)
                if link_cap() and broken > 1:
                    break
                continue
            row = got
            break
        except Exception as error:  # noqa: BLE001 - the next downloader is the answer; every reason stays in the log
            said = str(error)
            if getattr(error, "code", None) == 403 and hasattr(error, "read"):
                said += " " + error.read().decode("utf-8", "replace")[:300]
            if "usage hard limit" in said:                # nobody blocked us: the month's money at the downloader is used up, and no other way of theirs will run
                raise RuntimeError("Link downloads are used up for this month. Upload the video file") from error
            why.append(said)
            print(json.dumps({"apify": "refused", "by": say, "why": str(error)[:300]}), flush=True)
    if row is None and small:                          # nobody had it bigger: the best there is, and the job says so
        tall, row = max(small, key=lambda e: e[0])
        try:
            file = _good(row["fileUrl"], target, part)
            row = {**row, "low": tall}
        except (RuntimeError, subprocess.SubprocessError):
            row = None
    if row is None:
        if any(re.search(r"private|removed|deleted|members|age.?restrict|does not exist", w, re.I) for w in why):
            raise RuntimeError("This video is private, removed or for members only, so it cannot be downloaded")
        raise RuntimeError("YouTube did not give a working file for this link. Upload the video file" if broken else f"YouTube blocked this download {len(why)} times. Press Run again later, or upload the video file")
    return file, {"title": str(row.get("title") or ""), "creator": str(row.get("channel") or row.get("uploader") or ""), **({"low": row["low"]} if row.get("low") else {})}


HOME_ACTOR = "memo23~youtube-video-downloader"


def link_cap() -> float:
    """The most one download may cost, for a GoClip customer's link (0 = the owner's own limits)."""
    return float(os.getenv("APIFY_LINK_CAP_USD") or 0)


def _home_run(req, url: str, quality: str) -> dict:
    """memo23's downloader: home internet addresses for every video, included in its price ($0.02-0.05 a video, $0.008
    per 10 MB on large files, failed downloads free). Returns a row shaped like the main downloader's."""
    row = _items(req, HOME_ACTOR, link_cap() or OWN_CAP_USD, {"videoUrls": [url], "quality": "720p" if link_cap() else quality, "format": "mp4", "perVideoTimeoutSecs": 1800}, 2048)
    good = next((i for i in row if i.get("downloadUrl") and not i.get("error")), None)
    if not good:
        raise RuntimeError(str(next((i.get("error") for i in row if i.get("error")), "no file came back")))
    return {"fileUrl": good["downloadUrl"], "title": good.get("title"), "channel": good.get("channel")}


def _items(req, actor: str, cap: float, body: dict, memory: int = 4096) -> list[dict]:
    """One run of a downloader, waited for: the rows it wrote."""
    import time

    run = req("POST", f"/acts/{actor}/runs?memory={memory}&maxTotalChargeUsd={cap}", body)["data"]
    deadline = time.time() + 3 * 3600
    while run.get("status") in ("READY", "RUNNING"):
        if time.time() > deadline:
            raise RuntimeError("the download took longer than 3 hours")
        run = req("GET", f"/actor-runs/{run['id']}?waitForFinish=60")["data"]
    rows = req("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
    rows = [i for i in rows if i] if isinstance(rows, list) else []
    if not rows:
        raise RuntimeError(f"the download {str(run.get('status')).lower()} ({run.get('statusMessage') or 'no reason given'})")
    return rows


def _smaller(req, url: str, quality: str) -> dict:
    """The backup takes files up to its own size limit (230 MB): a video too big for it is taken again at the next lower
    quality, down to 360p (owner 2026-12-11: "nobody's caring about the quality, they're caring about the information")."""
    steps = [q for q in ("1080p", "720p", "480p", "360p") if int(q[:-1]) <= int(quality.rstrip("p"))] or [quality]
    for i, step in enumerate(steps):
        try:
            return _backup_run(req, url, step)
        except _TooBig:
            if i == len(steps) - 1:
                raise
    raise RuntimeError("no quality to try")


BACKUP_ACTOR = "solidcode~youtube-video-downloader"


def _backup_run(req, url: str, quality: str) -> dict:
    """solidcode's downloader: $0.036 a video minute at 1080p, residential fallback from $0.015/MB only when it
    delivers, failed downloads free. Returns a row shaped like the main downloader's (fileUrl, title, channel)."""
    cap = OWN_CAP_USD
    items = _items(req, BACKUP_ACTOR, cap, {"urls": [url], "quality": quality.rstrip("p"), "format": "video", "residentialProxyMode": "fallback"})
    row = next((i for i in items if i.get("downloadUrl") and i.get("status", "success") == "success"), None)
    if not row:
        reason = next((i.get("failureReason") or i.get("error") or i.get("failureCode") for i in items if i), None)
        if re.search(r"larger than|too large|size limit|MB limit", str(reason), re.I):
            raise _TooBig(str(reason))
        raise RuntimeError(f"The backup downloader could not take this video: {reason or 'no reason given'}")
    print(json.dumps({"apify": "backup downloaded", "quality": quality, "paid_mb": row.get("paidMegabytes"),
                      "size_mb": round((row.get("fileSizeBytes") or 0) / 1e6)}), flush=True)
    return {"fileUrl": row["downloadUrl"], "title": row.get("title"), "channel": row.get("uploader")}


class _TooBig(RuntimeError):
    """The backup downloader's file is over its size limit at this quality."""


def _one_run(req, url: str, quality: str) -> dict:
    items = _items(req, APIFY_ACTOR, link_cap() or OWN_CAP_USD, {"videoUrls": [url], "format": "video", "quality": quality, "videoCodec": "smallest"})
    row = next((i for i in items if i.get("fileUrl")), None)
    if not row:
        raise RuntimeError(str(next((i.get("error") or i.get("errorCode") or i.get("status") for i in items), "no file came back")))
    return row
