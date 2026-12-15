"""Explainer videos made with Video ShotCraft's components in Remotion (owner 2026-12-15).

One storyboard row per line says what the line shows; this module turns the rows, the real page captures
(engine/source_capture.py), the voice's word timings and the music's beats into the data that
remotion/src/Explainer.tsx plays. Nothing here calls a model: the per-video cost stays the one storyboard call.

Row kinds:
  page    the real page of the thing the line names: {"kind": "page", "source": <capture entry>, "focus": "<text>"}
          PageCam starts on the whole page and flies to the spot that says the line's fact (the capture's own
          highlight, headline, block or button), so the viewer sees the real tool, not a stand-in.
  title   a statement card: {"kind": "title", "words": "Show the *real* tool", "sub": "...", "digits": "7"}
          (*word* = the accent word)
  number  a number rolling to its value: {"kind": "number", "value": "125", "label": "ready-made shots"}
  image   a real picture: {"kind": "image", "src": "path.png", "label": "..."}
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .editor import shots as page_spots

FPS = 30
ROOT = Path(__file__).resolve().parents[3]
REMOTION = ROOT / "remotion"
SHORT_PROOF = (1080, 1040)        # the proof's box on a Short (CLAUDE.md floors)
LONG_PROOF = (1920, 1080)


def words_of(text: str) -> list[dict[str, Any]]:
    """'Show the *real* tool' -> words with the starred ones as the accent (a star may span several words)."""
    out, lit = [], False
    for w in text.split():
        opens = w.startswith("*")
        closes = w.rstrip(".,!?").endswith("*")
        if opens:
            lit = True
        out.append({"text": w.replace("*", ""), "accent": True} if lit else {"text": w})
        if closes:
            lit = False
    return out


def _spot(page: dict[str, Any], focus: str) -> list[float] | None:
    spots = page_spots(page)
    if not spots:
        return None
    want = set(re.findall(r"[a-z0-9]+", (focus or "").lower()))
    def score(s: dict[str, Any]) -> tuple[int, int]:
        have = set(re.findall(r"[a-z0-9]+", str(s.get("text", "")).lower()))
        rank = {"fact": 3, "headline": 2, "control": 1}.get(s["kind"], 0)
        return (len(want & have), rank)
    return list(max(spots, key=score)["rect"])


def page_keys(page: dict[str, Any], dur: int, view: tuple[int, int], focus: str = "") -> list[dict[str, float]]:
    """Overview of the real page, then the camera flies to the spot that says the line's fact and settles."""
    vw, vh = view
    page_w = float(page.get("width") or 1440)
    page_h = float(page.get("full_height") or 2400)
    fit = vw / page_w
    top = {"frame": 0, "cx": page_w / 2, "cy": min(page_h / 2, vh / 2 / fit), "zoom": round(fit, 4)}
    rect = _spot(page, focus)
    if not rect:
        drift = dict(top, frame=dur - 1, cy=min(page_h - vh / 2 / fit, top["cy"] + 260), zoom=round(fit * 1.08, 4))
        return [top, drift]
    x, y, w, h = rect
    zoom = max(fit * 1.15, min(2.4, (vw * 0.78) / max(w, 1), (vh * 0.5) / max(h, 1)))
    land = max(8, min(dur - 10, int(dur * 0.38)))
    spot = {"frame": land, "cx": x + w / 2, "cy": y + h / 2, "zoom": round(zoom, 4)}
    hold = dict(spot, frame=dur - 1, zoom=round(zoom * 1.04, 4))
    return [top, spot, hold]


def beats(music: Path | None) -> list[int]:
    """Frames of the music's beats (librosa), so cuts can land on them."""
    if not music or not Path(music).exists():
        return []
    import librosa
    y, sr = librosa.load(str(music), sr=22050, mono=True)
    _, frames = librosa.beat.beat_track(y=y, sr=sr)
    return [int(round(t * FPS)) for t in librosa.frames_to_time(frames, sr=sr)]


def snap(frame: int, grid: list[int], reach: int = 6) -> int:
    near = min(grid, key=lambda b: abs(b - frame)) if grid else frame
    return near if abs(near - frame) <= reach else frame


def captions(words: list[dict[str, Any]], most: int = 4) -> list[dict[str, Any]]:
    """Two-to-four-word groups on the voice's own timings; a group closes on a sentence end."""
    out, group = [], []
    for w in words:
        group.append(w)
        if len(group) >= most or re.search(r"[.!?,]$", str(w.get("word", ""))):
            out.append(group); group = []
    if group:
        out.append(group)
    caps = []
    for g in out:
        a = int(round(float(g[0]["start"]) * FPS)); b = int(round(float(g[-1]["end"]) * FPS))
        caps.append({"from": a, "dur": max(6, b - a), "text": " ".join(str(x["word"]) for x in g)})
    for i in range(len(caps) - 1):                     # no gap flicker: each holds until the next
        caps[i]["dur"] = max(6, caps[i + 1]["from"] - caps[i]["from"])
    return caps


