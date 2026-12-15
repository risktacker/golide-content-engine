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

# Elements a page shot can land on; the template records their boxes (boxes, all: true) into layout.json.
CANDIDATES = ("main article, main section, article, section, aside, [class*='card'], [class*='Card'], "
              "[class*='Box'], [class*='sidebar'] > *, main img, article img, figure, pre, table, form, h1")
WIN = (220, 0, 1480, 1060)       # crash-zoom-punch's window on the page (page px): the target must sit inside it
REST = 2.34                      # the demo's resting zoom; its card says the target fills 60-75% of the frame there


def capture_job(rows: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    """The capture-template CONFIG for every page a storyboard row shows."""
    pages = {}
    for row in rows:
        if row.get("kind") != "crashzoom":
            continue
        pg = pages.setdefault(row["page"], {"name": row["page"], "path": row["url"], "waitMs": int(row.get("wait_ms", 2500)),
                                            "boxes": [{"key": "candidates", "selector": CANDIDATES, "all": True, "max": 400}],
                                            "cutouts": []})
        if row.get("selector"):
            pg["cutouts"].append({"name": f"{row['page']}-focus", "selector": row["selector"]})
    return {"OUT_DIR": str(out_dir), "LAYOUT_JSON": str(out_dir / "layout.json"), "PAGES": list(pages.values())}


def pick_index(boxes: list[dict[str, float]], frame_w: int = 1920) -> int | None:
    best = pick_target(boxes, frame_w)
    return None if best is None else next(i for i, b in enumerate(boxes) if b is best)


def pick_target(boxes: list[dict[str, float]], frame_w: int = 1920) -> dict[str, float] | None:
    """The demo card's own rule: the target lies in the window and fills 60-75% of the frame at the resting zoom."""
    x0, y0, w0, h0 = WIN
    fits = []
    for b in boxes or []:
        if not b or b["w"] < 80 or b["h"] < 60:
            continue
        if b["x"] < x0 or b["x"] + b["w"] > x0 + w0 or b["y"] < y0 + 60 or b["y"] + b["h"] > y0 + h0 - 40:
            continue
        fill = max(b["w"] * REST / frame_w, b["h"] * REST / 1080)      # frame_w 1080 on a Short's square
        if not 0.4 <= fill <= 0.95:              # too small reads as empty, past the frame it is cropped
            continue
        fits.append((abs(fill - 0.675), b))
    return min(fits, key=lambda t: t[0])[1] if fits else None


def capture(rows: list[dict[str, Any]], out_dir: Path) -> dict[str, Any]:
    out_dir = Path(out_dir).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    job = out_dir / "capture-job.json"
    job.write_text(json.dumps(capture_job(rows, out_dir), indent=1))
    import os
    subprocess.run(["node", "scripts/capture_pages.mjs"], cwd=REMOTION, check=True,
                   env={**os.environ, "CAPTURE_JOB": str(job)})
    return json.loads((out_dir / "layout.json").read_text())


def crashzoom_shot(row: dict[str, Any], layout: dict[str, Any], out_dir: Path, public: Path | None) -> dict[str, Any] | None:
    """A storyboard row + its page's layout.json -> the crash-zoom-punch demo's data. The named element (selector) is
    used when it fits the demo's window; else the candidate the card's rule picks. None when nothing fits: the row
    then takes another block."""
    page = layout.get(row["page"]) or {}
    cut = next((c for c in page.get("cutouts") or [] if c["file"].startswith(f"{row['page']}-focus")), None)
    box = pick_target([cut]) if cut else None
    box = box or pick_target((page.get("boxes") or {}).get("candidates") or [])
    if not box:
        return None
    full = Path(out_dir) / f"{row['page']}-full.png"
    hires = Path(out_dir) / f"{row['page']}-target.png"
    from PIL import Image
    with Image.open(full) as im:                   # the element's pixels from the 2x page (as its cutout would be)
        k = im.width / 1920
        im.crop(tuple(int(round(v * k)) for v in (box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"]))).save(hires)
    return {"src": _asset(str(full), public), "pageH": int(page["pageH"]),
            "card": {k: box[k] for k in ("x", "y", "w", "h")}, "hires": _asset(str(hires), public),
            "url": re.sub(r"^https?://(www\.)?", "", row["url"]).rstrip("/"),
            "eyebrow": row.get("eyebrow", ""), "big": row.get("big", ""), "line1": row.get("line1", ""),
            "line2": row.get("line2", "")}


# ---- the look (owner 2026-12-15, "approved both frames"): tech videos in sky blue (A sky-tinted, B neutral white,
# alternating per video), story and news videos in paper (cream, ink, red). Colours are the looks' own tables
# (remotion/src/shotcraft/demos/_fixtures/Look.tsx); Manim numbers and the clip frames take the same ones.
SCHEMES = {
    "sky": {"bg": "#e8f3fd", "bg2": "#d9ebf9", "ink": "#0b1a2b", "ink2": "#46607a", "accent": "#0ea5e9", "number": "#0284c7", "shadow": "#0b2a45"},
    "skywhite": {"bg": "#eef2f8", "bg2": "#e3e9f2", "ink": "#0d1324", "ink2": "#4c566e", "accent": "#0ea5e9", "number": "#0284c7", "shadow": "#0c1a3a"},
    "paper": {"bg": "#f0ebe1", "bg2": "#e7e0d3", "ink": "#17130f", "ink2": "#5e554b", "accent": "#e5432d", "number": "#c7361f", "shadow": "#2a1d10"},
}
STORY = re.compile(r"\b(story|stories|news|history|how .{0,30} (made|lost|built|became)|why .{0,20} (failed|quit|left)|"
                   r"he|she|they|his|her|man|woman|founder|ceo|billionaire|lawsuit|died|arrested|scandal)\b", re.I)


def pick_look(edit: dict[str, Any]) -> str:
    """Story/news -> paper; otherwise sky or skywhite, alternating by the video's id (stable for re-cuts)."""
    title = str(edit.get("title") or "")
    if STORY.search(title) and not re.search(r"\b(ai|claude|gpt|code|tool|app|api|agent)\b", title, re.I):
        return "paper"
    import hashlib
    key = str(edit.get("production_id") or title)
    return "sky" if int(hashlib.sha1(key.encode()).hexdigest(), 16) % 2 == 0 else "skywhite"


# ---- production: every real-page scene of the edit engine is played by the crash-zoom demo (owner 2026-12-15) -------

def _run_capture(job: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    import os
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"capture-job-{len(list(out_dir.glob('capture-job-*.json')))}.json"
    path.write_text(json.dumps(job, indent=1))
    subprocess.run(["node", "scripts/capture_pages.mjs"], cwd=REMOTION, check=True, timeout=900,
                   env={**os.environ, "CAPTURE_JOB": str(path)})
    return json.loads(Path(job["LAYOUT_JSON"]).read_text())


def capture_targets(urls: dict[str, str], out_dir: Path, frame_w: int = 1920) -> dict[str, dict[str, Any]]:
    """The template twice, CONFIG only: pass 1 records the candidate boxes, the card's rule picks one; pass 2 takes that
    element's own cutout (the template's 2x element screenshot) and the full page again, in one coordinate system."""
    out_dir = Path(out_dir).resolve()
    base = {"OUT_DIR": str(out_dir), "LAYOUT_JSON": str(out_dir / "layout-1.json")}
    one = _run_capture(dict(base, PAGES=[{"name": n, "path": u, "waitMs": 2500,
                                          "boxes": [{"key": "candidates", "selector": CANDIDATES, "all": True, "max": 400}],
                                          "cutouts": []} for n, u in urls.items()]), out_dir)
    picks = {n: pick_index(((one.get(n) or {}).get("boxes") or {}).get("candidates") or [], frame_w) for n in urls}
    pages = [{"name": n, "path": urls[n], "waitMs": 2500, "boxes": [],
              "cutouts": [{"name": f"{n}-focus", "selector": CANDIDATES, "all": True, "max": i + 1}]}
             for n, i in picks.items() if i is not None]
    two = _run_capture(dict(base, LAYOUT_JSON=str(out_dir / "layout-2.json"), PAGES=pages), out_dir) if pages else {}
    found = {}
    for n, i in picks.items():
        if i is None:
            continue
        page = two.get(n) or {}
        cut = next((c for c in page.get("cutouts") or [] if c["file"] == f"{n}-focus{i + 1}.png"), None)
        if cut and pick_target([cut], frame_w):
            found[n] = {"full": str(out_dir / f"{n}-full.png"), "pageH": int(page["pageH"]),
                        "card": {k: cut[k] for k in ("x", "y", "w", "h")}, "hires": str(out_dir / cut["file"]),
                        "url": urls[n]}
    return found


def readout(callout: str, sub: str, url: str) -> dict[str, str]:
    """The demo's right column: eyebrow (the site), the big number when the line has one, then the callout."""
    import urllib.parse
    host = urllib.parse.urlparse(url).netloc.replace("www.", "")
    num = re.search(r"[$€£]?\d[\d.,]*\s?(%|x|k|K|M|B)?", callout or "")
    big = num.group(0).strip() if num and len(num.group(0)) <= 6 else ""
    rest = (callout or "").replace(num.group(0), "").strip(" -:·") if big else (callout or "")
    return {"eyebrow": host, "big": big, "line1": rest[:40], "line2": (sub or "")[:48]}


def render_clips(jobs: list[dict[str, Any]], out_dir: Path, browser: str | None = None) -> None:
    """One Remotion bundle, then each clip: the CrashZoom composition with its data and length."""
    out_dir = Path(out_dir).resolve(); out_dir.mkdir(parents=True, exist_ok=True)
    build = REMOTION / "build"
    extra = [f"--browser-executable={browser}"] if browser else []
    subprocess.run(["npx", "remotion", "bundle", "src/index.ts", f"--out-dir={build}", "--log=error"], cwd=REMOTION, check=True)
    for job in jobs:
        props = out_dir / f"{job['name']}.props.json"
        props.write_text(json.dumps({"data": job["data"], "frames": job["frames"]}))
        subprocess.run(["npx", "remotion", "render", str(build), job.get("composition", "crashzoom"), job["video"], f"--props={props}",
                        "--log=error", "--muted", *extra], cwd=REMOTION, check=True, timeout=1200)


def apply_to_edit(edit: dict[str, Any], folder: Path, browser: str | None = None) -> int:
    """Every browser_shot scene with a real page becomes the crash-zoom-punch clip of that page, shown where the page
    card was (the same dark frame recipe clips use; Goli, captions, sound and the doctor unchanged). A page whose
    target cannot be found by the card's rule keeps its scene as it was."""
    shots = [s for s in edit["scenes"] if s["type"] == "browser_shot" and str(s["data"].get("url", "")).startswith("http")
             and float(s["duration"]) >= 1.5]
    edit.setdefault("look_scheme", pick_look(edit))
    if not shots:
        return 0
    work = Path(folder) / "shotcraft"
    urls, names = {}, {}
    for s in shots:
        u = s["data"]["url"]
        names.setdefault(u, f"p{len(names) + 1}")
        urls[names[u]] = u
    found = capture_targets(urls, work / "pages", 1080 if str(edit.get("format")) == "short" else 1920)
    public = REMOTION / "public" / "shotcraft"
    jobs = []
    for k, s in enumerate(shots):
        page = found.get(names[s["data"]["url"]])
        if not page:
            continue
        spot = next((h for h in s["data"].get("highlights") or [] if h.get("label")), {})
        data = {"src": _asset(page["full"], public), "pageH": page["pageH"], "card": page["card"],
                "hires": _asset(page["hires"], public),
                "url": re.sub(r"^https?://(www\.)?", "", page["url"]).rstrip("/")[:48],
                **readout(str(spot.get("label") or ""), str(spot.get("sub") or ""), page["url"]),
                "look": edit["look_scheme"], "flat": True}
        short = str(edit.get("format")) == "short"
        jobs.append({"name": f"shot{k}", "scene": s, "data": data, "frames": max(30, int(round(float(s["duration"]) * FPS))),
                     "video": str((work / f"shot{k}.mp4").resolve()),
                     # owner 2026-12-15: Shorts get the square version (the target followed in a 1080 window)
                     "composition": "crashzoom-square" if short else "crashzoom", "size": [1080, 1080] if short else [1920, 1080]})
    if not jobs:
        return 0
    render_clips(jobs, work, browser)
    for j in jobs:
        if Path(j["video"]).exists():
            j["scene"]["type"] = "recipe_clip"
            j["scene"]["data"] = {"video": j["video"], "size": j["size"], "events": [], "frame": SCHEMES[edit["look_scheme"]], "shotcraft": "crash-zoom-punch",
                                  "url": j["scene"]["data"].get("url")}
    return sum(1 for j in jobs if Path(j["video"]).exists())
