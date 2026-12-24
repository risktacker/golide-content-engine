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
REPLACEABLE = {"host", "kinetic_title", "comparison", "steps", "checklist", "timeline", "flow"}   # (kept for reference)
# owner 2026-12-16 ("the storyboard picked the old blocks... I said we prioritise the repos"): every beat is a repo shot
# except REAL proof (a real page, photo, real number, a typed command or keys, a prompt to copy, a real quote, a
# page walkthrough), the repos' own clips, chapter cards, the follow ask and the premium 3D showcases (at most 2 a long
# video, 1 a Short, the longest). Old blocks (metaphors past the cap, puppets, icon tiles, word cards, headlines,
# Goli with words) all take shots.
PROOF = {"browser_shot", "photo", "stat_counter", "recipe_clip", "terminal", "keys_card", "walkthrough",
         "steps_on_page", "quote_card", "chapter_card", "follow_cta", "_exit"}
PREMIUM = {"object3d", "hero3d", "metaphor", "metaphor3d"}
PREMIUM_MAX = {"long": 2, "short": 1}
MOST_PER_SHOT = 2
# shots whose texts are also lookup keys in their code: a swap breaks them (found by stilling every shot, 2026-12-16)
SWAP_BREAKS = {"data/scroll-brake-moves/ChangelogScrollBrake", "effects/assemble-then-type-flyin/AssembleThenTypeFlyin",
               "opening/crane-rise-reveal/CraneRiseReveal", "opening/letterspace-materialize/LetterspaceMaterialize",
               "rhythm/beat-step-list-theme-cycle/BeatStepListThemeCycle", "ui-entrance/clipcard-looping/ClipCardLooping",
               "ui-entrance/product-card-progressive-assemble/ProductCardProgressiveAssemble"}
# 2026-12-22 (the OpenAI re-cut): these draw figures of their own that are not in their swappable texts, so the screen
# check refused them in every scene they were tried; they never reach the director
OWN_FIGURES = {"camera/graze-face-tour/GrazeFaceTour", "camera/steep-tilt-glide/SteepTiltGlide",
               "camera/tension-camera-moves/PullBackIsolation", "effects/glow-flyline-moves/GlowOrbAmbient",
               "effects/radial-ripple-phone-chips/RadialRipplePhoneChips",
               "interaction/chip-grid-single-select-blackout/ChipGridSingleSelectBlackout",
               "transition/bottom-push-stack-wipe/BottomPushStackWipe", "transition/gradient-transition/GradientTransition",
               "typography/countdown-arc-scatter/CountdownArcScatter", "typography/paper-title-card/PaperTitleCard",
               "ui-entrance/draw-svg-trace/DrawSvgTrace"}
REPO_WORDS = {"shotcraft", "video-shotcraft", "vincentwei1021", "remotion", "jianying"}

BRAND_TSX = """// GOLIDE in place of the repo's brand parts (the repo's own README: "swap Brand.tsx for your mark and copy").
import React from 'react';

// owner 2026-12-17 ("golidee.com was almost in every block... that's broken"): the shots carry no brand at all
export const BRAND = {
  name: '', short: '', repo: '',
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
  if (size >= 0) return null;   // no mark in our videos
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
}> = ({ size = 48, tone = 'dark', color, mark = true, markScale = 2.1, gap, weight, fontFamily, style }) => null && (
  <div style={{ display: 'inline-flex', alignItems: 'center', gap: gap ?? size * 0.5, ...style }}>
    {mark && <ShotcraftMark size={size * markScale} tone={tone} />}
    <span style={{ fontFamily: fontFamily ?? BRAND.font, fontSize: size, fontWeight: weight ?? 700, lineHeight: 1,
      letterSpacing: '0.03em', whiteSpace: 'nowrap', color: color ?? (tone === 'dark' ? BRAND.paper : BRAND.ink) }}>{BRAND.name}</span>
  </div>
);

const LINES = __LINES__;
export const PITCH = {
  en: { motto: LINES[0], taglines: LINES, features: LINES, praise: LINES, works: '' },
  zh: { motto: LINES[0], taglines: LINES, features: LINES, praise: LINES, works: '' },
} as const;
"""


