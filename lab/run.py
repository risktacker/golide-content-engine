# David's two clips, cut from what we have and repaired, put under their own job in our private storage for the editor
import subprocess, sys
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip.pro_edit import _put, _store
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); st = _store()
get = subprocess.run(["curl", "-sSf", "-o", "in.pem", st._presign("GET", "temp/goclip/lab/in.pem", 600)], check=True)
subprocess.run("openssl pkeyutl -decrypt -inkey in.pem -in lab/in/k.enc -out k2 && cat lab/in/part.* | openssl enc -d -aes-256-cbc -pbkdf2 -pass file:k2 | tar xf - -C lab/in && rm -f k2 in.pem", shell=True, check=True)
kinds = {".mp4": "video/mp4", ".jpg": "image/jpeg", ".json": "application/json"}
for f in sorted(Path("lab/in").glob("goclip-0*")):
    _put(st, f, f"temp/goclip/917fe379-398/{f.name}", kinds[f.suffix]); print("PUT", f.name, f.stat().st_size, flush=True)
