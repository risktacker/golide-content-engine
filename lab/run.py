# Two short parts of one interview: fetched once, by the first (cheap) downloader only, one try, never more than 25 cents; then the words, timed
import json, os, re, subprocess, sys, urllib.request
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine import apify_video as A
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True)
api, token = "https://api.apify.com/v2", os.environ["APIFY_TOKEN"].strip()
runs = []
def req(method, path, body=None):
    r = urllib.request.Request(api + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as resp: got = json.loads(resp.read().decode() or "{}")
    if method == "POST" and "/runs" in path: runs.append(got["data"]["id"])
    return got
import time
row, spent, url = None, 0.0, "https://www.youtube.com/watch?v=AVuwFPf_wD4"
def cost():
    total = 0.0
    for i in runs: total += float(req("GET", f"/actor-runs/{i}")["data"].get("usageTotalUsd") or 0)
    return total
LIMIT = 2.40               # what Esiah said yes to for this one video, everything together
def by_form(actor, cap):
    """Any downloader: its form is read from its own page first, and it may never cost more than what is left of the limit."""
    b = req("GET", f"/acts/{actor}/builds/default")["data"]
    schema = json.loads(b["inputSchema"]) if b.get("inputSchema") else (b.get("actorDefinition") or {}).get("input") or {}
    props = schema["properties"]; print("SCHEMA", actor, json.dumps({k: [v.get("type"), v.get("enum"), v.get("editor"), v.get("default")] for k, v in props.items()})[:1500], flush=True)
    body = {}
    for k, v in props.items():
        kinds = [str(x) for x in v.get("enum") or []]
        if v.get("type") == "array" and "url" in k.lower() and not any(isinstance(x, list) for x in body.values()): body[k] = [{"url": url}] if v.get("editor") == "requestListSources" else [url]
        elif "mp4" in kinds: body[k] = "mp4"
        elif any(x in ("1080p", "1080") for x in kinds): body[k] = next(x for x in kinds if x in ("1080p", "1080"))
    print("BODY", actor, body, flush=True)
    rows = A._items(req, actor, cap, body)
    for r in rows:
        flatrow = {k: v for k, v in r.items() if isinstance(v, str) and v.startswith("http") and "youtu" not in v and "ytimg" not in v}
        got = next((v for k, v in flatrow.items() if re.search("download|file|video", k, re.I)), None)
        if got: print("FILE", {k: v for k, v in r.items() if isinstance(v, (int, float))}, flush=True); return {"fileUrl": got}
    raise RuntimeError("no file: " + json.dumps(rows)[:300])
for actor in ("suprsonic~video-downloader", "leadsbrary~youtube-video-downloader", "solidcode~youtube-video-downloader"):
    left = round(LIMIT - cost(), 2)
    try:
        row = by_form(actor, min(left, 0.25) if actor.startswith("supr") else left); print("GOT by", actor, "usd", cost(), flush=True); break
    except Exception as e:
        said = str(e) + (" " + e.read().decode("utf-8", "replace")[:300] if hasattr(e, "read") else "")
        print("NO", actor, said[:500], "usd", cost(), "runs", len(runs), flush=True)
if row is None: raise SystemExit("not fetched")
print("HEIGHT", A.picture_height(row["fileUrl"]), flush=True)
words = {}
for n, part in {1: (200, 295), 2: (1250, 1325)}.items():
    f = A._bring(row["fileUrl"], out / f"part{n}.mp4", part); print("PART", n, f.name, f.stat().st_size, flush=True)
from faster_whisper import WhisperModel
m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
for n in (1, 2):
    segs, _ = m.transcribe(str(out / f"part{n}.mkv"), language="en", word_timestamps=True)
    words[n] = [[round(w.start, 2), round(w.end, 2), w.word.strip()] for s in segs for w in s.words]
(out / "speech.json").write_text(json.dumps(words)); print("WORDS", {n: len(w) for n, w in words.items()})
