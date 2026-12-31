# Why the words lose their commas after half a minute: the same 2 minutes read three ways
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "src")
import numpy as np
from faster_whisper import WhisperModel
from golide_engine.goclip.pro_edit import _store
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); st = _store()
subprocess.run(["curl", "-sSf", "-o", "in.pem", st._presign("GET", "temp/goclip/lab/in.pem", 600)], check=True)
subprocess.run("openssl pkeyutl -decrypt -inkey in.pem -in lab/in/k.enc -out k2 && cat lab/in/part.* | openssl enc -d -aes-256-cbc -pbkdf2 -pass file:k2 | tar xf - -C lab/in && rm -f k2 in.pem", shell=True, check=True)
from golide_engine.goclip import clip as C
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "lab/in/two.mp4", "-f", "lavfi", "-t", "35", "-i", "anoisesrc=a=0.004:r=44100", "-filter_complex", "[0:a]aresample=44100,aformat=channel_layouts=mono[a];[1:a]aformat=channel_layouts=mono[b];[a][b]concat=n=2:v=0:a=1[o]", "-map", "[o]", "quiet.wav"], check=True)
got = {}
for name, src, title in (("file name", "lab/in/two.mp4", "Tiwonge-raw-2-minutes.MP4"), ("title, then 35 quiet seconds", "quiet.wav", "Tiwonge Mbale-Zyambo on The Talent Plug Podcast with Francis Mulumba")):
    t = time.time(); w = C.transcribe(Path(src), Path("."), title=title); got[name] = " ".join(x.text for x in w); print("DONE", name, round(time.time() - t), "s", len(w), "words, last at", round(w[-1].end, 1), flush=True)
(out / "ways.json").write_text(json.dumps(got, indent=1))