def catalog() -> list[dict[str, Any]]:
    """The shots a line can take: words to swap, no captured page, no repo pictures."""
    shots = json.loads(CATALOG.read_text(encoding="utf-8"))["shots"]
    return [s for s in shots if s["words"] and not s["page"] and not s["static"] and not invents_numbers(s)
            and s["id"] not in SWAP_BREAKS | OWN_FIGURES and not s.get("numbers_on_screen")]
# numbers_on_screen (2026-12-17, from the part 6 run: 13 shots thrown for figures nobody said): set in the catalog for
# every shot whose own still shows two or more figures (OCR of the repo's samples); those never reach the director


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
    """A Remotion entry: each variant at the repo's canvas (30 fps, 1920x1080) and "reel", all of them in a Series."""
    imports = "\n".join(f"import {{ {v['component']} as {v['id'].upper()} }} from '{v['import']}';" for v in variants)
    comps = "\n".join(f"    <Composition id=\"{v['id']}\" component={{{v['id'].upper()}}} durationInFrames={{{frames[v['id']]}}} "
                      f"fps={{30}} width={{1920}} height={{1080}} />" for v in variants)
    series = "\n".join(f"    <Series.Sequence durationInFrames={{{frames[v['id']]}}}><{v['id'].upper()} /></Series.Sequence>"
                       for v in variants)
    total = sum(frames[v["id"]] for v in variants)
    path = REMOTION / "src" / "shotkit-index.tsx"
    path.write_text("import React from 'react';\nimport { registerRoot, Composition, Series } from 'remotion';\n" + imports +
                    "\nconst Reel: React.FC = () => (\n  <Series>\n" + series + "\n  </Series>\n);\n"
                    "const Root: React.FC = () => (\n  <>\n" + comps +
                    f"\n    <Composition id=\"reel\" component={{Reel}} durationInFrames={{{total}}} fps={{30}} width={{1920}} height={{1080}} />"
                    "\n  </>\n);\nregisterRoot(Root);\n", encoding="utf-8")
    return path


# --- the shot director ---------------------------------------------------------------------------------------------

PICK_TEXT = """You are the shot director of an explainer video. The video's scenes are listed with what is SAID during each.
Video ShotCraft's library of ready-made motion-graphics shots is listed with each shot's group, its recipe card
("one_line" and "use_when", in Chinese) and its length in frames (30 fps).

EVERY scene listed gets a shot (owner: "the video is made with the repo's shots; Goli is just the explainer"): the
scenes are where Goli would otherwise stand and talk. Give the best shot in "shot" and two other fitting shots in
"next" (used if the first cannot be made). Match the shot to what is said:
- an action (open, click, type, search, run, install, paste, press, sign up, connect) -> an interaction shot
- steps, a list, features, options -> a ui-entrance or typography shot that lists them
- a comparison, before/after, a change -> a data, transition or effects shot built for it
- a number or a result -> a data shot
- a big claim or a turn -> a typography shot
Fit the card, not a word match. A shot's length should be close to the scene (at most 1.3x the scene's frames).
No shot twice in a row, each shot at most twice in the video, vary the groups. Never leave a scene out."""

WORDS_TEXT = """For each chosen shot you get the scene's spoken words and the shot's SAMPLE texts, in the order they appear on
screen. Write OUR texts: exactly as many, in the same order, each the same kind and about the same length as the sample
(a label stays a short label, a heading a heading, a number a number, a path or command a real one). Every text must
come from what is said in the scene or from the video's facts; never keep a sample text about the shot library
(renders, frames, shots, recipes, video-shotcraft) and never invent numbers: where a sample shows a number we do not
have, use a word or a real number from the line. Digits for numbers. Never write golidee.com, GOLIDE or any brand or
web address unless the scene's own words say it (owner 2026-12-17: "golidee.com was almost in every block")."""


