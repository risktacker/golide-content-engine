"""GoClip "Edit like a pro" (owner 2026-12-22): Claude Code edits one clip in Remotion with the repos as published.

fetch   the clean clip and its words out of storage, for the edit job (which holds no storage or Studio keys)
check   the finished edit is a real, whole video; a contact sheet of stills is made to approve
deliver the edit and its cover into storage beside the clip; the clip itself is never replaced here
cover   the cover of an edit already in storage, made again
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
    faces = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(video))
    best, score = None, -1.0
    for k in range(10):
        cap.set(cv2.CAP_PROP_POS_MSEC, 700 + k * 200)
        ok, frame = cap.read()
        if not ok:
            break
        grey = cv2.cvtColor(cv2.resize(frame, (540, 960), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(grey, cv2.CV_64F).var())
        now = sharp + (1e6 if len(faces.detectMultiScale(grey, 1.1, 5, minSize=(110, 110))) else 0.0)
        if now > score:
            best, score = frame, now
    cap.release()
    if best is None:
        raise RuntimeError("the edit has no readable opening for its cover")
    h, w = best.shape[:2]
    cv2.imwrite(str(out), cv2.resize(best, (540, round(540 * h / w)), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out


def _store():
    from ..storage.r2 import r2_store_from_environment
    store = r2_store_from_environment()
    if store is None:
        raise SystemExit("R2 is not configured")
    return store


def report(job: str, n: int, status: str, note: str = "", size: int = 0) -> None:
    import os
    from ..studio_bridge import StudioBridge
    bridge = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))
    code, body = bridge._request("POST", "/api/engine/goclip/pro",
                                 {"job_id": job, "n": n, "status": status, "note": note[:300], "bytes": size})
    if code >= 400:
        raise RuntimeError(f"Studio did not take the edit's status ({code}): {body[:200]!r}")


def main() -> None:
    if sys.argv[1] == "report":            # report <job> <n> <status> <note>
        report(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else "")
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
    edit, sheet = folder / "final.mp4", folder / "sheet.jpg"
    if mode == "check":
        info = probe(edit)
        found = problems(info, probe(folder / "clip.mp4"), read_frames(edit, info["duration"], sheet))
        print(json.dumps({"goclip_edit": f"{job}/{n}", **info, "problems": found}), flush=True)
        data = base64.b64encode(sheet.read_bytes()).decode()   # the sheet in the log, like the hook stills
        for i in range(0, len(data), 4000):
            print("EDITSHEET:" + data[i:i + 4000], flush=True)
        if found:
            raise SystemExit("the edit is not good enough to keep: " + "; ".join(found))
    elif mode == "deliver":
        store = _store()
        front = cover(edit, folder / "cover.jpg")
        for path, key, kind in ((edit, base + "-pro.mp4", "video/mp4"), (front, base + "-pro.jpg", "image/jpeg")):
            subprocess.run(["curl", "-sSf", "--retry", "3", "-X", "PUT", "-H", f"Content-Type: {kind}",
                            "--data-binary", f"@{path}", store._presign("PUT", key, 900)], check=True)
        report(job, n, "done", sys.argv[5] if len(sys.argv) > 5 else "", edit.stat().st_size + front.stat().st_size)
        print(json.dumps({"goclip_edit": f"{job}/{n}", "saved": base + "-pro.mp4"}), flush=True)


if __name__ == "__main__":
    main()
