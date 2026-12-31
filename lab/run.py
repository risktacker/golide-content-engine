# The finished edits, taken out of our private storage; they leave this machine locked only
import subprocess, sys
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip.pro_edit import _store
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); st = _store()
for n in (1, 2):
    f = out / f"pro{n}.mp4"; ok = subprocess.run(["curl", "-sSfL", "-o", str(f), st._presign("GET", f"temp/goclip/3c8a49e8-96d/goclip-0{n}-pro.mp4", 900)]).returncode == 0
    print("GOT", n, ok, f.stat().st_size if f.exists() else 0, flush=True)
