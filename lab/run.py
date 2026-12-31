# The words of one short, with their times
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip.pro_edit import _store
from golide_engine.goclip import clip as C
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); st = _store()
subprocess.run(["curl", "-sSf", "-o", "in.pem", st._presign("GET", "temp/goclip/lab/in.pem", 600)], check=True)
subprocess.run("openssl pkeyutl -decrypt -inkey in.pem -in lab/in/k.enc -out k2 && cat lab/in/part.* | openssl enc -d -aes-256-cbc -pbkdf2 -pass file:k2 | tar xf - -C lab/in && rm -f k2 in.pem", shell=True, check=True)
w = C.transcribe(Path("lab/in/mic.flac"), Path("."), title="How to divide your salary in Kenyan shillings: earn, save, invest, spend")
(out / "words.json").write_text(json.dumps([[x.text, round(x.start, 2), round(x.end, 2)] for x in w]))
print("DONE", len(w), "words")
