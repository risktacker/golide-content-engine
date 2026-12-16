"""Video ShotCraft's ready-made shots in our videos (owner 2026-12-16: "So it has 125 we used 1?" ... "This is ready use
repo and u want to build again?" ... "Wire.").

Nothing is drawn or animated by us. For each line the shot director (one cheap model call) picks the repo's shot whose
recipe card fits the line, then a second call writes our words in place of the shot's sample words, the same number of
texts in the same order. The demo file is copied as it is; only its texts (found by TypeScript's own parser,
`remotion/scripts/shot_texts.cjs`) and its palette (`const L = LOOKS.x` -> the video's look) are changed. Rendered by
Remotion at the repo's 30 fps / 1920x1080 and shown as a recipe clip in the video's frame. Goli, the voice, captions,
the ReachMora mix and the doctor are untouched.

Shots that show a captured page (live-layout.json) or the repo's own pictures (staticFile) are not offered here: real
pages go through the crash-zoom path (edit/shotcraft.py) so no sample screenshot of the repo is ever shown."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[3]
REMOTION = ROOT / "remotion"
REPO = ROOT / ".cache" / "video-repos" / "video-shotcraft"
COPY = REMOTION / "src" / "shotcraft" / "repo"
CATALOG = ROOT / "config" / "shotcraft-catalog.json"
FPS = 30
# scenes a shot may take: Goli with words and the engine's text cards. Real commands/keys, real pages, photos, numbers
# (Manim), premium 3D, metaphors, headlines, quotes, chapters and the bookends keep their own blocks.
REPLACEABLE = {"host", "kinetic_title", "comparison", "steps", "checklist", "timeline", "flow"}
MOST_PER_SHOT = 2
# shots whose texts are also lookup keys in their code: a swap breaks them (found by stilling every shot, 2026-12-16)
SWAP_BREAKS = {"data/scroll-brake-moves/ChangelogScrollBrake", "effects/assemble-then-type-flyin/AssembleThenTypeFlyin",
               "opening/crane-rise-reveal/CraneRiseReveal", "opening/letterspace-materialize/LetterspaceMaterialize",
               "rhythm/beat-step-list-theme-cycle/BeatStepListThemeCycle", "ui-entrance/clipcard-looping/ClipCardLooping",
               "ui-entrance/product-card-progressive-assemble/ProductCardProgressiveAssemble"}
REPO_WORDS = {"shotcraft", "video-shotcraft", "vincentwei1021", "remotion", "jianying"}

BRAND_TSX = """// GOLIDE in place of the repo's brand parts (the repo's own README: "swap Brand.tsx for your mark and copy").
import React from 'react';

export const BRAND = {
  name: 'golidee.com', short: 'GOLIDE', repo: 'golidee.com',
  amber: '#0ea5e9', ink: '#0b1a2b', paper: '#f4f9ff', slate: '#8aa0b5',
  font: 'Inter, "Inter Display", "Helvetica Neue", Arial, sans-serif',
} as const;

export const MARK_PATHS = {
  frame: 'M16 16h96v26H42v44h44V76H66V54h46v58H16V16Z',
  cut: 'M88 24h24v12H88z',
} as const;

export const ShotcraftMark: React.FC<{
  size?: number; tone?: 'dark' | 'light'; frameColor?: string; cutColor?: string;
  frameProgress?: number; cutProgress?: number; style?: React.CSSProperties;
}> = ({ size = 96, tone = 'dark', frameColor, cutColor, frameProgress = 1, cutProgress = 1, style }) => {
  const id = React.useId().replace(/[^a-zA-Z0-9]/g, '');
  const fp = Math.max(0, Math.min(1, frameProgress));
  const cp = Math.max(0, Math.min(1, cutProgress));
  return (
    <svg width={size} height={size} viewBox="0 0 128 128" style={{ display: 'block', overflow: 'visible', ...style }}>
      <defs><clipPath id={`f${id}`}><rect x={16} y={0} width={96 * fp} height={128} /></clipPath></defs>
      {fp > 0 && <path d={MARK_PATHS.frame} fill={frameColor ?? (tone === 'dark' ? BRAND.paper : BRAND.ink)} clipPath={fp < 1 ? `url(#f${id})` : undefined} />}
      {cp > 0 && <path d={MARK_PATHS.cut} fill={cutColor ?? BRAND.amber} opacity={cp} />}
    </svg>
  );
};

