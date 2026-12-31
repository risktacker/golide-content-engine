# The words of the two parts, timed, read the way the engine reads them
import json, os, subprocess, sys, urllib.request
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip import clip as C
from golide_engine.goclip.pro_edit import _store
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); st = _store()
subprocess.run(["curl", "-sSf", "-o", "in.pem", st._presign("GET", "temp/goclip/lab/in.pem", 600)], check=True)
subprocess.run("openssl pkeyutl -decrypt -inkey in.pem -in lab/in/k.enc -out k2 && cat lab/in/part.* | openssl enc -d -aes-256-cbc -pbkdf2 -pass file:k2 | tar xf - -C lab/in && rm -f k2 in.pem", shell=True, check=True)
r = urllib.request.Request("https://api.apify.com/v2/users/me/usage/monthly", headers={"Authorization": "Bearer " + os.environ["APIFY_TOKEN"].strip()})
try: d = json.load(urllib.request.urlopen(r, timeout=60))["data"]; print("SPENT this month", d.get("totalUsageCreditsUsdAfterVolumeDiscount"), flush=True)
except Exception as e: print("SPENT unknown", str(e)[:100])
words = {n: [[round(w.start, 2), round(w.end, 2), w.text] for w in C.transcribe(Path(f"lab/in/part{n}.mkv"), Path("."), title="Tiwonge Mbale-Zyambo on The Talent Plug Podcast with Francis Mulumba")] for n in (1, 2)}
(out / "speech.json").write_text(json.dumps(words)); print("WORDS", {n: len(w) for n, w in words.items()})
