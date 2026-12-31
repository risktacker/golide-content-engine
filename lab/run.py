# The second clip's words corrected, put back beside it
import subprocess, sys
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip.pro_edit import _put, _store
Path("lab/out").mkdir(parents=True, exist_ok=True); st = _store()
subprocess.run(["curl", "-sSf", "-o", "in.pem", st._presign("GET", "temp/goclip/lab/in.pem", 600)], check=True)
subprocess.run("openssl pkeyutl -decrypt -inkey in.pem -in lab/in/k.enc -out k2 && cat lab/in/part.* | openssl enc -d -aes-256-cbc -pbkdf2 -pass file:k2 | tar xf - -C lab/in && rm -f k2 in.pem", shell=True, check=True)
_put(st, Path("lab/in/goclip-02-edit.json"), "temp/goclip/3c8a49e8-96d/goclip-02-edit.json", "application/json"); print("PUT ok", flush=True)