def build(rows: list[dict[str, Any]], lines: list[dict[str, Any]], words: list[dict[str, Any]], *,
          layout: str = "short", theme: str = "golide", voice: str | None = None, music: Path | None = None,
          music_volume: float = 0.12, goli: dict[str, Any] | None = None, public: Path | None = None) -> dict[str, Any]:
    """Rows (one per line, in order) + the lines' times -> the Explainer's props."""
    view = SHORT_PROOF if layout == "short" else LONG_PROOF
    grid = beats(music)
    starts = [snap(int(round(float(l["start"]) * FPS)), grid) for l in lines]
    starts[0] = 0
    end = int(round(float(lines[-1]["end"]) * FPS)) + 12
    shots, flashes = [], []
    for i, (row, start) in enumerate(zip(rows, starts)):
        stop = starts[i + 1] if i + 1 < len(starts) else end
        dur = max(12, stop - start)
        kind = row["kind"]
        if kind == "page":
            src = row["source"]
            shots.append({"kind": "page", "from": start, "dur": dur, "src": _asset(src["file"], public),
                          "pageW": int(src.get("width") or 1440), "pageH": int(src.get("full_height") or 2400),
                          "keys": page_keys(src, dur, view, row.get("focus", "")), "label": row.get("label")})
        elif kind == "crashzoom":
            data = row.get("data")
            if not data:
                kind = "title"
                shots.append({"kind": "title", "from": start, "dur": dur, "words": words_of(row.get("fallback") or row.get("eyebrow") or "")})
            else:
                shots.append({"kind": "crashzoom", "from": start, "dur": dur, "data": data})
        elif kind == "title":
            shots.append({"kind": "title", "from": start, "dur": dur, "words": words_of(row["words"]),
                          "sub": row.get("sub"), "subDigits": row.get("digits")})
        elif kind == "number":
            shots.append({"kind": "number", "from": start, "dur": dur, "value": str(row["value"]),
                          "label": row.get("label", "")})
        else:
            shots.append({"kind": "image", "from": start, "dur": dur, "src": _asset(row["src"], public),
                          "label": row.get("label")})
        # a strong transition at most once in three cuts (CLAUDE.md pace rule)
        if i and i % 3 == 0:
            flashes.append(start)
    props = {"theme": theme, "layout": layout, "shots": shots, "captions": captions(words), "flashes": flashes}
    if voice:
        props["voice"] = _asset(voice, public)
    if music:
        props["music"] = {"src": _asset(str(music), public), "volume": music_volume}
    if goli:
        props["goli"] = dict(goli, src=_asset(goli["src"], public))
    return props


def _asset(path: str, public: Path | None) -> str:
    """Files are served from remotion/public: copy one in and return its public name."""
    if path.startswith(("http", "data:")):
        return path
    public = public or (REMOTION / "public" / "job")
    public.mkdir(parents=True, exist_ok=True)
    src = Path(path)
    dest = public / src.name
    if src.resolve() != dest.resolve():
        shutil.copyfile(src, dest)
    return str(dest.relative_to(REMOTION / "public"))


def render(props: dict[str, Any], out: Path, *, browser: str | None = None, stills: list[int] | None = None) -> Path:
    """Render the Explainer (or only stills) with Remotion."""
    out = Path(out).resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    pfile = out.with_suffix(".props.json"); pfile.write_text(json.dumps(props))
    extra = [f"--browser-executable={browser}"] if browser else []
    if stills:
        for f in stills:
            subprocess.run(["npx", "remotion", "still", "src/index.ts", "explainer", str(out.with_name(f"{out.stem}-f{f}.png")),
                            f"--frame={f}", f"--props={pfile}", "--log=error", *extra], cwd=REMOTION, check=True)
        return out.parent
    subprocess.run(["npx", "remotion", "render", "src/index.ts", "explainer", str(out), f"--props={pfile}",
                    "--log=error", *extra], cwd=REMOTION, check=True)
    return out


# ---- ShotCraft's own route (owner 2026-12-15: "go back to the repos and get the solution") ------------------------
# Pages are captured with ShotCraft's capture-template (remotion/scripts/capture_pages.mjs: 1920x1080 @2x, fonts ready
# + 600 ms settle, layout.json boxes and element cutouts by semantic selector). A storyboard row names the page and the
# element (a CSS selector, the way the template's CONFIG does); the shot is the recipe card's own demo with that data.

def capture_job(rows: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    """The capture-template CONFIG for every page a storyboard row shows."""
    pages = {}
    for row in rows:
        if row.get("kind") != "crashzoom":
            continue
        pg = pages.setdefault(row["page"], {"name": row["page"], "path": row["url"], "boxes": [], "cutouts": []})
        pg["cutouts"].append({"name": f"{row['page']}-focus", "selector": row["selector"]})
    return {"OUT_DIR": str(out_dir), "LAYOUT_JSON": str(out_dir / "layout.json"), "PAGES": list(pages.values())}


def capture(rows: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    out_dir = Path(out_dir).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    job = out_dir / "capture-job.json"
    job.write_text(json.dumps(capture_job(rows, out_dir), indent=1))
    import os
    subprocess.run(["node", "scripts/capture_pages.mjs"], cwd=REMOTION, check=True,
                   env={**os.environ, "CAPTURE_JOB": str(job)})
    return json.loads((out_dir / "layout.json").read_text())


def crashzoom_shot(row: dict[str, Any], layout: dict[str, Any], out_dir: Path, public: Path | None) -> dict[str, Any] | None:
    """A storyboard row + its page's layout.json -> the crash-zoom-punch demo's data. None when the element was not
    found (the template logs a cutout miss); the row then takes another block."""
    page = layout.get(row["page"]) or {}
    cut = next((c for c in page.get("cutouts") or [] if c["file"].startswith(f"{row['page']}-focus")), None)
    if not cut:
        return None
    return {"src": _asset(str(Path(out_dir) / f"{row['page']}-full.png"), public), "pageH": int(page["pageH"]),
            "card": {k: cut[k] for k in ("x", "y", "w", "h")}, "hires": _asset(str(Path(out_dir) / cut["file"]), public),
            "url": re.sub(r"^https?://(www\.)?", "", row["url"]).rstrip("/"),
            "eyebrow": row.get("eyebrow", ""), "big": row.get("big", ""), "line1": row.get("line1", ""),
            "line2": row.get("line2", "")}