export const ShotcraftWordmark: React.FC<{
  size?: number; tone?: 'dark' | 'light'; color?: string; mark?: boolean;
  markScale?: number; gap?: number; weight?: number; fontFamily?: string; style?: React.CSSProperties;
}> = ({ size = 48, tone = 'dark', color, mark = true, markScale = 2.1, gap, weight, fontFamily, style }) => (
  <div style={{ display: 'inline-flex', alignItems: 'center', gap: gap ?? size * 0.5, ...style }}>
    {mark && <ShotcraftMark size={size * markScale} tone={tone} />}
    <span style={{ fontFamily: fontFamily ?? BRAND.font, fontSize: size, fontWeight: weight ?? 700, lineHeight: 1,
      letterSpacing: '0.03em', whiteSpace: 'nowrap', color: color ?? (tone === 'dark' ? BRAND.paper : BRAND.ink) }}>{BRAND.name}</span>
  </div>
);

const LINES = __LINES__;
export const PITCH = {
  en: { motto: LINES[0], taglines: LINES, features: LINES, praise: LINES, works: 'golidee.com' },
  zh: { motto: LINES[0], taglines: LINES, features: LINES, praise: LINES, works: 'golidee.com' },
} as const;
"""


def catalog() -> list[dict[str, Any]]:
    """The shots a line can take: words to swap, no captured page, no repo pictures."""
    shots = json.loads(CATALOG.read_text(encoding="utf-8"))["shots"]
    return [s for s in shots if s["words"] and not s["page"] and not s["static"] and not invents_numbers(s)
            and s["id"] not in SWAP_BREAKS]


def invents_numbers(shot: dict[str, Any]) -> bool:
    """A shot whose own code counts up a figure (a gauge, a counter, a chart) would show a number nobody said; those
    stay out (real numbers are Manim's). Timers and animation maths elsewhere are fine."""
    return bool(shot.get("numbers")) and (shot["group"] == "data" or bool(
        re.search(r"Counter|Score|Tape|Swarm|Axis|Gauge|Needle|Stat|Kpi|Metric", shot["component"])))


def prepare(pitch: list[str]) -> None:
    """A fresh copy of the repo's demos (unchanged) with our brand parts and our two fixture files (the sky looks)."""
    if COPY.exists():
        shutil.rmtree(COPY)
    shutil.copytree(REPO / "demos", COPY / "demos", ignore=shutil.ignore_patterns("_legacy", "*.md"))
    shutil.copytree(REPO / "assets" / "lib", COPY / "assets" / "lib")      # one demo imports ../../../assets/lib
    ours = REMOTION / "src" / "shotcraft" / "demos" / "_fixtures"
    for name in ("Look.tsx", "Polish.tsx"):
        if (ours / name).exists():
            shutil.copy(ours / name, COPY / "demos" / "_fixtures" / name)
    lines = [p for p in pitch if p.strip()][:8] or ["Learn it. Build it.", "golidee.com"]
    (COPY / "demos" / "_fixtures" / "Brand.tsx").write_text(BRAND_TSX.replace("__LINES__", json.dumps(lines)),
                                                            encoding="utf-8")


def _texts(path: Path) -> list[dict[str, Any]]:
    out = subprocess.run(["node", str(REMOTION / "scripts" / "shot_texts.cjs"), str(path)], capture_output=True,
                         text=True, check=True).stdout
    return json.loads(out or "[]")


DARK = {"midnight", "aurora", "ember", "graphite", "lime"}


def palette(own: str, look: str) -> str:
    """The video's look for a shot built on a light stage; a shot built dark keeps a dark stage (its own dark parts are
    drawn for it) in the video's accent: skynight for the sky looks, graphite for paper."""
    if own in DARK:
        return "graphite" if look == "paper" else "skynight"
    return look


def variant(shot: dict[str, Any], words: list[str], look: str, n: int) -> dict[str, Any]:
    """The demo with our words and the video's palette, written next to the original (its imports stay valid)."""
    src = COPY / shot["file"]
    spans = _texts(src)
    if len(spans) != len(words):
        raise ValueError(f"{shot['id']}: {len(words)} words for {len(spans)} texts")
    spec = src.with_name(f"{src.stem}.words{n}.json")
    spec.write_text(json.dumps([{**s, "text": w} for s, w in zip(spans, words)]), encoding="utf-8")
    code = subprocess.run(["node", str(REMOTION / "scripts" / "shot_texts.cjs"), str(src), "--apply", str(spec)],
                          capture_output=True, text=True, check=True).stdout
    code = re.sub(r"^const L = LOOKS\.(\w+)", lambda m: f"const L = LOOKS.{palette(m.group(1), look)}", code, flags=re.M)
    out = src.with_name(f"{src.stem}__s{n}.tsx")
    out.write_text(code, encoding="utf-8")
    return {"import": "./" + str(out.relative_to(REMOTION / "src").with_suffix("")).replace("\\", "/"),
            "component": shot["component"], "frames": int(shot["frames"]), "id": f"s{n}"}


def entry(variants: list[dict[str, Any]], frames: dict[str, int]) -> Path:
    """A Remotion entry registering each variant at the repo's canvas: 30 fps, 1920x1080."""
    imports = "\n".join(f"import {{ {v['component']} as {v['id'].upper()} }} from '{v['import']}';" for v in variants)
    comps = "\n".join(f"    <Composition id=\"{v['id']}\" component={{{v['id'].upper()}}} durationInFrames={{{frames[v['id']]}}} "
                      f"fps={{30}} width={{1920}} height={{1080}} />" for v in variants)
    path = REMOTION / "src" / "shotkit-index.tsx"
    path.write_text("import React from 'react';\nimport { registerRoot, Composition } from 'remotion';\n" + imports +
                    "\nconst Root: React.FC = () => (\n  <>\n" + comps + "\n  </>\n);\nregisterRoot(Root);\n", encoding="utf-8")
    return path


def render(variants: list[dict[str, Any]], frames: dict[str, int], out_dir: Path, browser: str | None) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    entry(variants, frames)
    build = REMOTION / "build-shotkit"
    subprocess.run(["npx", "remotion", "bundle", "src/shotkit-index.tsx", f"--out-dir={build}", "--log=error"],
                   cwd=REMOTION, check=True, timeout=900)
    extra = [f"--browser-executable={browser}"] if browser else []
    made = {}
    for v in variants:
        video = (out_dir / f"{v['id']}.mp4").resolve()
        try:
            subprocess.run(["npx", "remotion", "render", str(build), v["id"], str(video), "--log=error", "--muted", *extra],
                           cwd=REMOTION, check=True, timeout=900)
            made[v["id"]] = video
        except (subprocess.SubprocessError, OSError) as error:
            print(json.dumps({"status": "shotkit_render_failed", "shot": v["id"], "error": str(error)[:200]}))
    return made


# --- the shot director ---------------------------------------------------------------------------------------------

PICK_TEXT = """You are the shot director of an explainer video. The video's scenes are listed with what is SAID during each.
Video ShotCraft's library of ready-made motion-graphics shots is listed with each shot's group, its recipe card
("one_line" and "use_when", in Chinese) and its length in frames (30 fps).

Pick a shot for the scenes where a motion graphic shows the viewer what is said better than the scene's current block:
- an action (open, click, type, search, run, install, paste, press, sign up, connect) -> an interaction shot
- steps, a list, features, options -> a ui-entrance or typography shot that lists them
- a comparison, before/after, a change -> a data, transition or effects shot built for it
- a number or a result -> a data shot
- a big claim or a turn -> a typography shot
Fit the card, not a word match. A shot's length should be close to the scene (at most 1.3x the scene's frames).
No shot twice in a row, each shot at most twice in the video, and vary the groups. Leave a scene out when nothing fits
(Goli stays there). On a long video take most scenes that can be shown; Goli with words alone is the last resort."""

WORDS_TEXT = """For each chosen shot you get the scene's spoken words and the shot's SAMPLE texts, in the order they appear on
screen. Write OUR texts: exactly as many, in the same order, each the same kind and about the same length as the sample
(a label stays a short label, a heading a heading, a number a number, a path or command a real one). Every text must
come from what is said in the scene or from the video's facts; never keep a sample text about the shot library
(renders, frames, shots, recipes, video-shotcraft) and never invent numbers: where a sample shows a number we do not
have, use a word or a real number from the line. Digits for numbers."""


def _pick_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["picks"], "properties": {"picks": {
        "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["scene", "shot", "why"],
                                   "properties": {"scene": {"type": "integer"}, "shot": {"type": "string"},
                                                  "why": {"type": "string"}}}}}}


