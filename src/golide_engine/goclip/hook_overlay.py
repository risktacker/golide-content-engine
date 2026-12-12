"""The hook headline on clips already cut (owner 2026-12-10): stills to approve, or burned onto the finished clip.

python -m golide_engine.goclip.hook_overlay stills|apply '<json {"video_key": "hook text", ...}>' <work dir>

stills: two frames of each clip with its hook, joined into one contact sheet (hook-stills.jpg) for approval.
apply:  the hook drawn over the whole finished clip (sound copied), uploaded over the same key, new thumbnail,
        and the clip marked so the hook is never drawn twice.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from .clip import HOOK_FADE, HOOK_SHOW, HOOK_Y, OUT_W, hook_card


def _frames(video: Path, times: list[float]):
    import cv2

    cap = cv2.VideoCapture(str(video))
    out = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if ok:
            out.append(frame)
    cap.release()
    return out


def _with_hook(frame, text: str):
    from .clip import paste_top

    art = hook_card(text, frame.shape[1])
    f = frame.copy()
    if art is not None:
        paste_top(f, art)
    return f


def stills(items: list[tuple[Path, str]], out: Path) -> Path:
    import cv2
    import numpy as np

    tiles = []
    for video, text in items:
        for frame in _frames(video, [1.0, 8.0]):
            tile = cv2.resize(_with_hook(frame, text), (360, 640), interpolation=cv2.INTER_AREA)
            tiles.append(tile)
    if not tiles:
        raise RuntimeError("no frames read")
    cols = 4
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    rows = [np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]
    sheet = np.vstack(rows)
    cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return out


def burn(video: Path, text: str, out: Path) -> Path:
    import cv2

    art = hook_card(text, OUT_W)
    png = out.with_suffix(".png")
    cv2.imwrite(str(png), art[:, :, [0, 1, 2, 3]])
    # the PNG is one frame: loop it for the whole clip so the fade has a timeline
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-loop", "1", "-i", str(png),
                    "-filter_complex",
                    f"[1:v]format=rgba,fade=t=in:st=0:d=0.25:alpha=1,fade=t=out:st={HOOK_SHOW}:d={HOOK_FADE}:alpha=1[h];[0:v][h]overlay=0:{HOOK_Y}", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", "-movflags", "+faststart",
                    "-map_metadata", "-1", str(out)], check=True)
    return out


def main() -> None:
    import os
    from urllib.request import urlretrieve

    from ..storage.r2 import r2_store_from_environment
    from ..studio_bridge import StudioBridge

    mode, raw, work = sys.argv[1], sys.argv[2].strip(), Path(sys.argv[3])
    if raw.startswith("job:"):
        # the hooks are written by Studio for the job's clips that have none on the video yet
        bridge = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))
        status, body = bridge._request("POST", "/api/engine/goclip/hooks/write", {"job_id": raw[4:]})
        if status >= 400:
            raise SystemExit(f"Studio could not write the hooks ({status}): {body[:200]!r}")
        answer = json.loads(body)
        hooks = answer.get("hooks", {})
        print(json.dumps({"goclip_hooks": hooks, "rejected": answer.get("rejected", {})}), flush=True)
        if not hooks:
            print("no clip needs a hook")
            return
    else:
        hooks = json.loads(raw)
    work.mkdir(parents=True, exist_ok=True)
    store = r2_store_from_environment()
    if store is None:
        raise SystemExit("R2 is not configured")
    if mode == "apply":
        # a hook is never drawn twice: clips already burned are skipped
        bridge = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))
        status, body = bridge._request("POST", "/api/engine/goclip/hook/check", {"video_keys": list(hooks)})
        burned = set(json.loads(body or b"{}").get("burned", [])) if status < 400 else set()
        hooks = {k: v for k, v in hooks.items() if k not in burned}
    items = []
    for i, (key, text) in enumerate(hooks.items(), 1):
        local = work / f"in{i:02d}.mp4"
        urlretrieve(store._presign("GET", key, 900), local)
        items.append((key, local, text))
    if mode == "stills":
        sheet = stills([(v, t) for _, v, t in items], work / "hook-stills.jpg")
        # the sheet also goes into the log (base64 lines), for reviewers who cannot reach the artifact store
        import base64
        data = base64.b64encode(sheet.read_bytes()).decode()
        for i in range(0, len(data), 4000):
            print("HOOKSTILL:" + data[i:i + 4000], flush=True)
        return
    for i, (key, local, text) in enumerate(items, 1):
        done = burn(local, text, work / f"out{i:02d}.mp4")
        thumb = work / f"out{i:02d}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.0", "-i", str(done), "-frames:v", "1",
                        "-vf", "scale=540:-2", "-q:v", "4", str(thumb)], check=True)
        # the clean clip is kept beside it, so a hook can be changed later without cutting the video again
        for path, k, kind in ((local, key[:-4] + "-clean.mp4", "video/mp4"), (done, key, "video/mp4"),
                              (thumb, key[:-4] + ".jpg", "image/jpeg")):
            subprocess.run(["curl", "-sSf", "--retry", "3", "-X", "PUT", "-H", f"Content-Type: {kind}",
                            "--data-binary", f"@{path}", store._presign("PUT", k, 900)], check=True)
        status, body = bridge._request("POST", "/api/engine/goclip/hook", {"video_key": key, "hook_text": text})
        if status >= 400:
            raise RuntimeError(f"Studio /api/engine/goclip/hook answered {status}: {body[:200]!r}")
        print(json.dumps({"goclip_hook": key, "status": "burned", "hook": text}), flush=True)


if __name__ == "__main__":
    main()
