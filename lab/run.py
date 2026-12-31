# Her two clips: joined, repaired, lit, framed, with who talks where, put under their own job in our private storage for the editor
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip import clip as C, talkers as T
from golide_engine.goclip.pro_edit import _put, _store
JOB = "3c8a49e8-96d"
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); clips = Path("clips"); st = _store()
subprocess.run(["curl", "-sSf", "-o", "in.pem", st._presign("GET", "temp/goclip/lab/in.pem", 600)], check=True)
subprocess.run("openssl pkeyutl -decrypt -inkey in.pem -in lab/in/k.enc -out k2 && cat lab/in/part.* | openssl enc -d -aes-256-cbc -pbkdf2 -pass file:k2 | tar xf - -C lab/in && rm -f k2 in.pem", shell=True, check=True)
speech = json.loads(Path("lab/in/speech.json").read_text()); plan = json.loads(Path("lab/in/plan.json").read_text())
for n in (1, 2):
    t0 = time.time(); p = plan[str(n)]; src = f"lab/in/part{n}.mkv"; joined = Path(f"joined{n}.mp4")
    f = "".join(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st={b-a-0.02:.3f}:d=0.02[a{i}];" for i, (a, b) in enumerate(p["keep"]))
    f += "".join(f"[v{i}][a{i}]" for i in range(len(p["keep"]))) + f"concat=n={len(p['keep'])}:v=1:a=1[v][a]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-filter_complex", f, "-map", "[v]", "-map", "[a]", "-r", "25", "-c:v", "libx264", "-crf", "10", "-c:a", "aac", "-b:a", "192k", str(joined)], check=True)
    words, at = [], 0.0
    for a, b in p["keep"]:
        words += [C.Word(max(at, at + s - a), min(at + b - a, at + e - a), p["say"].get(w, w)) for s, e, w in speech[str(n)] if a <= (s + e) / 2 < b]; at += b - a
    info = C.probe(joined); m = C.Moment(0, min(at, info["duration"]), 90, p["title"], "", "")
    video, thumb = C.render_clip(joined, info, m, words, clips, n, [], [], "", keep=True)
    seg = clips / f"seg{n}.mp4"; wide = C.wide_path(video); cam = C.shared_screen(seg, wide, T.read(seg))
    sheet = clips / f"goclip-0{n}-edit.json"
    job = {"source_url": "https://www.youtube.com/watch?v=AVuwFPf_wD4", "creator": "The Talent Plug Podcast", "rules": "{}"}
    data = {**C.edit_sheet(words, m, {"title": p["title"], "hook_text": p["hook"], "keywords": []}, job, {"title": "Tiwonge Mbale - Zyambo Discusses Customer Experience and L&D | Episode 9 | The Talent Plug Podcast"}), **({"camera": cam} if cam else {})}
    sheet.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8"); clean = C.clean_path(video)
    for path, kind in ((video, "video/mp4"), (clean, "video/mp4"), (thumb, "image/jpeg"), (sheet, "application/json"), *([(wide, "video/mp4")] if cam else [])):
        _put(st, path, f"temp/goclip/{JOB}/{path.name}", kind); print("PUT", path.name, path.stat().st_size, flush=True)
    (out / sheet.name).write_bytes(sheet.read_bytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wide if cam else clean), "-vf", "fps=1/5,scale=480:-1,tile=3x4", "-frames:v", "1", str(out / f"look{n}.jpg")], check=False)
    print("DONE", n, round(at, 2), "s in", round(time.time() - t0), "s", "camera", bool(cam), flush=True)
