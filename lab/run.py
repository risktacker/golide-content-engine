import json, os, subprocess, sys, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0, "src")
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True)
tok = os.environ["APIFY_TOKEN"].strip(); URL = "https://www.youtube.com/watch?v=pN4EAXGAVtQ"
def req(method, path, body=None):
    r = urllib.request.Request("https://api.apify.com/v2" + path, data=json.dumps(body).encode() if body is not None else None, method=method, headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=120) as f: return json.loads(f.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code} {e.read().decode()[:600]}")
def size(u):
    p = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,codec_name", "-of", "csv=p=0", u], capture_output=True, text=True); return p.stdout.strip()
import golide_engine.apify_video as A
for a in (A.HOME_ACTOR, A.APIFY_ACTOR, A.BACKUP_ACTOR, A.MANY_SITES):
    try:
        b = req("GET", f"/acts/{a}/builds/default")["data"]; s = b.get("inputSchema") or json.dumps((b.get("actorDefinition") or {}).get("input") or {})
        props = json.loads(s).get("properties", {})
        print("SCHEMA", a, json.dumps({k: {q: v.get(q) for q in ("type", "enum", "default", "minimum", "maximum") if v.get(q) is not None} for k, v in props.items()})[:1800], flush=True)
    except Exception as e: print("SCHEMA", a, str(e)[:300], flush=True)
got = None
ways = [("home 1080p", lambda: A._home_run(req, URL, "1080p")), ("first", lambda: A._one_run(req, URL, "1080p")), ("backup 1080", lambda: A._backup_run(req, URL, "1080p")), ("backup 720", lambda: A._backup_run(req, URL, "720p"))]
for name, way in ways:
    try:
        row = way(); s = size(row["fileUrl"]); print("WAY", name, s, flush=True)
        if s and int(s.split(",")[2]) >= 720: got = row["fileUrl"]; break
        got = got or row["fileUrl"]
    except Exception as e: print("WAY", name, "failed", str(e)[:700], flush=True)
if got:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "3105", "-t", "135", "-i", got, "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-c:a", "aac", "-b:a", "160k", str(out / "part.mp4")], check=True)
    print("PART", size(str(out / "part.mp4")), (out / "part.mp4").stat().st_size, flush=True)
from golide_engine.goclip.pro_edit import _store
st = _store()
for n in (1, 2):
    for f in (f"goclip-0{n}.mp4", f"goclip-0{n}-clean.mp4", f"goclip-0{n}-pro.mp4", f"goclip-0{n}-edit.json"):
        r = subprocess.run(["curl", "-sSfL", "-o", str(out / f), st._presign("GET", f"temp/goclip/917fe379-398/{f}", 3600)], capture_output=True, text=True); print("FILE", f, r.returncode, r.stderr[:80], flush=True)
import numpy as np, time
from faster_whisper import WhisperModel
src = out / "part.mp4"
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], check=True, capture_output=True).stdout
audio = np.frombuffer(raw, np.float32).copy(); found = {}
for name, model, kw in (("small auto (today)", "small", dict(beam_size=1)), ("small en", "small", dict(beam_size=5, language="en")), ("turbo auto", "large-v3-turbo", dict(beam_size=5)), ("large en", "large-v3", dict(beam_size=5, language="en", condition_on_previous_text=False))):
    t = time.time(); m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=os.cpu_count()); seg, info = m.transcribe(audio, word_timestamps=True, vad_filter=True, **kw)
    ws = [[round(w.start, 2), round(w.end, 2), w.word.strip(), round(w.probability, 2)] for s in seg for w in s.words or []]; found[name] = ws
    print("SPEECH", name, info.language, round(info.language_probability, 2), sorted(info.all_language_probs or [], key=lambda x: -x[1])[:3], f"{time.time() - t:.0f}s", " ".join(w[2] for w in ws), "\n", flush=True); del m
(out / "speech.json").write_text(json.dumps(found))