def _words_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["shots"], "properties": {"shots": {
        "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["scene", "texts"],
                                   "properties": {"scene": {"type": "integer"},
                                                  "texts": {"type": "array", "items": {"type": "string"}}}}}}}


def spoken(scene: dict[str, Any], lines: list[Any]) -> str:
    a, b = float(scene["start"]), float(scene["start"]) + float(scene["duration"])
    out = []
    for line in lines:
        for w in getattr(line, "words", None) or []:
            t = float(getattr(w, "start", 0) if not isinstance(w, dict) else w.get("start", 0))
            if a - 0.05 <= t < b:
                out.append(str(getattr(w, "text", "") if not isinstance(w, dict) else w.get("text", "")))
    if out:
        return " ".join(out)
    return " ".join(str(getattr(line, "text", "")) for line in lines
                    if float(getattr(line, "start", 0)) < b and float(getattr(line, "end", 0)) > a)


def candidates(edit: dict[str, Any], lines: list[Any]) -> list[dict[str, Any]]:
    out = []
    for i, s in enumerate(edit["scenes"]):
        if s.get("type") in REPLACEABLE and float(s.get("duration", 0)) >= 1.2:
            said = spoken(s, lines).strip()
            if said:
                out.append({"scene": i, "type": s["type"], "frames": int(round(float(s["duration"]) * FPS)), "said": said})
    return out


