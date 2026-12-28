"""Does the many-sites downloader take these links, how long are they, and what did it cost? (owner 2026-12-28: links beyond YouTube.)
One run a link, each with its own cap; nothing is kept. link-trial.yml runs it."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

ACTOR, API = "web.harvester~video-downloader", "https://api.apify.com/v2"
CAP = 0.15          # dollars a link, for the downloader's own charge; the run is stopped as well when its machine time passes it


def req(method: str, path: str, body: dict | None = None):
    r = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, method=method,
                               headers={"Authorization": f"Bearer {os.environ['APIFY_TOKEN'].strip()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp:
        return json.loads(resp.read().decode() or "{}")


def trial(link: str) -> dict:
    began = time.time()
    run = req("POST", f"/acts/{ACTOR}/runs?memory=4096&timeout=900&maxTotalChargeUsd={CAP}", {
        "startUrls": [{"url": link}], "videoQuality": "720", "maxItemsPerUrl": 1, "maxDurationSeconds": 10800, "maxFileSizeMb": 3400,
        "proxyConfiguration": {"useApifyProxy": True}, "directDownload": True})["data"]
    while run["status"] in ("READY", "RUNNING") and time.time() - began < 900:
        run = req("GET", f"/actor-runs/{run['id']}?waitForFinish=20")["data"]
        if float(run.get("usageTotalUsd") or 0) > CAP:
            run = req("POST", f"/actor-runs/{run['id']}/abort")["data"]
            break
    rows = req("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
    row = rows[0] if rows else {}
    run = req("GET", f"/actor-runs/{run['id']}")["data"]
    opens = 0
    if row.get("fileUrl"):
        with urllib.request.urlopen(urllib.request.Request(row["fileUrl"], headers={"Range": "bytes=0-99"}), timeout=60) as r:
            opens = r.status
    return {"link": link, "status": run["status"], "ok": bool(row.get("fileUrl")), "seconds": row.get("durationSeconds"), "mb": round((row.get("sizeBytes") or 0) / 1e6, 1),
            "size": f"{row.get('width')}x{row.get('height')}", "title": str(row.get("title") or "")[:60], "why": str(row.get("errorMessage") or run.get("statusMessage") or "")[:160],
            "usage_usd": run.get("usageTotalUsd"), "charged": run.get("chargedEventCounts"), "opens": opens, "took": round(time.time() - began)}


def part(link: str) -> dict:
    """Only a part of a long stream, never the whole (owner 2026-12-28: "i dont think the solution is download these long videos"): link#t=3600-4200.
    Straight from the site's own pieces with yt-dlp: the picture of that part, and its sound alone. Free."""
    import re
    import subprocess
    import tempfile
    from pathlib import Path
    url, _, span = link.partition("#t=")
    out = {"link": link, "ok": False, "usage_usd": 0}
    with tempfile.TemporaryDirectory() as d:
        if re.search(r"twitch\.tv", url):
            from golide_engine.goclip.stream_part import fetch_part
            began, (x, y) = time.time(), (float(v) for v in span.split("-"))
            f = fetch_part(url, Path(d), x, y)
            seen = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_name,height", "-of", "json", str(f)], capture_output=True, text=True)
            out.update(took=round(time.time() - began), seen=json.loads(seen.stdout or "{}"))
            out["ok"] = bool(out["seen"].get("format"))
        else:       # YouTube refuses a server's own address: a downloader with home addresses, told the part (3 cents a part, whatever its length)
            began, (a, b) = time.time(), (time.strftime("%H:%M:%S", time.gmtime(int(x))) for x in span.split("-"))
            run = req("POST", f"/acts/nodexagent~youtube-video-cut-and-download/runs?timeout=1800&maxTotalChargeUsd={CAP}", {"url": url, "trim": True, "startTime": a, "endTime": b, "quality": "720p"})["data"]
            while run["status"] in ("READY", "RUNNING") and time.time() - began < 1800:
                run = req("GET", f"/actor-runs/{run['id']}?waitForFinish=20")["data"]
            rows = req("GET", f"/datasets/{run['defaultDatasetId']}/items?clean=1&format=json")
            row = rows[0] if rows else {}
            run = req("GET", f"/actor-runs/{run['id']}")["data"]
            if not row:         # why it stopped, and what it wants to be asked
                with urllib.request.urlopen(urllib.request.Request(f"{API}/actor-runs/{run['id']}/log", headers={"Authorization": f"Bearer {os.environ['APIFY_TOKEN'].strip()}"}), timeout=60) as r:
                    out["log"] = r.read().decode("utf-8", "replace")[-900:]
                build = req("GET", f"/actor-builds/{run['buildId']}")["data"]
                shape = json.loads(build.get("inputSchema") or "{}").get("properties", {})
                out["asks"] = {k: v.get("enum") or v.get("type") for k, v in shape.items()}
            files = [v for v in row.values() if isinstance(v, str) and v.startswith("http") and ("key-value-stores" in v or ".mp4" in v)]
            seen = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_name,height", "-of", "json", files[0]], capture_output=True, text=True) if files else None
            out.update(status=run["status"], why=str(run.get("statusMessage") or "")[:200], usage_usd=run.get("usageTotalUsd"), charged=run.get("chargedEventCounts"), took=round(time.time() - began),
                       seen=json.loads(seen.stdout or "{}") if seen else {}, fields=sorted(row), said=json.dumps(row)[:400])
            out["ok"] = bool(out["seen"].get("format"))
    return out


def shared(link: str) -> dict:
    """A Drive or Dropbox file, fetched exactly as a customer's is (free), measured and thrown away."""
    import subprocess
    import tempfile
    from pathlib import Path
    from golide_engine.goclip.shared_file import fetch_shared, shared_file
    began = time.time()
    with tempfile.TemporaryDirectory() as d:
        f = fetch_shared(shared_file(link), Path(d))
        seen = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name,width,height", "-of", "json", str(f)], capture_output=True, text=True)
        return {"link": link, "ok": seen.returncode == 0, "mb": round(f.stat().st_size / 1e6, 1), "seen": json.loads(seen.stdout or "{}"), "usage_usd": 0, "took": round(time.time() - began)}


if __name__ == "__main__":
    from golide_engine.goclip.shared_file import shared_file
    spent = 0.0
    for one in " ".join(sys.argv[1:]).split():
        if spent > 0.6:
            print("stopped: 60 cents used"); break
        try:
            out = part(one) if "#t=" in one else shared(one) if shared_file(one) else trial(one)
        except Exception as error:  # noqa: BLE001 - the next link is still tried
            out = {"link": one, "ok": False, "why": str(error)[:200]}
        spent += float(out.get("usage_usd") or 0)
        print(json.dumps(out), flush=True)
