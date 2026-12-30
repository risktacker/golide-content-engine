import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "src")
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True)
from golide_engine.goclip.pro_edit import _store
from golide_engine.goclip import listener, talkers
st = _store(); src = Path("lab/source.mp4")
r = subprocess.run(["curl", "-sSfL", "-o", str(src), st._presign("GET", "temp/goclip/cache/917fe379-398/source.mp4", 3600)], capture_output=True, text=True)
print("SOURCE", r.returncode, r.stderr[:100].split("http")[0], src.stat().st_size if src.exists() else 0, flush=True)
for n, (a, long) in enumerate(((3106, 45), (3155, 45)), 1):
    t = time.time(); seg = out / f"seg{n}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a), "-t", str(long), "-i", str(src), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", str(seg)], check=True)
    looks = listener.find(src, a, long, out / f"looks{n}")
    print("LOOKS", n, [(round(m["from"], 1), round(m["seconds"], 1), [round(v) for v in m["face"]]) for m in looks], f"{time.time() - t:.0f}s", flush=True)
    print("FRAMES", n, json.dumps(talkers.frame(seg, out / f"cards{n}.mp4", src, a)), f"{time.time() - t:.0f}s", flush=True)
