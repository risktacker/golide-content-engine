# The uncropped picture of clip 2, to judge how near we stand; it leaves this machine locked only
import subprocess, sys
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip.pro_edit import _store
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); st = _store()
subprocess.run(["curl", "-sSfL", "-o", "w.mp4", st._presign("GET", "temp/goclip/3c8a49e8-96d/goclip-02-wide.mp4", 900)], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", "w.mp4", "-frames:v", "1", str(out / "wide2.png")], check=True)
subprocess.run(["curl", "-sSfL", "-o", str(out / "pro2.mp4"), st._presign("GET", "temp/goclip/3c8a49e8-96d/goclip-02-pro.mp4", 900)], check=True); print("ok")
