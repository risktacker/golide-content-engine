# the finished clip, its sounds and its project, out of our storage, locked
import subprocess, sys
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip.pro_edit import _store
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); st = _store()
for f in ("goclip-01-pro.mp4", "goclip-01-src.mp4", "goclip-01-project.tgz", "goclip-01-caps.json", "goclip-02-pro.mp4", "goclip-02-project.tgz"):
    r = subprocess.run(["curl", "-sSfL", "-o", str(out / f), st._presign("GET", f"temp/goclip/917fe379-398/{f}", 900)], capture_output=True); print(f, r.returncode, flush=True)