def _pick_schema() -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "required": ["picks"], "properties": {"picks": {
        "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["scene", "shot", "next", "why"],
                                   "properties": {"scene": {"type": "integer"}, "shot": {"type": "string"},
                                                  "next": {"type": "array", "items": {"type": "string"}},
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


GOLI_SHARE = 0.10            # long video: Goli on screen as the picture at most 10% of the time (owner 2026-12-16)


def _goli_long() -> dict[str, Any]:
    try:
        cfg = json.loads((Path(__file__).resolve().parents[3] / "config" / "edit-engine.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    return {"middle_max": 1, "beside_shots": True, **(cfg.get("goli_long") or {})}


def story_ends(edit: dict[str, Any]) -> bool:
    """Owner 2026-12-24 ("opening the same every time, that is spam/automated look"): a long video opens and closes on a
    picture of its own story, not in Goli's studio. edit-engine.json story_ends; an edit's own "story_ends" wins (trials)."""
    if edit.get("format") == "short":
        return False
    if "story_ends" in edit:
        return bool(edit["story_ends"])
    try:
        cfg = json.loads((Path(__file__).resolve().parents[3] / "config" / "edit-engine.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool((cfg.get("story_ends") or {}).get("long"))


def protected(edit: dict[str, Any]) -> set[int]:
    """The Goli moments that stay (owner 2026-12-16, "Goli is just the explainer"): long video: the opening hook, the
    first Goli beat after each chapter card, the close (the last Goli beats and the follow ask); Short: only the close."""
    scenes = edit["scenes"]
    keep: set[int] = set()
    goli = [i for i, s in enumerate(scenes) if s.get("type") == "host" and not (s.get("data") or {}).get("takes_shot")]
    end = max((float(s["start"]) + float(s["duration"]) for s in scenes), default=0.0)
    close_from = end - (6.0 if edit.get("format") == "short" else 10.0)
    own = story_ends(edit)
    if not own:
        keep |= {i for i in goli if float(scenes[i]["start"]) >= close_from}
    keep |= {i for i, s in enumerate(scenes) if s.get("type") == "follow_cta"}
    if own:                  # his studio is one short signature, placed by the engine (scene_writer.signature)
        return keep | {i for i in goli if (scenes[i].get("data") or {}).get("signature")}
    if edit.get("format") != "short":
        keep |= set(goli[:1]) if goli and float(scenes[goli[0]]["start"]) < 2.5 else set()   # the opening hook
        # owner 2026-12-22 ("limit Goli clips"): between the opening and the close, at most middle_max studio beats:
        # the first beats after chapter cards, in order
        middle = int(_goli_long()["middle_max"])
        for i, s in enumerate(scenes):
            if middle <= 0:
                break
            if s.get("type") == "chapter_card":
                nxt = next((j for j in goli if j > i), None)
                if nxt is not None and nxt not in keep and float(scenes[nxt]["start"]) < close_from:
                    keep.add(nxt)
                    middle -= 1
    return keep


def premium_kept(edit: dict[str, Any]) -> set[int]:
    """The 3D showcases that stay: the longest ones, at most 2 on a long video and 1 on a Short."""
    three = [i for i, s in enumerate(edit["scenes"]) if s.get("type") in PREMIUM
             and not (s.get("data") or {}).get("takes_shot")]
    n = PREMIUM_MAX["short" if edit.get("format") == "short" else "long"]
    return set(sorted(three, key=lambda i: -float(edit["scenes"][i]["duration"]))[:n])


def candidates(edit: dict[str, Any], lines: list[Any]) -> list[dict[str, Any]]:
    keep = protected(edit) | premium_kept(edit)
    out = []
    why: dict[str, int] = {}
    for i, s in enumerate(edit["scenes"]):
        reason = ("kept for Goli or 3D" if i in keep else "proof block" if s.get("type") in PROOF
                  else "under 0.8 s" if float(s.get("duration", 0)) < 0.8
                  else "already a shot" if (s.get("data") or {}).get("shotcraft")
                  else "Goli beside a block" if s.get("type") == "host"
                  and (s.get("data") or {}).get("place") in ("corner", "side") else "")
        said = "" if reason else spoken(s, lines).strip()
        if not reason and not said:
            reason = "nothing said"
        if reason:
            why[f"{s.get('type')}: {reason}"] = why.get(f"{s.get('type')}: {reason}", 0) + 1
            continue
        out.append({"scene": i, "type": s["type"], "frames": int(round(float(s["duration"]) * FPS)), "said": said})
    print(json.dumps({"status": "shotkit_candidates", "scenes": len(edit["scenes"]), "candidates": len(out),
                      "skipped": why}))
    return out


MERGE_HOLD = 4.0             # a shot that has held this long may end at the next full stop
MERGE_LONGEST = 10.0         # ... and stops growing past this many seconds,
MERGE_FINISH = 13.0          # ... unless the next beat finishes its sentence within this
MERGE_SHORTEST = 2.5         # a shot shorter than this joins the one next to it
MERGE_SENTENCES = 3


def merge_beats(edit: dict[str, Any], lines: list[Any], rows: set[int] | None = None) -> list[dict[str, Any]]:
    """Owner 2026-12-17 ("cutting the repo transitions and motion graphics before they are done"): one shot covers 1 to
    3 whole sentences. Neighbouring beats that would each take a shot (`rows`) become one beat; it ends at a full stop
    once it has held MERGE_HOLD seconds. Everything else (real pages, chapter cards, 3D, Goli's own moments) is never
    merged into. Returns the beats left, in order."""
    if rows is None:
        rows = {c["scene"] for c in candidates(edit, lines)}
    stops = [float(line.end) for line in lines if str(line.text).rstrip(" \"')").endswith((".", "!", "?"))]
    scenes = edit["scenes"]
    end = lambda s: float(s["start"]) + float(s["duration"])
    at_stop = lambda t: any(abs(x - t) <= 0.35 for x in stops)
    count = lambda a, b: sum(1 for t in stops if a + 0.15 < t <= b + 0.15)

    def join(a: dict[str, Any], b: dict[str, Any]) -> None:
        shift = float(b["start"]) - float(a["start"])
        data = a.setdefault("data", {})
        data["cues"] = list(data.get("cues") or []) + [
            {**c, "start": round(float(c["start"]) + shift, 3)} for c in (b.get("data") or {}).get("cues") or []]
        data["_was"] = (data.get("_was") or [a["type"]]) + [b["type"]]
        a["duration"] = round(end(b) - float(a["start"]), 3)
        data["takes_shot"] = True               # merged for a shot: never counted as a 3D showcase or a Goli moment

    out: list[dict[str, Any]] = []
    runs: list[list[dict[str, Any]]] = []       # beats that touch each other, with nothing of another kind between
    open_ = None
    for i in sorted(range(len(scenes)), key=lambda i: float(scenes[i]["start"])):
        s = scenes[i]
        if i not in rows:
            if s.get("type") != "host" or (s.get("data") or {}).get("place") not in ("corner", "side"):
                open_ = None                    # a real page, a number or Goli's moment: the next shot starts after it
            out.append(s)
            continue
        if open_ is not None and abs(float(s["start"]) - end(open_)) <= 0.1:
            a, b = float(open_["start"]), end(open_)
            whole = at_stop(b) and (b - a >= MERGE_HOLD or count(a, b) >= MERGE_SENTENCES)
            length = end(s) - a
            if not whole and (length <= MERGE_LONGEST or (length <= MERGE_FINISH and at_stop(end(s)))):
                join(open_, s)
                continue
            runs[-1].append(s)
        else:
            runs.append([s])
        out.append(s)
        open_ = s
    left = []
    for run in runs:                            # a sliver joins its shorter neighbour of the same run
        k = 0
        while k < len(run):
            if float(run[k]["duration"]) >= MERGE_SHORTEST or len(run) == 1:
                k += 1
                continue
            near = [j for j in (k - 1, k + 1) if 0 <= j < len(run)]
            j = min(near, key=lambda j: float(run[j]["duration"]))
            first, second = run[min(j, k)], run[max(j, k)]
            join(first, second)
            run.remove(second)
            out = [s for s in out if s is not second]
            k = 0
        left += run
    edit["scenes"] = out
    print(json.dumps({"status": "shotkit_merged", "before": len(rows), "after": len(left),
                      "seconds": [round(float(s["duration"]), 1) for s in left]}))
    return left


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


def _words(plan: list[dict[str, Any]], shots: dict[str, dict[str, Any]], title: str, ask) -> list[dict[str, Any]]:
    """Our texts for each planned shot (one call); a plan row whose count does not match is dropped."""
    if not plan:
        return []
    asked = [{"scene": p["scene"], "said": p["said"], "shot": p["shot"], "sample_texts": shots[p["shot"]]["words"]}
             for p in plan]
    texts: dict[int, list] = {}
    for k in range(0, len(asked), 20):        # in parts of 20 shots, like the picks (2026-12-22)
        part = asked[k:k + 20]
        answer = ask(WORDS_TEXT, json.dumps({"title": title, "shots": part}, ensure_ascii=False), _words_schema(),
                     min(32000, 2000 + 700 * len(part)), f"shotkit-words-{k // 20}") or {}
        for a in answer.get("shots") or []:
            if isinstance(a, dict) and isinstance(a.get("texts"), list):
                texts[int(a["scene"])] = a["texts"]
    out = []
    for p in plan:
        t = texts.get(p["scene"])
        need = len(shots[p["shot"]]["words"])
        if t and len(t) != need:
            # 2026-12-17 (part 6: 16 shots lost to a count off by one or two): extra texts are cut; missing ones stay
            # empty rather than showing the repo's sample words, and the screen check still reads the result
            print(json.dumps({"status": "shotkit_words_fitted", "scene": p["scene"], "shot": p["shot"], "got": len(t), "need": need}))
            t = (list(t) + [""] * need)[:need]
        if t:
            out.append({**p, "texts": [str(x) for x in t]})
        else:
            print(json.dumps({"status": "shotkit_words_missing", "scene": p["scene"], "shot": p["shot"]}))
    return out


def _repick(rows: list[dict[str, Any]], shots: dict[str, dict[str, Any]], title: str, ask,
            edit: dict[str, Any]) -> list[dict[str, Any]]:
    """New first choices and spares for scenes whose shots were all refused, from the shots still allowed."""
    library = [{"shot": s["id"], "group": s["group"], "frames": s["frames"], "one_line": s["one_line"],
                "use_when": s["use_when"][:160], "texts": len(s["words"])} for s in shots.values()]
    scenes = [{"scene": r["scene"], "type": "host", "frames": int(round(float(edit["scenes"][r["scene"]]["duration"]) * FPS))
               if r["scene"] < len(edit["scenes"]) else 90, "said": r.get("said", "")} for r in rows]
    answer = (ask(PICK_TEXT, json.dumps({"title": title, "format": edit.get("format"), "scenes": scenes,
                                         "library": library, "already": []}, ensure_ascii=False),
                  _pick_schema(), 6000 + 150 * len(scenes), "shotkit-repick") or {}).get("picks") or []
    by = {r["scene"]: r for r in rows}
    out = []
    for g in answer:
        if isinstance(g, dict) and g.get("scene") in by and g.get("shot") in shots:
            out.append({**by[g["scene"]], "shot": g["shot"],
                        "next": [n for n in g.get("next") or [] if n in shots and n != g["shot"]][:2]})
            by.pop(g["scene"])
    print(json.dumps({"status": "shotkit_repick", "asked": len(rows), "given": len(out)}))
    return out


def direct(edit: dict[str, Any], lines: list[Any], title: str,
           ask: Callable[[str, str, dict[str, Any], int, str], Any]) -> list[dict[str, Any]]:
    """Which shot (and two spares) for every candidate scene; then our words for the first choices. Scenes the first
    call skipped are asked once more. Returns [{scene, shot, next, said, texts}]."""
    scenes = candidates(edit, lines)
    if not scenes:
        return []
    shots = {s["id"]: s for s in catalog()}
    library = [{"shot": s["id"], "group": s["group"], "frames": s["frames"], "one_line": s["one_line"],
                "use_when": s["use_when"][:160], "texts": len(s["words"])} for s in shots.values()]
    by_scene = {c["scene"]: c for c in scenes}
    picks: list[dict[str, Any]] = []
    todo = scenes
    for round_ in range(2):
        got = []
        # 2026-12-22: asked in parts of 20 scenes (78 in one answer ran past the token limit and came back empty)
        for k in range(0, len(todo), 20):
            part = todo[k:k + 20]
            content = json.dumps({"title": title, "format": edit.get("format"), "scenes": part, "library": library,
                                  "already": [{"scene": p["scene"], "shot": p["shot"]} for p in picks + got]},
                                 ensure_ascii=False)
            answer = (ask(PICK_TEXT, content, _pick_schema(), 6000 + 150 * len(part),
                          f"shotkit-pick-{round_}-{k // 20}") or {}).get("picks") or []
            got += [g for g in answer if isinstance(g, dict)]
        before = picks + [g for g in got if g.get("scene") in {t["scene"] for t in todo}]
        picks = check_picks(before, scenes, shots)
        print(json.dumps({"status": "shotkit_picks", "round": round_, "asked": len(todo), "answered": len(got),
                          "kept": len(picks), "unknown_shots": sorted({str(g.get("shot")) for g in got
                                                                         if g.get("shot") not in shots})[:8]}))
        done = {p["scene"] for p in picks}
        todo = [c for c in scenes if c["scene"] not in done]
        if not todo:
            break
    plan = [{"scene": p["scene"], "shot": p["shot"], "why": p.get("why", ""), "said": by_scene[p["scene"]]["said"],
             "next": [n for n in p.get("next") or [] if n in shots and n != p["shot"]][:2]} for p in picks]
    return _words(plan, shots, title, ask)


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
    if "golidee" in found.replace(" ", "") and "golidee" not in ours_n.replace(" ", ""):
        problems.append("golidee.com not said")
    for w in REPO_WORDS:
        if w in found.replace(" ", "-") or w in found:
            problems.append(f"repo name {w}")
    for t in sample:
        k = norm(t).strip()
        if len(k) >= 6 and not k.isdigit() and k in found and k not in ours_n:
            problems.append(f"sample text {t!r}")
    return problems


def _render_round(plan: list[dict[str, Any]], edit: dict[str, Any], look: str, work: Path, browser: str | None,
                  tag: str) -> dict[int, Path]:
    """Every planned shot in ONE Remotion render (a Series of the variants), then cut into its scene's clip."""
    shots = {s["id"]: s for s in catalog()}
    variants, frames, scene_of = [], {}, {}
    for p in plan:
        n = f"{tag}{p['scene']}"
        try:
            v = variant(shots[p["shot"]], p["texts"], look, n)
        except (ValueError, KeyError, subprocess.SubprocessError) as error:
            print(json.dumps({"status": "shotkit_variant_failed", "shot": p["shot"], "error": str(error)[:200]}))
            continue
        need = int(round(float(edit["scenes"][p["scene"]]["duration"]) * FPS))
        frames[v["id"]] = max(need, min(v["frames"], need + 15), 12)
        variants.append(v)
        scene_of[v["id"]] = p
    if not variants:
        return {}
    reel = reel_render(variants, frames, work / f"reel-{tag}.mp4", browser)
    out, at = {}, 0
    for v in variants:
        clip = (work / f"{v['id']}.mp4").resolve()
        if reel:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at / FPS:.4f}", "-i", str(reel), "-t",
                            f"{frames[v['id']] / FPS:.4f}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                            "-pix_fmt", "yuv420p", str(clip)], check=False)
        at += frames[v["id"]]
        if clip.exists() and clip.stat().st_size > 1000:
            out[scene_of[v["id"]]["scene"]] = clip
    return out


def reel_render(variants: list[dict[str, Any]], frames: dict[str, int], out: Path, browser: str | None) -> Path | None:
    """Remotion joins the shots: one composition plays every variant one after another (one browser, one pass)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    entry(variants, frames)
    build = REMOTION / "build-shotkit"
    subprocess.run(["npx", "remotion", "bundle", "src/shotkit-index.tsx", f"--out-dir={build}", "--log=error"],
                   cwd=REMOTION, check=True, timeout=900)
    extra = [f"--browser-executable={browser}"] if browser else []
    try:
        subprocess.run(["npx", "remotion", "render", str(build), "reel", str(out.resolve()), "--log=error", "--muted",
                        "--crf=16", *extra], cwd=REMOTION, check=True, timeout=7200)
        return out
    except (subprocess.SubprocessError, OSError) as error:
        print(json.dumps({"status": "shotkit_reel_failed", "error": str(error)[:300]}))
        return None


def apply_to_edit(edit: dict[str, Any], folder: Path, plan: list[dict[str, Any]], browser: str | None = None,
                  ask: Callable | None = None, title: str = "") -> int:
    """Each planned scene becomes its shot. A shot refused by the screen check is made again from the director's next
    choice (its words written in one more call when `ask` is given). Then Goli is kept to his moments: on a long
    video the shots fill the frame and Goli beside them steps out; a Goli scene before a shot shows that shot on his TV
    and the shot comes in by diving into it."""
    if not plan:
        raise RuntimeError("the shot director gave no repo shots: the video is not made without them")
    from .shotcraft import SCHEMES, pick_look
    look = edit.setdefault("look_scheme", pick_look(edit))
    shots = {s["id"]: s for s in catalog()}
    work = Path(folder) / "shotkit"
    prepare([t for p in plan for t in p["texts"] if 8 <= len(t) <= 48])
    done: dict[int, tuple[Path, dict[str, Any]]] = {}
    # a saved plan may name shots that are no longer offered: their spares step in (new words), else the director
    # picks again for those scenes
    rows, moved, gone = [], [], []
    for p in plan:
        nxt = [n for n in p.get("next") or [] if n in shots]
        if p.get("shot") in shots:
            rows.append(p)
        elif nxt:
            moved.append({**p, "shot": nxt[0], "next": nxt[1:]})
        else:
            gone.append(p)
    if moved or gone:
        if ask is None:
            raise RuntimeError("the saved shot plan names shots that are no longer offered")
        rows += _words(moved + (_repick(gone, shots, title, ask, edit) if gone else []), shots, title, ask)
    bad: set[str] = set()                   # shots refused in this video: never picked again for it
    for round_ in range(5):
        made = _render_round(rows, edit, look, work, browser, f"r{round_}x")
        refused = []
        for p in rows:
            clip = made.get(p["scene"])
            problems = ["not made"] if not clip else []
            if clip:
                try:
                    problems = screen_problems(_ocr(clip), p.get("said", ""), p["texts"], shots[p["shot"]]["words"])
                except Exception as error:  # noqa: BLE001 - no reader: the shot is still shown
                    print(json.dumps({"status": "shotkit_ocr_failed", "error": str(error)[:200]}))
            if problems:
                print(json.dumps({"status": "shotkit_refused", "shot": p["shot"], "scene": p["scene"], "why": problems[:5]}))
                bad.add(p["shot"])
                nxt = [n for n in p.get("next") or [] if n not in bad]
                refused.append({**p, "shot": nxt[0], "next": nxt[1:]} if nxt else {**p, "shot": None})
            else:
                done[p["scene"]] = (clip, p)
        if not refused or ask is None:
            break
        # 2026-12-22: a scene whose spares are all used is given to the director again, with every shot refused in
        # this video left out of the library, so each scene ends with a repo shot
        spent = [r for r in refused if not r["shot"]]
        again = _repick(spent, {k: v for k, v in shots.items() if k not in bad}, title, ask, edit) if spent else []
        rows = _words([r for r in refused if r["shot"]] + again, shots, title, ask)
        if not rows:
            break
    long = edit.get("format") != "short"
    beside = long and bool(_goli_long()["beside_shots"])
    # Goli's mouth over the whole video, taken from his beats before they turn into shots (he stands beside them)
    edit["_voice_cues"] = sorted(
        ({"start": float(s["start"]) + float(c["start"]), "value": c["value"]}
         for s in edit["scenes"] if s.get("type") == "host" for c in ((s.get("data") or {}).get("cues") or [])),
        key=lambda c: c["start"])
    for i, (clip, p) in done.items():
        sc = edit["scenes"][i]
        sc["type"] = "recipe_clip"
        sc["in"] = "push"
        sc["data"] = {"video": str(clip), "size": [1920, 1080], "events": [], "frame": SCHEMES.get(look),
                      "shotcraft": p["shot"], "full": long and not beside, "big": beside}
    # owner 2026-12-22: "There is no fall back, there is only one way: repos. If it fails, it fails." A scene that should
    # be a repo shot and is not stops the video; Goli never fills in for a missing shot.
    wanted = {p["scene"] for p in plan}
    missing = sorted(wanted - set(done))
    if not plan or missing:
        raise RuntimeError(f"repo shots missing for {len(missing) if plan else 'all'} scenes"
                           f"{(' ' + str(missing[:12])) if missing else ''}: the video is not made without them")
    goli_minimal(edit, done)
    return len(done)


def goli_minimal(edit: dict[str, Any], done: dict[int, tuple[Path, dict[str, Any]]]) -> None:
    """Long video: Goli beside a full-frame shot steps out; a Goli scene right before a shot has that shot on his TV
    (a still of it, camera on the screen) and the shot dives in from the TV."""
    scenes = edit["scenes"]
    if edit.get("format") != "short":
        full = [(float(s["start"]), float(s["start"]) + float(s["duration"])) for s in scenes
                if s.get("type") == "recipe_clip" and (s.get("data") or {}).get("full")]
        def covered(s):
            a, b = float(s["start"]), float(s["start"]) + float(s["duration"])
            return sum(max(0.0, min(b, y) - max(a, x)) for x, y in full) > 0.3
        # owner 2026-12-17: no small Goli over a shot, whatever his place (corner, side, pip)
        edit["scenes"] = scenes = [s for s in scenes if not (s.get("type") == "host" and (s.get("data") or {}).get("place")
                                                              != "studio" and covered(s))]
        # owner 2026-12-22 ("like the Shorts"): the shots play in a large frame and Goli stands beside them, one
        # standing Goli per run of shots (no popping in and out between them), his mouth on the voice
        big = sorted(((float(s["start"]), float(s["start"]) + float(s["duration"])) for s in scenes
                      if s.get("type") == "recipe_clip" and (s.get("data") or {}).get("big")))
        runs: list[list[float]] = []
        for a, b in big:
            if runs and a - runs[-1][1] < 0.35:
                runs[-1][1] = max(runs[-1][1], b)
            else:
                runs.append([a, b])
        cues = edit.pop("_voice_cues", [])
        for a, b in runs:
            if b - a < 1.0:
                continue
            scenes.append({"type": "host", "start": round(a, 3), "duration": round(b - a, 3), "data": {
                "place": "side", "cues": [{"start": round(c["start"] - a, 3), "value": c["value"]} for c in cues
                                          if a <= c["start"] < b],
                "poses": [{"pose": "talk", "at": 0}, {"pose": "point_left", "at": 0.5}]}})
        scenes.sort(key=lambda s: float(s["start"]))
    for k, s in enumerate(scenes[:-1]):
        nxt = scenes[k + 1]
        if s.get("type") != "host" or (s.get("data") or {}).get("place") != "studio" or nxt.get("type") != "recipe_clip" \
                or not (nxt.get("data") or {}).get("shotcraft"):
            continue
        still = Path(str(nxt["data"]["video"])).with_suffix(".tv.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.8", "-i", str(nxt["data"]["video"]), "-frames:v", "1",
                        str(still)], check=False)
        if still.exists():
            s["data"]["screen"] = str(still)     # his TV shows the coming shot; his own camera (and mouth) stay
            s["data"]["screen_kind"] = "page"
            nxt["in"] = "dive"


def goli_share(edit: dict[str, Any]) -> float:
    scenes = edit["scenes"]
    end = max((float(s["start"]) + float(s["duration"]) for s in scenes), default=0.0) or 1.0
    return sum(float(s["duration"]) for s in scenes if s.get("type") == "host"
               and (s.get("data") or {}).get("place") not in ("corner", "side")) / end
