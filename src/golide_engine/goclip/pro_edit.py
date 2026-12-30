"""GoClip "Edit like a pro" (owner 2026-12-22): Claude Code edits one clip in Remotion with the repos as published.

fetch   the clean clip and its words out of storage, for the edit job (which holds no storage or Studio keys)
check   the finished edit is a real, whole video; a contact sheet of stills is made to approve
deliver the edit and its cover into storage beside the clip; the clip itself is never replaced here
cover   the cover of an edit already in storage, made again
fetch also brings the edit's own project back when it is a fix (the workflow's "fix" mode changes only what was asked)
brand   the branded copy of an edit already in storage (every new edit gets one at delivery)
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path


def probe(path: Path) -> dict:
    raw = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    data = json.loads(raw)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    return {"width": video.get("width"), "height": video.get("height"), "duration": float(data["format"]["duration"]),
            "sound": any(s["codec_type"] == "audio" for s in data["streams"])}


def problems(edit: dict, clip: dict, blank_at: list[float]) -> list[str]:
    out = []
    if (edit["width"], edit["height"]) != (1080, 1920):
        out.append(f"size is {edit['width']}x{edit['height']}, not 1080x1920")
    if abs(edit["duration"] - clip["duration"]) > 0.5:
        out.append(f"length is {edit['duration']:.1f} s, the clip is {clip['duration']:.1f} s")
    if clip["sound"] and not edit["sound"]:
        out.append("the sound is missing")
    if blank_at:
        out.append("empty picture at " + ", ".join(f"{t:.1f}s" for t in blank_at[:8]))
    return out


def read_frames(video: Path, length: float, sheet: Path, every: float = 2.0) -> list[float]:
    """Contact sheet of a still every 2 s; returns the times where the picture is one flat tone."""
    import cv2
    import numpy as np
    cap = cv2.VideoCapture(str(video))
    tiles, blank, t = [], [], 0.5
    while t < length - 0.1:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        if float(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).std()) < 6:
            blank.append(t)
        tile = cv2.resize(frame, (270, 480), interpolation=cv2.INTER_AREA)
        cv2.putText(tile, f"{t:.1f}s", (8, 470), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4)
        cv2.putText(tile, f"{t:.1f}s", (8, 470), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        tiles.append(tile)
        t += every
    cap.release()
    if not tiles:
        raise RuntimeError("the edit has no readable frames")
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 6)
    cv2.imwrite(str(sheet), np.vstack([np.hstack(tiles[i:i + 6]) for i in range(0, len(tiles), 6)]),
                [cv2.IMWRITE_JPEG_QUALITY, 82])
    return blank


def cover(video: Path, out: Path) -> Path:
    """The clip's cover: ONE real frame from its opening (the hook on, the face in it, the sharpest), like every other
    clip's (owner 2026-12-22: the cover was the grid of check stills)."""
    import cv2
    from .clip import FACE_MODEL
    finder = cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (540, 960), 0.6, 0.3, 50)
    cap = cv2.VideoCapture(str(video))
    best, score = None, -1.0
    for k in range(10):
        cap.set(cv2.CAP_PROP_POS_MSEC, 700 + k * 200)
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (540, 960), interpolation=cv2.INTER_AREA)
        sharp = float(cv2.Laplacian(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())
        now = sharp + (1e6 if finder.detect(small)[1] is not None else 0.0)
        if now > score:
            best, score = frame, now
    cap.release()
    if best is None:
        raise RuntimeError("the edit has no readable opening for its cover")
    h, w = best.shape[:2]
    cv2.imwrite(str(out), cv2.resize(best, (540, round(540 * h / w)), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out


ROOT = Path(__file__).resolve().parents[3]
BRAND_TOP = 1432                 # under the captions, above the phone's own buttons (nothing of ours goes below 1500)
BRAND_TIMES = (3.6, 3.4, 2.6)    # in once the hook has gone, for 3.4 s, and again for the last 2.6 s


KIT = {"name": "GOLIDE", "lead": "Edited by", "color": "#E8BC54"}      # used when Studio's brand kit is empty


def brand_tag(out: Path, kit: dict | None = None, logo: Path | None = None) -> Path:
    """The tag (owner 2026-12-23, branding on/off): the brand kit's logo and "Edited by GOLIDE" on a dark pill. Shown
    twice and gone, never a logo sitting on the picture for the whole clip."""
    from PIL import Image, ImageDraw, ImageFont
    kit = {**KIT, **(kit or {})}
    if not kit["name"].strip():
        raise ValueError("no name in the brand kit yet")       # a customer who set none: the edit goes out without a tag
    gold = tuple(int(kit["color"][i:i + 2], 16) for i in (1, 3, 5))
    own = logo is None and kit["name"].strip().upper() == "GOLIDE"
    mark = Image.open(logo if logo else ROOT / "assets/brand/golide-symbol.png").convert("RGBA") if logo or own else None
    side = 0                                    # another brand without a logo gets its name alone, never our mark
    if mark is not None:
        mark = mark.crop(mark.getbbox() or (0, 0, *mark.size))
        scale = min(44 / mark.height, 120 / mark.width)
        mark = mark.resize((max(1, round(mark.width * scale)), max(1, round(mark.height * scale))), Image.LANCZOS)
        side = mark.width + 14
    light = ImageFont.truetype(str(ROOT / "assets/fonts/Poppins-Regular.ttf"), 28)
    bold = ImageFont.truetype(str(ROOT / "assets/fonts/Poppins-SemiBold.ttf"), 28)
    a, b = (kit["lead"].strip() + " ") if kit["lead"].strip() else "", kit["name"].strip()
    wide = round(light.getlength(a) + bold.getlength(b))
    left = 20 if mark is not None else 28
    w, h, s = left + side + wide + 28, 64, 4
    pill = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((2 * s, 2 * s, (w - 2) * s, (h - 2) * s), radius=(h // 2 - 2) * s,
                                           fill=(14, 14, 16, 235), outline=(*gold, 255), width=2 * s)
    tag = pill.resize((w, h), Image.LANCZOS)
    if mark is not None:
        tag.alpha_composite(mark, (left, (h - mark.height) // 2))
    d = ImageDraw.Draw(tag)
    d.text((left + side, h // 2), a, font=light, fill=(236, 236, 238, 255), anchor="lm")
    d.text((left + side + light.getlength(a), h // 2), b, font=bold, fill=(*gold, 255), anchor="lm")
    tag.save(out)
    return out


FREE_TAG = {"name": "GoClip", "lead": "Made with", "color": "#E8BC54"}      # on the free plan's clips


def brand(video: Path, out: Path, kit: dict | None = None, logo: Path | None = None) -> Path:
    """The edit with the tag on it; the picture under it, the sound and the length stay as they are."""
    length = probe(video)["duration"]
    first, hold, last = BRAND_TIMES
    shows = [(first, hold)] if length > first + hold + last + 2 else []
    shows.append((max(0.0, length - last), last + 1))
    tag = brand_tag(out.with_suffix(".tag.png"), kit, logo)
    chain, prev = [], "0:v"
    for i, (at, long) in enumerate(shows):
        gone = "" if at + long > length else f",fade=out:st={at + long - 0.3:.2f}:d=0.3:alpha=1"
        chain.append(f"[{i + 1}:v]format=rgba,fade=in:st={at:.2f}:d=0.3:alpha=1{gone}[t{i}]")
        chain.append(f"[{prev}][t{i}]overlay=(W-w)/2:{BRAND_TOP}:enable='between(t,{at:.2f},{at + long:.2f})'[v{i}]")
        prev = f"v{i}"
    inputs = [x for _ in shows for x in ("-loop", "1", "-framerate", "30", "-t", f"{length:.3f}", "-i", str(tag))]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), *inputs, "-filter_complex", ";".join(chain),
                    "-map", f"[{prev}]", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", "-t", f"{length:.3f}", str(out)], check=True)
    return out


def _put(store, path: Path, key: str, kind: str) -> None:
    subprocess.run(["curl", "-sSf", "--retry", "3", "-X", "PUT", "-H", f"Content-Type: {kind}",
                    "--data-binary", f"@{path}", store._presign("PUT", key, 900)], check=True)


def _store():
    from ..storage.r2 import r2_store_from_environment
    store = r2_store_from_environment()
    if store is None:
        raise SystemExit("R2 is not configured")
    return store


def _bridge():
    import os
    from ..studio_bridge import StudioBridge
    return StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))


def is_fix() -> bool:
    import os
    return os.getenv("MODE") == "fix"


def brand_kit(folder: Path, job: str = "") -> tuple[dict, Path | None]:
    """The brand kit of whoever owns this job, with its logo when one was uploaded."""
    code, body = _bridge()._request("GET", f"/api/engine/goclip/kit?id={job}")
    if code >= 400:
        raise RuntimeError(f"Studio did not give the brand kit ({code})")
    data = json.loads(body)
    kit, logo = data["kit"], None
    if kit.get("logo"):
        logo = folder / "kit-logo.png"
        subprocess.run(["curl", "-sSfL", "-o", str(logo), _store()._presign("GET", data["logo_key"], 900)], check=True)
    return kit, logo


def clip_font(job: str, n: int) -> str:
    """The caption font Studio gave this clip: the two in turn, in the order of the page (owner 2026-12-27, 29)."""
    code, body = _bridge()._request("GET", f"/api/engine/goclip/kit?id={job}&n={n}")
    if code >= 400:
        raise RuntimeError(f"Studio did not say the clip's caption font ({code})")
    return json.loads(body).get("caption_font") or ""


def shots(folder: Path) -> list[dict]:
    """The blocks of the edit as the editor reported them, so one can be picked and removed."""
    try:
        found = json.loads((folder / "report.json").read_text(encoding="utf-8")).get("shots") or []
        return [{"at": s.get("at"), "what": str(s.get("what", ""))[:120]} for s in found if isinstance(s, dict)][:60]
    except (OSError, ValueError, AttributeError):
        return []


def report(job: str, n: int, status: str, note: str = "", size: int = 0, branded: bool = False, **more) -> None:
    bridge = _bridge()
    code, body = bridge._request("POST", "/api/engine/goclip/pro",
                                 {"job_id": job, "n": n, "status": status, "note": note[:300], "bytes": size,
                                  "branded": 1 if branded else 0, "fix": 1 if is_fix() else 0, **more})
    if code >= 400:
        raise RuntimeError(f"Studio did not take the edit's status ({code}): {body[:200]!r}")


def main() -> None:
    if sys.argv[1] == "report":            # report <job> <n> <status> <note>
        report(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else "")
        return
    if sys.argv[1] == "lines":             # lines <workspace>: the captions' lines, timed on his voice; the engine draws them after the edit
        from .caption_layer import lines_of
        ws = Path(sys.argv[2])
        told = json.loads((ws / "clip.json").read_text(encoding="utf-8"))
        (ws / "captions.json").write_text(json.dumps(lines_of(ws / "public/clip.mp4", told["words"], told["duration"]), ensure_ascii=False), encoding="utf-8")
        return
    mode, job, n, folder = sys.argv[1], sys.argv[2], int(sys.argv[3]), Path(sys.argv[4])
    base = f"temp/goclip/{job}/goclip-{n:02d}"
    if mode == "fetch":
        folder.mkdir(parents=True, exist_ok=True)
        store = _store()
        for key, name in ((base + "-src.mp4", "clip.mp4"), (base + "-edit.json", "clip.json")):
            got = subprocess.run(["curl", "-sSfL", "-o", str(folder / name), store._presign("GET", key, 900)])
            if got.returncode:
                raise SystemExit(f"clip {n} of job {job} has no clean copy; it was cut before 22 December 2026 or its "
                                 "72 hours are over: run the link again in GoClip")
        if is_fix():
            got = subprocess.run(["curl", "-sSfL", "-o", str(folder / "project.tgz"), store._presign("GET", base + "-project.tgz", 900)])
            if got.returncode:
                raise SystemExit(f"the project of clip {n}'s edit is not in storage any more: edit the clip again")
            # an edit made with its captions as a layer has this file; an older one drew them itself and keeps them
            if subprocess.run(["curl", "-sSfL", "-o", str(folder / "caps.json"), store._presign("GET", base + "-caps.json", 900)], capture_output=True).returncode:
                (folder / "caps.json").unlink(missing_ok=True)
        kit, _ = brand_kit(folder, job)          # the caption colour and look of the brand kit go to the editor
        sheet = json.loads((folder / "clip.json").read_text(encoding="utf-8"))
        sheet["style"] = {"caption_color": kit.get("caption_color") or "", "caption_look": kit.get("caption_look") or "",
                          **({} if is_fix() else {"caption_font": clip_font(job, n)})}      # a change keeps the font its edit has
        if (folder / "caps.json").exists():      # the style the clip has now stays
            now = json.loads((folder / "caps.json").read_text(encoding="utf-8")).get("style") or {}
            sheet["style"] = {"caption_color": now.get("colour") or "", "caption_look": now.get("variant") or "", "caption_font": now.get("look") or "block"}
        if sheet.get("cards") and not is_fix():
            got = subprocess.run(["curl", "-sSfL", "-o", str(folder / "cards.mp4"), store._presign("GET", base + "-cards.mp4", 900)])
            if got.returncode:
                sheet.pop("cards"); (folder / "cards.mp4").unlink(missing_ok=True)
        (folder / "clip.json").write_text(json.dumps(sheet, ensure_ascii=False), encoding="utf-8")
        return
    if mode == "captions":                   # another caption style on a finished edit: only the finished files change
        store, edit, info = _store(), folder / "final.mp4", probe(folder / "final.mp4")
        found = problems(info, probe(folder / "base.mp4"), [])
        if found:
            raise SystemExit("the captions could not be laid over the edit: " + "; ".join(found))
        front = cover(edit, folder / "cover.jpg")
        files, branded = [(edit, base + "-pro.mp4", "video/mp4"), (front, base + "-pro.jpg", "image/jpeg"), (folder / "caps.json", base + "-caps.json", "application/json")], False
        try:
            files.insert(0, (brand(edit, folder / "brand.mp4", *brand_kit(folder, job)), base + "-pro-brand.mp4", "video/mp4")); branded = True
        except Exception as error:  # noqa: BLE001 - a clip without a tag has no branded copy to change
            print(f"::warning::no branded copy: {error}", flush=True)
        for path, key, kind in files:
            _put(store, path, key, kind)
        report(job, n, "captions", "", sum(path.stat().st_size for path, _, _ in files), branded, captions=json.loads((folder / "caps.json").read_text(encoding="utf-8"))["style"])
        return
    if mode == "cover":
        folder.mkdir(parents=True, exist_ok=True)
        store = _store()
        subprocess.run(["curl", "-sSfL", "-o", str(folder / "final.mp4"), store._presign("GET", base + "-pro.mp4", 900)], check=True)
        front = cover(folder / "final.mp4", folder / "cover.jpg")
        subprocess.run(["curl", "-sSf", "--retry", "3", "-X", "PUT", "-H", "Content-Type: image/jpeg", "--data-binary",
                        f"@{front}", store._presign("PUT", base + "-pro.jpg", 900)], check=True)
        print("COVER:" + base64.b64encode(front.read_bytes()).decode(), flush=True)
        return
    if mode == "brand":
        folder.mkdir(parents=True, exist_ok=True)
        store = _store()
        subprocess.run(["curl", "-sSfL", "-o", str(folder / "final.mp4"), store._presign("GET", base + "-pro.mp4", 900)], check=True)
        out = brand(folder / "final.mp4", folder / "brand.mp4", *brand_kit(folder, job))
        import os
        for at in () if os.getenv("GOCLIP_TASK_TOKEN") else (4.8, 5.8, probe(out)["duration"] - 1.0):   # three real frames in the log
            still = folder / "still.jpg"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(out), "-frames:v", "1",
                            "-vf", "scale=720:-2", "-q:v", "4", str(still)], check=True)
            data = base64.b64encode(still.read_bytes()).decode()
            for i in range(0, len(data), 4000):
                print(f"BRANDSTILL{at:.0f}:" + data[i:i + 4000], flush=True)
        _put(store, out, base + "-pro-brand.mp4", "video/mp4")
        report(job, n, "branded", "", out.stat().st_size, True)
        return
    edit, sheet = folder / "final.mp4", folder / "sheet.jpg"
    if mode == "check":
        info = probe(edit)
        found = problems(info, probe(folder / "clip.mp4"), read_frames(edit, info["duration"], sheet))
        print(json.dumps({"goclip_edit": f"{job}/{n}", **info, "problems": found}), flush=True)
        import os
        # a customer's pictures never go into our logs
        data = "" if os.getenv("GOCLIP_TASK_TOKEN") else base64.b64encode(sheet.read_bytes()).decode()   # the sheet in the log, like the hook stills
        for i in range(0, len(data), 4000):
            print("EDITSHEET:" + data[i:i + 4000], flush=True)
        if found:
            raise SystemExit("the edit is not good enough to keep: " + "; ".join(found))
    elif mode == "deliver":
        store = _store()
        front = cover(edit, folder / "cover.jpg")
        files = [(edit, base + "-pro.mp4", "video/mp4"), (front, base + "-pro.jpg", "image/jpeg")]
        project, branded = folder / "project.tgz", False
        if project.exists():
            files.append((project, base + "-project.tgz", "application/gzip"))
        style = None
        found = next((d for d in (folder, folder / "work") if (d / "caps.json").exists() and (d / "base.mp4").exists()), None)
        if found:                            # the edit without captions and its caption layer: style and colour can be changed on the clip
            files += [(found / "base.mp4", base + "-base.mp4", "video/mp4"), (found / "caps.json", base + "-caps.json", "application/json")]
            style = json.loads((found / "caps.json").read_text(encoding="utf-8")).get("style")
        try:                                 # the tag never costs a finished edit: without it the edit is still delivered
            files.append((brand(edit, folder / "brand.mp4", *brand_kit(folder, job)), base + "-pro-brand.mp4", "video/mp4"))
            branded = True
        except Exception as error:
            print(f"::warning::the branded copy could not be made: {error}", flush=True)
        if is_fix():                         # the version before the fix is kept, so Undo can bring it back
            for path, key, kind in files:
                stem, dot, end = key.rpartition(".")
                was = folder / "was"
                if subprocess.run(["curl", "-sSfL", "-o", str(was), store._presign("GET", key, 900)]).returncode == 0:
                    _put(store, was, f"{stem}-old.{end}", kind)
        for path, key, kind in files:
            _put(store, path, key, kind)
        report(job, n, "done", sys.argv[5] if len(sys.argv) > 5 else "",
               sum(path.stat().st_size for path, _, _ in files), branded, shots=shots(folder), project=project.exists(), **({"captions": style} if style else {}))
        print(json.dumps({"goclip_edit": f"{job}/{n}", "saved": base + "-pro.mp4"}), flush=True)


if __name__ == "__main__":
    main()