def check_picks(picks: list[dict[str, Any]], scenes: list[dict[str, Any]], shots: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The director's picks that keep the rules: a real shot and scene, no repeat back to back, two uses at most."""
    by_scene = {c["scene"]: c for c in scenes}
    kept, uses, last = [], {}, {}
    for p in sorted(picks, key=lambda p: p["scene"]):
        shot, sc = shots.get(p["shot"]), by_scene.get(p["scene"])
        if p["shot"] not in shots or not sc or any(k["scene"] == p["scene"] for k in kept):
            continue
        if uses.get(p["shot"], 0) >= MOST_PER_SHOT or (kept and kept[-1]["shot"] == p["shot"]
                                                        and kept[-1]["scene"] in (p["scene"] - 1, p["scene"] - 2)):
            continue
        uses[p["shot"]] = uses.get(p["shot"], 0) + 1
        kept.append(p)
    return kept


def direct(edit: dict[str, Any], lines: list[Any], title: str,
           ask: Callable[[str, str, dict[str, Any], int, str], Any]) -> list[dict[str, Any]]:
    """Two calls: which shot for which scene, then our words for each chosen shot. Returns [{scene, shot, texts}]."""
    scenes = candidates(edit, lines)
    if not scenes:
        return []
    shots = {s["id"]: s for s in catalog()}
    library = [{"shot": s["id"], "group": s["group"], "frames": s["frames"], "one_line": s["one_line"],
                "use_when": s["use_when"][:160], "texts": len(s["words"])} for s in shots.values()]
    content = json.dumps({"title": title, "format": edit.get("format"), "scenes": scenes, "library": library},
                         ensure_ascii=False)
    picks = check_picks((ask(PICK_TEXT, content, _pick_schema(), 6000, "shotkit-pick") or {}).get("picks") or [],
                        scenes, shots)
    if not picks:
        return []
    by_scene = {c["scene"]: c for c in scenes}
    asked = [{"scene": p["scene"], "said": by_scene[p["scene"]]["said"], "shot": p["shot"],
              "sample_texts": shots[p["shot"]]["words"]} for p in picks]
    answer = ask(WORDS_TEXT, json.dumps({"title": title, "shots": asked}, ensure_ascii=False), _words_schema(),
                 min(32000, 2000 + 700 * len(asked)), "shotkit-words") or {}
    texts = {int(a["scene"]): a["texts"] for a in answer.get("shots") or []}
    out = []
    for p in picks:
        t = texts.get(p["scene"])
        if t and len(t) == len(shots[p["shot"]]["words"]):
            out.append({"scene": p["scene"], "shot": p["shot"], "texts": [str(x) for x in t], "why": p.get("why", ""),
                        "said": by_scene[p["scene"]]["said"]})
        else:
            print(json.dumps({"status": "shotkit_words_mismatch", "scene": p["scene"], "shot": p["shot"]}))
    return out


def _ocr(video: Path) -> str:
    """The words on screen at 40%, 70% and 95% of a clip (rapidocr, already on the render machines)."""
    import tempfile
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                               capture_output=True, text=True).stdout or 0)
    seen = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, f in enumerate((0.4, 0.7, 0.95)):
            png = Path(tmp) / f"{k}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{dur * f:.2f}", "-i", str(video), "-frames:v", "1",
                            "-vf", "scale=1280:-1", str(png)], check=False)
            if png.exists():
                result, _ = engine(str(png))
                seen += [r[1] for r in result or []]
    return " ".join(seen)


