"""The pictures of a video, WRITTEN scene by scene from the repos' own recipes (owner 2026-12-22, approved from stills).

Replaces the word swap of edit/shotkit.py when switched on. What stays: the script, the voice, the storyboard, real
pages, the thumbnail, the sound, posting. What changes: neighbouring beats merge into whole sentences (one shot covers 1
to 3 sentences and holds until its motion is done), and Claude Code, with the repos exactly as published, writes each
one as a Remotion scene for that line, the way the model videos are made (config/scene-edit-brief.md).

The writer opens web pages, so it runs on its own machines and holds no storage, Studio or social keys
(.github/workflows/scene-edit.yml). The production job hands the beats over in R2 and waits:

    scene-edit/<job>/job.json          the beats, their words and times      (production -> writer)
    scene-edit/<job>/voice.mp3         the voice                             (production -> writer)
    scene-edit/<job>/<beat>.mp4        one finished scene, no sound          (writer -> production)
    scene-edit/<job>/part-<i>.json     that part's notes and report
    scene-edit/<job>/failed.json       why it stopped

No fallback (owner 2026-12-22: "There is no fall back, there is only one way: repos. If fail, fail."): a missing scene
stops the video. Finished scenes are kept: a second run writes only the missing ones.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = "scene-edit.yml"
FPS = 30
PER_PART = 12                # beats one writer makes in one sitting
WAIT_MINUTES = 200
SIZE = {"long": [1920, 1080], "short": [1080, 1920]}
# where words and graphics may be, in pixels (x0, y0, x1, y1); Goli stands and the captions run outside it
CONTENT = {"long": [80, 70, 1300, 900], "short": [130, 230, 920, 1030]}
# real proof keeps its own block (owner 2026-12-17: real pages, real commands, 2 premium 3D); all the rest is written
REAL = {"browser_shot", "photo", "recipe_clip", "terminal", "keys_card", "walkthrough", "steps_on_page", "chapter_card",
        "follow_cta", "_exit"}
SHOWCASE = {"object3d", "hero3d"}
PLANNED = ("text", "quote", "source", "by", "value", "prefix", "suffix", "label", "items", "left", "right", "rows",
           "heading", "title", "prompt", "kind", "caption")


def switched_on(fmt: str, cfg: dict[str, Any]) -> bool:
    """config/edit-engine.json written_scenes.<format>, or GOLIDE_WRITTEN_SCENES=1 for one trial re-cut."""
    return os.environ.get("GOLIDE_WRITTEN_SCENES") == "1" or bool((cfg.get("written_scenes") or {}).get(fmt))


def rows(edit: dict[str, Any]) -> set[int]:
    """Every scene the writer makes: all but real proof, Goli's own moments and the 3D showcases."""
    from . import shotkit
    keep = shotkit.protected(edit)
    three = sorted((i for i, s in enumerate(edit["scenes"]) if s.get("type") in SHOWCASE),
                   key=lambda i: -float(edit["scenes"][i]["duration"]))
    keep |= set(three[:shotkit.PREMIUM_MAX["short" if edit.get("format") == "short" else "long"]])
    keep |= {i for i, s in enumerate(edit["scenes"]) if s.get("_recap")}     # the offer line's own 3D blocks
    return {i for i, s in enumerate(edit["scenes"]) if i not in keep and s.get("type") not in REAL
            and not (s.get("type") == "host" and (s.get("data") or {}).get("place") in ("corner", "side"))}


PAGES = {"browser_shot", "photo", "walkthrough", "steps_on_page"}
PAGE_MOST = 2                # the same page at most twice a video, whatever block shows it
PAGE_EVERY = 25.0            # real pages: one for every 25 s of the video at most (2026-12-25: 15 small pages in 4 minutes, too small to read)
KEY_SAID = re.compile(r"\b(press|hit|keys?|keyboard|shortcut|escape|esc|enter|tab|arrow|control|ctrl|shift|slash|backspace)\b", re.I)


