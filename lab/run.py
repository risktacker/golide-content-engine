import json, os, subprocess, sys, time, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0, "src")
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True)
tok = os.environ["APIFY_TOKEN"].strip(); note = []; URL = "https://www.youtube.com/watch?v=pN4EAXGAVtQ"
def req(method, path, body=None):
    r = urllib.request.Request("https://api.apify.com/v2" + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=120) as f: return json.loads(f.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} " + " ".join(e.read().decode()[:600].split()))
def size(u):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,codec_name,bit_rate", "-of", "csv=p=0", u], capture_output=True, text=True).stdout.strip()
import golide_engine.apify_video as A
def home(q, cap):
    rows = A._items(req, A.HOME_ACTOR, cap, {"videoUrls": [URL], "quality": q, "format": "mp4"}, 2048)
    row = next((i for i in rows if i.get("downloadUrl")), None)
    if not row: raise RuntimeError(json.dumps(rows)[:500])
    return {"fileUrl": row["downloadUrl"]}
def many(q):
    rows = A._items(req, A.MANY_SITES, 1.0, {"startUrls": [{"url": URL}], "videoQuality": q, "maxItemsPerUrl": 1, "maxDurationSeconds": 4 * 3600, "maxFileSizeMb": 4000, "proxyConfiguration": {"useApifyProxy": True}, "directDownload": True})
    row = next((i for i in rows if i.get("fileUrl")), None)
    if not row: raise RuntimeError(json.dumps(rows)[:500])
    return row
got = None
for name, way in (("home 1080", lambda: home("1080p", 2)), ("many sites 1080", lambda: many("1080")), ("first 1080", lambda: A._one_run(req, URL, "1080p"))):
    t = time.time()
    try:
        row = way(); s = size(row["fileUrl"]); print("WAY", name, s, f"{time.time() - t:.0f}s", flush=True)
        if s and int(s.split(",")[2]) >= 720: got = row["fileUrl"]; break
    except Exception as e: note.append([name, str(e)[:900]]); print("WAY", name, "failed", flush=True)
if got:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "3095", "-t", "160", "-i", got, "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-c:a", "aac", "-b:a", "192k", str(out / "part.mp4")], check=True)
    print("PART", size(str(out / "part.mp4")), (out / "part.mp4").stat().st_size, flush=True)
(out / "note.txt").write_text(json.dumps(note))