def screen_problems(on_screen: str, said: str, texts: list[str], sample: list[str]) -> list[str]:
    """What a finished shot must not show: a number nobody said or wrote (the shot's own sample figures), the repo's
    name, or a sample text of the shot that was not swapped."""
    ours = (said + " " + " ".join(texts)).lower()
    norm = lambda t: re.sub(r"[^0-9a-z.%$]+", " ", t.lower())
    found, ours_n = norm(on_screen), norm(ours)
    problems = []
    for num in set(re.findall(r"\d[\d.,]*", on_screen)):
        core = num.strip(".,").replace(",", "")
        if len(core.replace(".", "")) >= 2 and not core.startswith("0") and core not in ours_n.replace(",", ""):
            problems.append(f"number {num} not said")
    for w in REPO_WORDS:
        if w in found.replace(" ", "-") or w in found:
            problems.append(f"repo name {w}")
    for t in sample:
        k = norm(t).strip()
        if len(k) >= 6 and not k.isdigit() and k in found and k not in ours_n:
            problems.append(f"sample text {t!r}")
    return problems


def apply_to_edit(edit: dict[str, Any], folder: Path, plan: list[dict[str, Any]], browser: str | None = None) -> int:
    """Each planned scene becomes its shot's clip in the video's frame; a shot that cannot be made keeps the scene."""
    if not plan:
        return 0
    from .shotcraft import SCHEMES, pick_look
    look = edit.setdefault("look_scheme", pick_look(edit))
    shots = {s["id"]: s for s in catalog()}
    said = [t for p in plan for t in p["texts"] if 8 <= len(t) <= 48]
    prepare(said)
    variants, frames, scene_of = [], {}, {}
    for n, p in enumerate(plan):
        try:
            v = variant(shots[p["shot"]], p["texts"], look, n)
        except (ValueError, KeyError, subprocess.SubprocessError) as error:
            print(json.dumps({"status": "shotkit_variant_failed", "shot": p["shot"], "error": str(error)[:200]}))
            continue
        need = int(round(float(edit["scenes"][p["scene"]]["duration"]) * FPS))
        frames[v["id"]] = max(v["frames"], need)          # past its own length a shot holds its last state
        variants.append(v)
        scene_of[v["id"]] = p
    if not variants:
        return 0
    made = render(variants, frames, Path(folder) / "shotkit", browser)
    kept = 0
    for vid, video in made.items():
        p = scene_of[vid]
        sc = edit["scenes"][p["scene"]]
        try:
            problems = screen_problems(_ocr(video), p.get("said", ""), p["texts"], shots[p["shot"]]["words"])
        except Exception as error:  # noqa: BLE001 - no reader: the shot is still shown
            problems = []
            print(json.dumps({"status": "shotkit_ocr_failed", "error": str(error)[:200]}))
        if problems:
            print(json.dumps({"status": "shotkit_refused", "shot": p["shot"], "scene": p["scene"], "why": problems[:5]}))
            continue
        kept += 1
        sc["type"] = "recipe_clip"
        sc["data"] = {"video": str(video), "size": [1920, 1080], "events": [], "frame": SCHEMES.get(look),
                      "shotcraft": p["shot"]}
    return kept