def plan_rows(edit: dict[str, Any], lines: list[Any], missed: bool = False) -> list[tuple[float, float, dict[str, Any]]]:
    """The storyboard's picture plan with its times (missed: only the rows whose scene never came to show them)."""
    out = []
    for row in edit.get("plan_misses" if missed else "plan") or []:
        try:
            out.append((float(lines[int(row["first_line"])].start), float(lines[int(row["last_line"])].end), row))
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return out


def _around(words: list[dict[str, Any]], a: float, b: float) -> tuple[str, str]:
    """(the whole sentences spoken from a to b, the same with the sentence before them)."""
    sentences: list[list[dict[str, Any]]] = [[]]
    for w in words:
        sentences[-1].append(w)
        if re.search(r"[.!?][\"')\u201d]*$", str(w.get("word", w.get("text", "")))):
            sentences.append([])
    sentences = [s for s in sentences if s]
    hit = [i for i, s in enumerate(sentences) if float(s[0]["start"]) < b and float(s[-1].get("end", s[-1]["start"])) > a - 0.3]
    say = lambda some: " ".join(str(w.get("word", w.get("text", ""))) for i in some for w in sentences[i])
    if not hit:
        return "", ""
    return say(hit), say(([hit[0] - 1] if hit[0] else []) + hit)


def drop_misfit_pages(edit: dict[str, Any], words: list[dict[str, Any]], sources: list[dict[str, Any]],
                      lines: list[Any] | None = None) -> list[str]:
    """A real page or photo stays only where its own subject is said (2026-12-25: the App Store's front page played over
    seven lines, "go to golidee.com" too, only because it was the one page captured). A site's front page needs its name said;
    an article shares two words with the line, or its subject is named. The same page twice at most. Keycaps only where a key
    is said. A page on a line that still fails the storyboard check after its repairs goes too (owner 2026-12-25: a caught mistake
    never passes). What is dropped is written as a scene of what the picture plan asked for."""
    from urllib.parse import urlparse
    from .editor import _words_of
    pages = {str(p.get("url") or ""): p for p in sources}
    name_of = {Path(str(p.get(k) or "")).name: True for p in sources if p.get("person") for k in ("photo", "top", "full") if p.get(k)}
    used: dict[str, int] = {}
    shown: list[tuple[int, float, dict[str, Any], str]] = []
    failed = plan_rows(edit, lines or [], missed=True)
    dropped = []
    for s in edit["scenes"]:
        kind = s.get("type")
        if kind not in PAGES and kind != "keys_card":
            continue
        a, b = float(s["start"]), float(s["start"]) + float(s["duration"])
        said = " ".join(str(w.get("word", w.get("text", ""))) for w in words if a - 0.3 <= float(w["start"]) < b)
        # 2026-12-25 (the Dario Amodei Short lost 13 real pages): a block is only 2 seconds of a sentence. What counts is the whole
        # sentence it stands in, and for an article the sentence before it too ("the Pentagon ... So, you were banned")
        whole = _around(words, a, b)
        if kind == "keys_card":
            fits, name = bool(KEY_SAID.search(said)), "keys"
        else:
            url = str((s.get("data") or {}).get("url") or "")
            page, at = pages.get(url) or {}, urlparse(url)
            name, spoken, flat = at.netloc + at.path, _words_of(whole[0]), re.sub(r"[^a-z0-9]", "", whole[0].lower())
            names = [_words_of(page.get(k) or "") for k in ("product", "subject")]
            site = re.sub(r"[^a-z0-9]", "", at.netloc.lower().removeprefix("www.").rsplit(".", 1)[0].split(".")[-1])
            fits = any(n and n <= spoken for n in names) or (len(site) > 3 and site in flat)
            close = 9 if fits else len(_words_of(page.get("title") or "") & _words_of(whole[1]))       # how near the page is to the line
            if not fits and at.path.strip("/"):
                fits = close >= 2
            if page.get("person") or name_of.get(Path(str((s.get("data") or {}).get("image") or "")).name):
                continue                                   # the real person, placed by engine/people.py where he is spoken of
            if fits and kind != "photo":
                used[url] = used.get(url, 0) + 1
                fits = used[url] <= PAGE_MOST
        if kind in PAGES and any(min(b, y) - max(a, x) > 0.3 for x, y, _ in failed):
            fits = False
        if fits and kind in PAGES and kind != "photo":
            shown.append((close, a, s, f"{a:.1f}s {kind} {name}"))
        if not fits:
            dropped.append(f"{a:.1f}s {kind} {name}")
            s["type"], s["data"] = "kinetic_title", {}
            s.pop("_teach", None)
    length = max((float(s["start"]) + float(s["duration"]) for s in edit["scenes"]), default=0.0)
    for _, _, s, label in sorted(shown, key=lambda x: (x[0], -x[1]))[:max(0, len(shown) - max(4, int(length / PAGE_EVERY)))]:
        dropped.append(label + " (one page too many)")        # the ones furthest from their line go, the latest first
        s["type"], s["data"] = "kinetic_title", {}
        s.pop("_teach", None)
    if dropped:
        print(json.dumps({"status": "misfit_pages_written_instead", "scenes": dropped}))
    return dropped


