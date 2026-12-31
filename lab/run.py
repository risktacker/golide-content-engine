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
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", "lab/in/two.mp4", "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], check=True, capture_output=True).stdout
audio = np.frombuffer(raw, dtype=np.float32).copy(); m = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
say = "So, first of all, thank you. I said yes, and then we started. What was it? Okay, let's go."
got = {}
for name, how in {"now": dict(initial_prompt="Tiwonge-raw-2-minutes. "), "hot": dict(hotwords=say), "title+hot": dict(initial_prompt="Tiwonge-raw-2-minutes. " + say, hotwords=say), "previous": dict(initial_prompt=say, condition_on_previous_text=True)}.items():
    t = time.time(); segs, _ = m.transcribe(audio, word_timestamps=True, vad_filter=True, beam_size=5, language="en", **{"condition_on_previous_text": False, **how})
    got[name] = " ".join(s.text.strip() for s in segs); print("DONE", name, round(time.time() - t), "s", sum(got[name].count(c) for c in ",.?"), "stops", len(got[name].split()), "words", flush=True)
(out / "ways.json").write_text(json.dumps(got, indent=1))
