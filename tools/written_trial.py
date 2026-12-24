"""TRIAL: the first minute of a saved video with its pictures written from the repos (owner 2026-12-22). Uses the saved
voice, storyboard and mouth; nothing is published and the saved video is not changed. usage: written_trial.py <id> <seconds, 0 = the whole video> <out folder>"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from golide_engine.edit import scene_writer, shotkit
from golide_engine.edit.pipeline import live_switch
from golide_engine.edit.render import render
from golide_engine.vector.align import align_lines


def recapture(edit: dict, folder: Path) -> None:
    """The saved page pictures taken again with today's capture (pop-ups hidden); one that cannot open stays as it was."""
    from PIL import Image
    from playwright.sync_api import sync_playwright

    from golide_engine.engine import source_capture as capture
    pages = {s["data"]["image"]: s["data"].get("url") for s in edit["scenes"] if s["type"] == "browser_shot" and s["data"].get("url")}
    fresh = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for k, (image, url) in enumerate(pages.items()):
            try:
                page = browser.new_page(viewport=dict(capture.VIEW))
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(2500)
                page.evaluate(capture.DISMISS)
                page.wait_for_timeout(600)
                page.evaluate(capture.SETTLE)
                page.evaluate("window.scrollTo(0, 0)")
                if capture.broken_page(page.evaluate(capture.HEALTH)):
                    raise RuntimeError("broken page")
                with Image.open(image) as old:
                    size = old.size
                page.set_viewport_size({"width": capture.VIEW["width"], "height": size[1]})
                page.wait_for_timeout(800)
                page.evaluate(capture.HIDE)
                out = folder / f"page-{k}.png"
                page.screenshot(path=str(out))
                fresh[image] = str(out)
            except Exception as error:  # noqa: BLE001 - a trial: the old picture stays
                print(json.dumps({"status": "page_kept", "url": url, "why": str(error)[:160]}))
    print(json.dumps({"status": "pages_again", "pages": len(fresh), "of": len(pages)}))
    for s in edit["scenes"]:
        if s["type"] == "browser_shot" and s["data"].get("image") in fresh:
            s["data"]["image"] = fresh[s["data"]["image"]]


def ends_only(pid: str, out: Path) -> None:
    """TRIAL (owner 2026-12-24): only the first and the last picture of a saved video, opened and closed on its story."""
    work = Path("productions") / pid
    read = lambda name: json.loads((work / name).read_text(encoding="utf-8"))
    voice = next(p for n in ("narration-owner.wav", "narration.wav", "narration-ai.wav", "narration-ai.mp3") if (p := work / n).exists())
    words = read("timed-words-authoritative-v3.json")
    words = words if isinstance(words, list) else words["words"]
    saved = read("edit/edit-list.json")
    end = max(float(s["start"]) + float(s["duration"]) for s in saved["scenes"])
    lines = align_lines(read("scene-plan.json"), words, end)
    stops = [float(x.end) for x in lines if str(x.text).rstrip(" \"')").endswith((".", "!", "?"))]
    first = next(t for t in stops if t >= 5.0)
    last = [t for t in stops if t <= end - 5.0][-1]
    edit = {"format": "long", "story_ends": True, "look_scheme": saved.get("look_scheme", "sky"), "scenes": [
        {"type": "steps", "start": 0.0, "duration": round(first, 3), "data": {}},
        {"type": "steps", "start": round(last, 3), "duration": round(end - last, 3), "data": {}}]}
    todo = scene_writer.beats(edit, lines, words)
    payload = {"title": str(saved.get("title") or pid), "format": "long", "size": scene_writer.SIZE["long"],
               "content_box": scene_writer.CONTENT["long"], "fps": scene_writer.FPS, "look": edit["look_scheme"], "beats": todo,
               "story": " ".join(str(w.get("word", w.get("text", ""))) for w in words)}
    folder = out / "ends"
    folder.mkdir(parents=True, exist_ok=True)
    mp3 = folder / "voice.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), "-ac", "1", "-b:a", "96k", str(mp3)], check=True)
    clips = scene_writer.write(pid + "-ends", payload, mp3, folder)
    (folder / "list.txt").write_text("".join(f"file '{clips[b['id']]}'\n" for b in todo), encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(folder / "list.txt"), "-c", "copy",
                    str(out / "trial.mp4")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out / "trial.mp4"), "-vf", "fps=1,scale=640:-2,tile=3x8",
                    "-frames:v", "1", "-q:v", "3", str(out / "sheet.jpg")], check=True)
    (out / "layout-report.json").write_text(json.dumps([{k: b[k] for k in ("id", "seconds", "said")} for b in todo], indent=1),
                                            encoding="utf-8")


def main(pid: str, seconds: float, out: Path) -> None:
    work = Path("productions") / pid
    read = lambda name: json.loads((work / name).read_text(encoding="utf-8"))
    voice = next(p for n in ("narration-owner.wav", "narration.wav", "narration-ai.wav", "narration-ai.mp3") if (p := work / n).exists())
    length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(voice)],
                                  capture_output=True, text=True, check=True).stdout)
    words = read("timed-words-authoritative-v3.json")
    words = words if isinstance(words, list) else words["words"]
    cues = read("edit/mouth-cues-v3.json")
    edit = read("edit/edit-list.json")
    if any((s.get("data") or {}).get("written") for s in edit["scenes"]):
        raise SystemExit("the saved storyboard already holds written scenes")
    # a video finished the old way holds word-swapped shots: those beats are written too
    for s in edit["scenes"]:
        if s["type"] == "recipe_clip" and (s.get("data") or {}).get("shotcraft") not in (None, "crash-zoom-punch") and not s.get("_recap"):
            s["type"], s["data"] = "steps", {}
    folder = out / "edit"
    folder.mkdir(parents=True, exist_ok=True)
    title = str(edit.get("title") or pid)
    made = scene_writer.make(edit, align_lines(read("scene-plan.json"), words, length), words, voice, folder, title, pid, cues, until=seconds or None)
    recapture(edit, folder)
    end = float(edit["duration"])
    cut = folder / "voice.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), "-t", f"{end:.3f}", str(cut)], check=True)
    kit = read("edit/kit.json").get("kit", "royal") if (work / "edit/kit.json").exists() else "royal"
    edit["live_studio"] = live_switch({}, json.loads(Path("config/edit-engine.json").read_text(encoding="utf-8")))
    edit["production_id"] = f"{pid}-trial"
    render(edit, folder, cut, out / "trial.mp4", kit, read("music.json") if (work / "music.json").exists() else None)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out / "trial.mp4"), "-vf", "fps=1,scale=480:-2,tile=6x11",
                    "-frames:v", "1", "-q:v", "4", str(out / "sheet.jpg")], check=True)
    shutil.copy(folder / "layout-report.json", out / "layout-report.json")
    print(json.dumps({"status": "trial", "scenes": made, "seconds": end, "goli_share": round(shotkit.goli_share(edit), 3)}))


if __name__ == "__main__":
    if sys.argv[2] == "ends":
        ends_only(sys.argv[1], Path(sys.argv[3]).resolve())
    else:
        main(sys.argv[1], float(sys.argv[2]), Path(sys.argv[3]).resolve())