SIGNATURE = (2.0, 3.3)       # Goli's studio, once a long video (owner 2026-12-24: "his signature, just few seconds, 2-3")
TURN = re.compile(r"^(but|so|now|and|wait|here's|that's|think|imagine|why|how|what|because|yet|still)\b", re.I)


def signature(edit: dict[str, Any], lines: list[Any], cues: list[dict[str, Any]], title: str = "") -> float | None:
    """Goli in his studio for one short line, at a place that differs per video: a line that turns or asks (the drawn
    pictures keep the lines with names and numbers), near a point drawn from the title. Returns its second; None when it is
    not wanted or already there."""
    from . import shotkit
    from .editor import _cues_between, _screen_words
    if not shotkit.story_ends(edit) or any((s.get("data") or {}).get("signature") for s in edit["scenes"]):
        return None
    scenes = edit["scenes"]
    todo = rows(edit)
    end = max(float(s["start"]) + float(s["duration"]) for s in scenes)
    runs: list[list[float]] = []                 # stretches the writer draws without a break
    for x, y in sorted((float(scenes[i]["start"]), float(scenes[i]["start"]) + float(scenes[i]["duration"])) for i in todo):
        if runs and x - runs[-1][1] <= 0.1:
            runs[-1][1] = max(runs[-1][1], y)
        else:
            runs.append([x, y])
    target = int(hashlib.sha256((title or str(end)).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF * 0.6 + 0.2
    whole = lambda k: k < 0 or str(lines[k].text).rstrip(" \"')").endswith((".", "!", "?"))
    best = None
    for i in range(len(lines)):
        for j in range(i, min(i + 4, len(lines) - 1)):
            a, b = float(lines[i].start), float(lines[j + 1].start)
            if b - a > SIGNATURE[1]:
                break
            run = next((r for r in runs if r[0] - 0.05 <= a and b <= r[1] + 0.05), None)
            if b - a < SIGNATURE[0] or run is None or not 0.12 * end <= a <= 0.85 * end:
                continue
            if any(0.05 < gap < shotkit.MERGE_SHORTEST for gap in (a - run[0], run[1] - b)):   # no sliver beside it
                continue
            said = " ".join(str(x.text) for x in lines[i:j + 1])
            named = len(re.findall(r"\d|(?<=[a-z,;] )[A-Z][a-z]", said))
            score = (3.0 * (whole(i - 1) and whole(j)) + 1.0 * bool(TURN.match(said)) + 1.0 * said.rstrip().endswith("?")
                     - 0.7 * min(named, 3) - 4.0 * abs(a / end - target))
            if best is None or score > best[0]:
                best = (score, a, b, said)
    if best is None:
        print(json.dumps({"status": "signature_none"}))
        return None
    _, a, b, said = best
    out = []
    for i, s in enumerate(scenes):
        x, y = float(s["start"]), float(s["start"]) + float(s["duration"])
        if i not in todo or y <= a or x >= b:
            out.append(s)
            continue
        for p, q in ((x, a), (b, y)):
            if q - p > 0.05:
                out.append({**s, "start": round(p, 3), "duration": round(q - p, 3), "data": dict(s.get("data") or {})})
    out.append({"type": "host", "start": round(a, 3), "duration": round(b - a, 3), "in": "cut", "data": {
        "place": "studio", "signature": True, "shot": "main", "poses": [{"pose": "talk", "at": 0}],
        "cues": _cues_between(cues, a, b), "words": _screen_words(said, lines, a, b),
        "punch": said.split()[-1].lower().strip(".,!?\"'")}})
    edit["scenes"] = sorted(out, key=lambda s: (float(s["start"]), s["type"] == "host"))
    print(json.dumps({"status": "signature", "at": round(a, 2), "seconds": round(b - a, 2), "said": said}))
    return a


def beats(edit: dict[str, Any], lines: list[Any], words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge the scenes into whole sentences, then what the writer needs for each: length, words with times, and what
    the storyboard planned to show there."""
    from . import shotkit
    todo = rows(edit)
    planned = [(float(edit["scenes"][i]["start"]), edit["scenes"][i]["type"],
                {k: v for k, v in (edit["scenes"][i].get("data") or {}).items() if k in PLANNED and v})
               for i in sorted(todo) if edit["scenes"][i]["type"] != "host"]
    left = shotkit.merge_beats(edit, lines, todo)
    asked = plan_rows(edit, lines)
    out = []
    for s in left:
        a, b = float(s["start"]), float(s["start"]) + float(s["duration"])
        said = [{"w": str(w.get("word", w.get("text", ""))), "at": round(float(w["start"]) - a, 2)}
                for w in words if a - 0.05 <= float(w["start"]) < b - 0.05]
        s["_beat"] = f"b{int(round(a * 100)):06d}"
        out.append({"id": s["_beat"], "start": round(a, 3), "seconds": round(b - a, 3),
                    "frames": max(1, round((b - a) * FPS)), "said": " ".join(w["w"] for w in said), "words": said,
                    "storyboard": [{"type": t, **d} for at, t, d in planned if a - 0.05 <= at < b - 0.05],
                    "plan": [{"named": r.get("named"), "show": r.get("proof")} for x, y, r in asked
                             if min(b, y) - max(a, x) > 0.3]})
    from .shotkit import story_ends
    if out and story_ends(edit):
        end = max(float(s["start"]) + float(s["duration"]) for s in edit["scenes"])
        if out[0]["start"] < 1.0:
            out[0]["role"] = "opening"
        if out[-1]["start"] + out[-1]["seconds"] > end - 1.0:
            out[-1]["role"] = "ending"
    return out


def cards(parts: int, repo: Path) -> list[list[str]]:
    """ShotCraft's recipe cards dealt out to the writers, group by group, so no two of them use the same one."""
    hands: list[list[str]] = [[] for _ in range(parts)]
    shots = repo / "references" / "shots"
    for group in sorted(p for p in shots.iterdir() if p.is_dir()):
        for k, card in enumerate(sorted(group.glob("*.md"))):
            hands[k % parts].append(f"{group.name}/{card.stem}")
    return hands


# ---- storage and the hand-over ------------------------------------------------------------------------------------

def _store():
    from ..storage.r2 import r2_store_from_environment
    store = r2_store_from_environment()
    if store is None:
        raise RuntimeError("written scenes: R2 storage is not configured")
    return store


def put(job: str, name: str, data: bytes, kind: str = "application/octet-stream") -> None:
    _store().put_object(f"scene-edit/{job}/{name}", data, kind)


def get(job: str, name: str) -> bytes | None:
    try:
        with urllib.request.urlopen(_store().resolve(f"r2://scene-edit/{job}/{name}", expires_seconds=900), timeout=300) as r:
            return r.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def drop(job: str, names: list[str]) -> None:
    """Hand-over files nobody needs any more; a file that is already gone is fine."""
    store = _store()
    for name in names:
        try:
            store.delete(f"r2://scene-edit/{job}/{name}")
        except (OSError, RuntimeError) as error:
            print(json.dumps({"status": "handover_not_deleted", "name": name, "error": str(error)[:120]}))


def job_of(production_id: str, payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
    return f"{production_id}-{hashlib.sha256(raw).hexdigest()[:10]}"


def start(job: str, parts: int) -> None:
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not repo or not token:
        raise RuntimeError("written scenes: GITHUB_REPOSITORY and GITHUB_TOKEN are needed to start the writer")
    body = json.dumps({"ref": os.environ.get("GITHUB_REF_NAME") or "main",
                       "inputs": {"job": job, "parts": json.dumps(list(range(parts)))}}).encode()
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW}/dispatches",
                                     data=body, method="POST", headers={"Authorization": f"Bearer {token}",
                                                                        "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=30):
        pass


def write(production_id: str, payload: dict[str, Any], voice: Path, folder: Path, wait_minutes: int = WAIT_MINUTES,
          poll_seconds: int = 60, extra: dict[str, Path] | None = None) -> dict[str, Path]:
    """Hand the beats to the writer and wait for every scene. Scenes already made for these same beats are kept.
    `extra`: files the writers need by name (his own footage, one clip a scene)."""
    job = job_of(production_id, payload)
    folder.mkdir(parents=True, exist_ok=True)
    clips: dict[str, Path] = {}

    def collect() -> list[str]:
        for b in payload["beats"]:
            if b["id"] not in clips:
                data = get(job, f"{b['id']}.mp4")
                if data:
                    clips[b["id"]] = folder / f"{b['id']}.mp4"
                    clips[b["id"]].write_bytes(data)
        return [b["id"] for b in payload["beats"] if b["id"] not in clips]

    missing = collect()
    if missing:
        put(job, "failed.json", b"{}", "application/json")
        put(job, "voice.mp3", voice.read_bytes(), "audio/mpeg")
        for name, path in (extra or {}).items():
            if any(name == f"footage-{i}.mp4" for i in missing):
                put(job, name, path.read_bytes(), "video/mp4")
            elif name.startswith("real-"):                       # the story's real pictures (engine/pictures.py)
                put(job, name, path.read_bytes(), "image/jpeg")
        put(job, "job.json", json.dumps({**payload, "todo": missing}, ensure_ascii=False).encode(), "application/json")
        parts = max(1, -(-len(missing) // PER_PART))
        start(job, parts)
        print(json.dumps({"status": "scenes_started", "job": job, "scenes": len(payload["beats"]), "to_write": len(missing),
                          "writers": parts}), flush=True)
        deadline = time.time() + wait_minutes * 60
        while missing and time.time() < deadline:
            time.sleep(poll_seconds)
            failed = get(job, "failed.json")
            missing = collect()
            if missing and failed and failed.strip() not in (b"", b"{}"):
                raise RuntimeError(f"the scene writer stopped with {len(missing)} of {len(payload['beats'])} scenes missing: "
                                   + failed.decode("utf-8", "replace")[:500])
        if missing:
            raise RuntimeError(f"written scenes missing after {wait_minutes} minutes: {missing[:12]}")
    print(json.dumps({"status": "scenes_ready", "job": job, "scenes": len(clips)}), flush=True)
    return clips


def reuse(production_id: str, payload: dict[str, Any], folder: Path) -> int:
    """The approved cut's own scenes for the lines that did not change: same moment, same length, same words."""
    log = folder / "beats.json"
    if not log.exists():
        return 0
    job, same = job_of(production_id, payload), lambda b: (b["id"], b["frames"], b["said"])
    before = {same(b) for b in json.loads(log.read_text(encoding="utf-8")).get("beats") or []}
    kept = [b["id"] for b in payload["beats"] if same(b) in before and (folder / f"{b['id']}.mp4").exists()]
    for i in kept:
        put(job, f"{i}.mp4", (folder / f"{i}.mp4").read_bytes(), "video/mp4")
    print(json.dumps({"status": "approved_scenes_kept", "kept": len(kept), "to_write": len(payload["beats"]) - len(kept)}))
    return len(kept)


def frames_of(clip: Path) -> int:
    raw = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                          "stream=nb_read_packets", "-of", "csv=p=0", str(clip)], capture_output=True, text=True).stdout
    return int(raw.strip().strip(",") or 0)


def _goli(a: float, b: float, cues: list[dict[str, Any]], stands: bool) -> dict[str, Any]:
    """The standing Goli beside what is on screen from a to b, his mouth on the voice. He acts from the words (auto: the
    live Goli's presenter, goli_live.js); the poses here are only for the flat Goli when the live one is switched off."""
    step = max(8.0, (b - a) / 8)               # at most 8 pose changes a run: each one is a full set of mouth layers
    poses = [{"pose": "explain" if k % 2 else "talk", "at": round(k * step, 2)} for k in range(1 + int(max(0.0, b - a - 2) // step))]
    return {"type": "host", "start": round(a, 3), "duration": round(b - a, 3), "in": "cut", "data": {
        "place": "side", "poses": poses, "auto": True, **({"stands": True} if stands else {}),
        "cues": [{**c, "start": round(float(c["start"]) - a, 3)} for c in cues if a <= float(c["start"]) < b]}}


def apply(edit: dict[str, Any], made: list[dict[str, Any]], clips: dict[str, Path], cues: list[dict[str, Any]]) -> int:
    """Each beat becomes its scene, full frame, with one standing Goli over every run of scenes. `cues` is the mouth over
    the whole voice."""
    want = {b["id"]: b for b in made}
    short = [i for i in want if i not in clips or frames_of(clips[i]) < want[i]["frames"] - 1]
    if short:
        raise RuntimeError(f"written scenes missing or too short: {short[:12]}: the video is not made without them")
    spans = []
    for s in edit["scenes"]:
        if s.get("_beat") in want:
            a = float(s["start"])
            s["type"], s["in"] = "recipe_clip", "cut"
            s["data"] = {"video": str(clips[s["_beat"]]), "size": SIZE[edit["format"]], "events": [], "shotcraft": "written",
                         "full": True, "written": True}
            spans.append((a, a + float(s["duration"])))
    out, stands = [], []
    for s in edit["scenes"]:                    # the small Golis: only what is not over a written scene stays
        if s.get("type") != "host" or (s.get("data") or {}).get("place") not in ("corner", "side"):
            out.append(s)
            continue
        left = [(float(s["start"]), float(s["start"]) + float(s["duration"]))]
        for x, y in spans:
            left = [q for a, b in left for q in ((a, min(b, x)), (max(a, y), b)) if q[1] - q[0] > 0.05]
        stands += left
    runs: list[list[float]] = []
    # real pages and photos stand on the same light stage: where he stood beside one he goes on standing as he is (never
    # over a chapter card, its words need the width); beside anything drawn for the dark set he is the engine's own Goli
    from .compose import LIGHT_BLOCKS
    beside, dark = [], []
    pages = sorted((float(s["start"]), float(s["start"]) + float(s["duration"])) for s in out
                   if s["type"] in LIGHT_BLOCKS - {"chapter_card"} and not s["data"].get("written"))
    other = [(float(s["start"]), float(s["start"]) + float(s["duration"])) for s in out
             if s["type"] not in LIGHT_BLOCKS and s["type"] != "host"]
    for a, b in stands:
        beside += [q for x, y in pages if (q := (max(a, x), min(b, y)))[1] - q[0] > 0.05]
        dark += [q for x, y in other if (q := (max(a, x), min(b, y)))[1] - q[0] >= 2.4]
    for a, b in sorted(spans + beside):         # one standing Goli through each unbroken run, no popping in and out
        if runs and a - runs[-1][1] < 0.1:
            runs[-1][1] = max(runs[-1][1], b)
        else:
            runs.append([a, b])
    edit["scenes"] = sorted(out + [_goli(a, b, cues, True) for a, b in runs] + [_goli(a, b, cues, False) for a, b in dark],
                            key=lambda s: (float(s["start"]), s["type"] == "host"))
    return len(spans)


def cut_at(edit: dict[str, Any], todo: list[dict[str, Any]], seconds: float) -> tuple[list[dict[str, Any]], float]:
    """A TRIAL of the opening only (owner 2026-12-22: "the test video should not be long"): the video up to the end of
    the last written scene that finishes within `seconds`."""
    kept = [b for b in todo if b["start"] + b["seconds"] <= seconds]
    if not kept:
        raise RuntimeError(f"no whole scene ends within {seconds} s")
    end = round(kept[-1]["start"] + kept[-1]["seconds"], 3)
    scenes = [s for s in edit["scenes"] if float(s["start"]) < end - 0.05]
    for s in scenes:
        s["duration"] = round(min(float(s["duration"]), end - float(s["start"])), 3)
    edit["scenes"], edit["duration"] = scenes, end
    edit["captions"] = [c for c in edit.get("captions") or [] if float(c["end"]) <= end + 0.3]
    for c in edit["captions"]:
        c["end"] = min(float(c["end"]), end)
    return kept, end


def make(edit: dict[str, Any], lines: list[Any], words: list[dict[str, Any]], voice: Path, folder: Path, title: str,
         production_id: str, cues: list[dict[str, Any]], until: float | None = None, deal: Any = None) -> int:
    from .shotcraft import pick_look
    fmt = edit["format"]
    look = edit.setdefault("look_scheme", pick_look(edit))
    log = folder / "sources" / "sources.json"
    pages = [p for f in (log, folder / "people.json") if f.exists() for p in json.loads(f.read_text(encoding="utf-8"))]
    drop_misfit_pages(edit, words, pages, lines)
    signature(edit, lines, cues, title)
    todo = beats(edit, lines, words)
    if until:
        todo, _ = cut_at(edit, todo, until)
    if not todo:
        raise RuntimeError("no beats for the scene writer: the video is not made without repo scenes")
    payload = {"title": title, "format": fmt, "size": SIZE[fmt], "content_box": CONTENT[fmt], "fps": FPS, "look": look,
               "beats": todo}
    (folder / "written").mkdir(parents=True, exist_ok=True)
    if deal:                                  # the real pictures, each on the scenes it shows; asked once, kept for a re-run
        dealt = folder / "written" / "real.json"
        known = json.loads(dealt.read_text(encoding="utf-8")) if dealt.exists() else None
        if known and known["ids"] == [b["id"] for b in todo]:
            for b in todo:
                if known["real"].get(b["id"]):
                    b["real"] = known["real"][b["id"]]
        else:
            deal(todo)
            dealt.write_text(json.dumps({"ids": [b["id"] for b in todo], "real": {b["id"]: b["real"] for b in todo if b.get("real")}},
                                        indent=1, ensure_ascii=False), encoding="utf-8")
    if (folder / "keep-scenes").exists():            # a touch of an approved cut (kept.recut): only the changed lines are written
        reuse(production_id, payload, folder / "written")
    (folder / "written" / "beats.json").write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    mp3 = folder / "written" / "voice.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), "-ac", "1", "-b:a", "96k", str(mp3)], check=True)
    real = {f"real-{r['file']}": folder / "real" / r["file"] for b in todo for r in b.get("real") or []}
    clips = write(production_id, payload, mp3, folder / "written", extra=real)
    return apply(edit, todo, clips, cues)


# ---- used by the workflow -----------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["fetch", "split", "deliver", "failed"])
    ap.add_argument("--job", default="")
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--parts", type=int, default=1)
    ap.add_argument("--folder", type=Path, default=Path("in"))
    ap.add_argument("--repo", type=Path, default=ROOT / ".cache/video-repos/video-shotcraft")
    ap.add_argument("--note", default="")
    a = ap.parse_args(argv)
    if a.action == "fetch":                    # storage -> the machine that hands the work to the writers
        a.folder.mkdir(parents=True, exist_ok=True)
        for name in ("job.json", "voice.mp3"):
            data = get(a.job, name)
            if not data:
                raise SystemExit(f"{name} of {a.job} is not in storage")
            (a.folder / name).write_bytes(data)
        job = json.loads((a.folder / "job.json").read_text(encoding="utf-8"))
        if job.get("brief") == "footage-edit-brief":       # his own video: one clip for every scene to write
            for i in job["todo"]:
                data = get(a.job, f"footage-{i}.mp4")
                if not data:
                    raise SystemExit(f"footage-{i}.mp4 of {a.job} is not in storage")
                (a.folder / f"footage-{i}.mp4").write_bytes(data)
        for name in sorted({r["file"] for b in job["beats"] if b["id"] in job["todo"] for r in b.get("real") or []}):
            data = get(a.job, f"real-{name}")
            if not data:
                raise SystemExit(f"real-{name} of {a.job} is not in storage")
            (a.folder / f"real-{name}").write_bytes(data)
    elif a.action == "split":                  # one writer's share, no storage needed
        data = json.loads((a.folder / "job.json").read_text(encoding="utf-8"))
        todo = data.pop("todo")
        size = -(-len(todo) // a.parts)
        mine = todo[a.part * size:(a.part + 1) * size]
        everything = data.pop("beats")
        data["beats"] = [b for b in everything if b["id"] in mine]
        data["whole_script"] = [{"id": b["id"], "said": b["said"]} for b in everything]
        data["your_cards"] = cards(a.parts, a.repo)[a.part]
        (a.folder / "scenes.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        for clip in a.folder.glob("footage-*.mp4"):        # the other writers' clips are not this one's
            if clip.stem.removeprefix("footage-") not in mine:
                clip.unlink()
        ours = {f"real-{r['file']}" for b in data["beats"] for r in b.get("real") or []}
        for picture in a.folder.glob("real-*.jpg"):
            if picture.name not in ours:
                picture.unlink()
        print(json.dumps({"part": a.part, "scenes": len(data["beats"]), "cards": len(data["your_cards"])}))
    elif a.action == "deliver":                # finished scenes -> storage (also when the writer stopped half way)
        made = sorted(a.folder.glob("b*.mp4"))
        for clip in made:
            put(a.job, clip.name, clip.read_bytes(), "video/mp4")
        try:                                   # each scene's own sound notes, kept with the scene
            notes = json.loads((a.folder / "report.json").read_text(encoding="utf-8")).get("scenes") or []
        except (OSError, ValueError, AttributeError):
            notes = []
        for n in notes:
            if isinstance(n, dict) and n.get("sounds") and re.fullmatch(r"b\d+", str(n.get("id"))):
                put(a.job, f"{n['id']}.json", json.dumps(n["sounds"]).encode(), "application/json")
        for extra in ("report.json", "sheet.jpg"):
            if (a.folder / extra).exists():
                put(a.job, f"part-{a.part}-{extra}", (a.folder / extra).read_bytes())
        print(json.dumps({"delivered": len(made)}))
    else:
        put(a.job, "failed.json", json.dumps({"error": a.note or "the scene writer failed"}).encode(), "application/json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
