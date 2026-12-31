# Two short parts of one interview: fetched once, by the first (cheap) downloader only, one try, never more than 25 cents; then the words, timed
import json, os, subprocess, sys, urllib.request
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
try:
    row = A._one_run(req, "https://www.youtube.com/watch?v=AVuwFPf_wD4", "1080p")
finally:
    for i in runs:
        d = req("GET", f"/actor-runs/{i}")["data"]; print("RUN", d["status"], "usd", d.get("usageTotalUsd"), "charged", d.get("chargedEventCounts"), flush=True)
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
