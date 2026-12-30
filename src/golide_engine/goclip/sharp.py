"""A small, soft source made sharp enough to be edited (owner 2026-12-30: "even low quality got be dealt with").

Some videos only come as 360p. The part of the picture that is shown in 9:16 (round the man of each shot) goes through a small restoration
network, frame by frame, on the ordinary processor; the rest is enlarged. Nothing is paid. 720p and more is never touched.
Model: Real-ESRGAN realesr-general-x4v3, half denoise (Xintao Wang, BSD-3-Clause), assets/goclip/low_quality_x4.onnx.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

MODEL = Path(__file__).resolve().parents[3] / "assets/goclip/low_quality_x4.onnx"
LOW = 540                        # a picture this high or lower is repaired
TALL = 1080
WIDE = 0.74                      # of the height: the 9:16 crop and room for the camera to follow him


def bands(faces: list, cuts: list[int], frames: int, every: int, w: int, h: int) -> list[int]:
    """The left edge of the repaired part, for every shot of the source."""
    import statistics
    band, out = min(w, int(h * WIDE) // 2 * 2), []
    for k, a in enumerate(cuts):
        z = cuts[k + 1] if k + 1 < len(cuts) else frames
        xs = [max(f, key=lambda f: f[2])[0] for f in faces[a // every:max(a // every + 1, z // every)] if f]
        out.append(int(min(max((statistics.median(xs) if xs else w / 2) - band / 2, 0), w - band)))
    return out


def sharpen(source: Path, out: Path) -> bool:
    """`source` repaired and 1080 high in `out`; False (and nothing written) when it is good enough already."""
    from .clip import all_faces, probe
    info = probe(source)
    w, h, fps = int(info["width"]), int(info["height"]), info["fps"]
    if h > LOW or w <= h:
        return False
    import cv2
    import numpy as np
    import openvino
    began, every = time.time(), max(1, round(fps * .4))
    cap, was, cuts, n = cv2.VideoCapture(str(source)), None, [0], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        tiny = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32).mean(axis=2)
        if was is not None and (np.abs(tiny - was).mean() > 26 or tiny.std() > 4 and np.corrcoef(tiny.ravel(), was.ravel())[0, 1] < .5):
            cuts.append(n)
        was = tiny; n += 1
    cap.release()
    left = bands(all_faces(source, info, every / fps), cuts, n, every, w, h)
    band, tw = min(w, int(h * WIDE) // 2 * 2), round(w * TALL / h / 2) * 2
    k = TALL / h
    net = openvino.Core().compile_model(str(MODEL), "CPU", {"PERFORMANCE_HINT": "LATENCY"})
    sink = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{tw}x{TALL}", "-r", f"{fps:.3f}", "-i", "-", "-i", str(source), "-map", "0:v", "-map", "1:a?",
                             "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                             "-c:a", "copy", str(out)], stdin=subprocess.PIPE)
    bw = round(band * k); soft = max(2, bw // 24)
    edge = np.clip(np.minimum(np.arange(bw), np.arange(bw)[::-1]) / soft, 0, 1)[None, :, None].astype(np.float32)     # no seam between the two parts
    cap, shot = cv2.VideoCapture(str(source)), 0
    for i in range(n):
        ok, frame = cap.read()
        if not ok:
            break
        while shot + 1 < len(cuts) and i >= cuts[shot + 1]:
            shot += 1
        x = left[shot]
        piece = frame[:, x:x + band, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        made = (np.clip(net(piece)[0][0].transpose(1, 2, 0)[:, :, ::-1], 0, 1) * 255).astype(np.uint8)
        made = cv2.resize(made, (bw, TALL), interpolation=cv2.INTER_AREA)
        canvas = cv2.resize(frame, (tw, TALL), interpolation=cv2.INTER_CUBIC)
        at = min(round(x * k), tw - bw)
        canvas[:, at:at + bw] = (made * edge + canvas[:, at:at + bw] * (1 - edge)).astype(np.uint8)
        sink.stdin.write(canvas.tobytes())
    cap.release(); sink.stdin.close()
    if sink.wait():
        out.unlink(missing_ok=True)
        raise RuntimeError("the repaired clip failed to encode")
    print(json.dumps({"goclip_sharp": f"{h}p repaired", "frames": n, "seconds": round(time.time() - began)}), flush=True)
    return True
