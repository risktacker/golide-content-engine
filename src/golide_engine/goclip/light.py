"""The light of a talking clip, corrected (owner 30 Dec 2026: "correcting the lighting of the camera, not changing the background ... edits like in
Premiere Pro or Lightroom").

One correction for the whole picture, as an editor sets it by hand, measured on the footage of each camera:
  white balance   the cast is taken off what should be grey (a wall, a shirt);
  highlights      a burnt shirt or wall is brought down so its folds show again;
  shadows, blacks a real black, open shadows: a dark suit keeps its cloth;
  exposure        judged on the face: a face that sits in the dark is lifted to where a lit face stands, one that is right stays where it is;
  contrast        a soft curve, a little clarity, colour in the skin and the clothes without a filter look.
No mask, no glow, no lamp, nothing drawn: the room stays the room it is. A screen recording or a picture without a person is left alone.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

LUMA = (.2126, .7152, .0722)


def face_light(frames: list, faces: list) -> float | None:
    """How bright the skin of the face is (0 to 1), the median over the frames: the two cheeks, not the shine on the forehead, nor eyes or beard."""
    import numpy as np
    seen = []
    for frame, f in zip(frames, faces):
        if not f:
            continue
        x, y, h = f
        for side in (-.17, .17):
            part = frame[int(max(0, y + .02 * h)):int(y + .16 * h), int(max(0, x + (side - .07) * h)):int(max(1, x + (side + .07) * h))]
            if part.size:
                seen.append(float(np.median((part[..., ::-1].astype(np.float32) / 255) @ np.array(LUMA, np.float32))))
    return float(np.median(seen)) if seen else None


def correction(frames: list, faces: list) -> dict:
    """The sliders, read from the picture."""
    import numpy as np
    px = np.concatenate([f.reshape(-1, 3)[::11] for f in frames]).astype(np.float32)[:, ::-1] / 255
    luma = px @ np.array(LUMA, np.float32)
    grey = px[(luma > .25) & (luma < .92) & (px.max(1) - px.min(1) < .13)]
    gain = np.ones(3, np.float32)
    if len(grey) > .04 * len(px):
        m = grey.mean(0)
        gain = np.clip(1 + .75 * (m.mean() / np.maximum(m, 1e-3) - 1), .90, 1.12)
    gain = gain / float(gain @ np.array(LUMA, np.float32))
    low, high = float(np.percentile(luma, .8)), float(np.percentile(luma, 98))
    face = face_light(frames, faces)
    c = {"black": round(min(low * .5, .028), 4), "burnt": round(float(np.clip((high - .80) / .20, 0, 1)), 3), "lift": 1.0}
    if face:                                   # the face comes up in its own room's light, more when it was filmed dark; it never goes down
        want = float(np.clip(face * (1.12 + .55 * np.clip((.34 - face) / .30, 0, 1)), face, .62))
        while c["lift"] < 1.9 and float(curve(np.array([face], np.float32), c)[0]) < want:
            c["lift"] = round(c["lift"] + .02, 3)
    return {"gain": [round(float(v), 4) for v in gain], "face": round(face or 0, 3), **c}


def curve(x, c: dict):
    """Light in, light out: blacks set, the face lifted, the highlights rolled off, a soft S."""
    import numpy as np
    y = np.clip((x - c["black"]) / (1 - c["black"]), 0, 1)
    k = c["lift"]
    y = y * k / (1 + (k - 1) * y)                                # exposure that spares the highlights: white stays white
    top = np.clip((y - .78) / .22, 0, 1)
    y = y - .045 * c["burnt"] * np.sin(np.pi * top)               # what nearly burns comes down, so cloth and wall keep their folds
    return np.clip(y - .030 * np.sin(2 * np.pi * y), 0, 1)        # a soft S


def cube(c: dict, path: Path, n: int = 33) -> Path:
    import numpy as np
    axis = np.linspace(0, 1, n, dtype=np.float32)
    b, g, r = np.meshgrid(axis, axis, axis, indexing="ij")
    x = np.clip(np.stack([r, g, b], -1).reshape(-1, 3) * np.array(c["gain"], np.float32), 0, 1)
    was = np.maximum((x @ np.array(LUMA, np.float32))[:, None], 1e-4)
    now = curve(was, c)
    y = x * now / was                                             # the light changes, the hue does not
    over = np.maximum(y.max(1, keepdims=True), 1)
    y = now + (y - now) / over                                    # what would burn gives up colour, not detail
    sat = (y.max(1) - y.min(1))[:, None]
    skin = ((x[:, 0] > x[:, 1]) & (x[:, 1] >= x[:, 2]))[:, None]
    y = np.clip(now + (y - now) * (1 + np.where(skin, .08, .16) * (1 - sat)), 0, 1)
    path.write_text(f"LUT_3D_SIZE {n}\n" + "\n".join("%.5f %.5f %.5f" % tuple(row) for row in y) + "\n", encoding="utf-8")
    return path


def light(source: Path, out: Path) -> bool:
    """The clip with its light corrected, one setting per camera; False (and nothing written) when there is nobody in it."""
    import cv2
    import numpy as np

    from .clip import all_faces, probe
    info, every = probe(source), 0.4
    faces = all_faces(source, info, every)
    if sum(bool(f) for f in faces) < 0.35 * max(1, len(faces)):
        return False
    cap, was, i, shots = cv2.VideoCapture(str(source)), None, 0, []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        tiny = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32).mean(axis=2)
        if was is None or np.abs(tiny - was).mean() > 26 or (tiny.std() > 4 and np.corrcoef(tiny.ravel(), was.ravel())[0, 1] < .5):
            shots.append({"from": i, "tiny": tiny, "frames": [], "faces": []})
        if (i - shots[-1]["from"]) % 25 == 5 and len(shots[-1]["frames"]) < 12:
            found = [f for f in (faces[min(len(faces) - 1, int(i / info["fps"] / every))] or []) if f]
            shots[-1]["frames"].append(frame); shots[-1]["faces"].append(max(found, key=lambda f: f[2], default=None))
        was = tiny; i += 1
    cap.release()
    cams: list[dict] = []
    for n, s in enumerate(shots):                                 # the same camera always gets the same setting
        s["to"] = shots[n + 1]["from"] if n + 1 < len(shots) else i
        cam = next((c for c in cams if np.corrcoef(c["tiny"].ravel(), s["tiny"].ravel())[0, 1] > .82), None)
        if cam is None:
            cam = {"tiny": s["tiny"], "frames": [], "faces": [], "at": []}; cams.append(cam)
        cam["frames"] += s["frames"]; cam["faces"] += s["faces"]; cam["at"].append((s["from"], s["to"]))
    folder = out.with_suffix(""); folder.mkdir(parents=True, exist_ok=True)
    chain, told, tall = [], [], int(info["height"])
    wide = max(5, min(13, tall // 48 * 2 + 1))                     # clarity: contrast between neighbours, not an outline
    for k, cam in enumerate(cams):
        if not any(cam["faces"]) or not cam["frames"]:
            continue
        c = correction(cam["frames"], cam["faces"]); told.append(c)
        table, on = cube(c, folder / f"light-{k}.cube"), "+".join(f"between(n,{a},{z - 1})" for a, z in cam["at"])
        chain += [f"lut3d=file={table.name}:interp=tetrahedral:enable='{on}'", f"unsharp={wide}:{wide}:0.22:5:5:0:enable='{on}'"]
    if not chain:
        return False
    (folder / "light.txt").write_text("scale=in_color_matrix=bt709:in_range=tv,format=gbrp," + ",".join(chain) + ",scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", encoding="utf-8")
    subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(source.resolve()), "-filter_script:v", "light.txt", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "copy", str(out.resolve())], check=True, cwd=folder)
    print(json.dumps({"goclip_light": told}), flush=True)
    return True
