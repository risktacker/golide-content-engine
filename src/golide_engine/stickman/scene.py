"""Puppet scenes inside Goli videos (owner 2026-11-17): a beat about people (a team, customers, a founder, a crowd)
is shown as one ReachMora shot, drawn by the kit's own engine (vendor/reachmora, unchanged), in a frame in the Goli
video. The storyboard writes the shot in the kit's own story.json format (references/story-format.md), so there
is no extra model call: the scene costs $0 beyond the storyboard the video already pays for.

The shot is checked with the kit's plan check and our collision check (stickman/collide.py). A shot that fails is
not sent back to a writer (that would cost money): the caller shows the free stand-in instead.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from . import longform

# shot kinds a single beat can use (owner 2026-11-17: no text cards; real people are real photos, not puppets)
# 2026-12-02: skyline too (the kit's establishing shot for a place or a time jump: "It's the year 2040")
KINDS = ("wide", "closeup", "walk", "crowd", "table", "versus", "icon", "map", "counter", "chart", "skyline")
DROP = ("s", "lower_third", "polaroid", "talk", "whip")


# owner 2026-12-07 ("that news block is coming on unrelated matter"): the table shot's paper is the document the
# line names; with no items the kit drew a newspaper on every table shot. The newspaper only on news lines.
DOC_WORDS = {
    "newspaper": ("news", "newspaper", "headline", "headlines", "report", "reported", "reports", "article", "press",
                  "journalist", "journalists", "front page", "story broke", "paper"),
    "letter": ("letter", "email", "mail", "message", "note", "memo", "notice", "warning"),
    "contract": ("contract", "deal", "agreement", "signed", "sign", "lawsuit", "court", "law", "ruling", "patent",
                 "terms", "license", "licence"),
    "receipt": ("receipt", "bill", "invoice", "charged", "fee", "fees", "price", "cost", "costs", "paid", "pay"),
    "photo": ("photo", "photos", "picture", "pictures", "camera", "filmed", "film", "footage", "video", "videos"),
    "cash": ("cash", "money", "dollars", "dollar", "payout", "won", "winnings", "salary", "profit", "million",
             "billion", "thousand"),
    "phone": ("phone", "phones", "smartphone", "app", "text", "texted", "call", "called", "buzzes", "notification"),
}


def doc_for(text: str) -> str | None:
    """The document a line names, the first one it names; None when it names none."""
    low = " " + " ".join(str(text or "").lower().replace("'", " ").split()) + " "
    best, at = None, 10 ** 9
    for kind, words in DOC_WORDS.items():
        for w in words:
            k = low.find(" " + w + " ")
            if 0 <= k < at:
                best, at = kind, k
    return best


def shot_from(doc: dict[str, Any], text: str | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """(cast, shot) from what the storyboard wrote: {"cast": {...}, "shot": {...}}. Raises ValueError when it is
    not a shot this scene can draw. With the line's `text`, a table shot is checked: its papers are what the line
    names (a newspaper only on a news line); a line that names no document is sent back for another shot."""
    cast = doc.get("cast") or {}
    shot = dict(doc.get("shot") or {})
    if not isinstance(cast, dict) or shot.get("kind", "wide") not in KINDS:
        raise ValueError(f"puppet shot kind {shot.get('kind')!r} is not one of {', '.join(KINDS)}")
    if shot.get("kind") == "table" and text is not None:
        named = doc_for(text)
        items = [dict(it) for it in (shot.get("items") or []) if isinstance(it, dict)]
        if not named:
            raise ValueError("a table shot shows a paper on a desk, but this line names no newspaper, letter, contract, "
                             "receipt, photo, cash or phone: show what the line is about (people in a room, a walk, "
                             "a map, a counter) or another block")
        if not items or any(it.get("type", "newspaper") == "newspaper" for it in items) and named != "newspaper":
            items = [dict(it, type=named) for it in items] or [{"type": named}]
        shot["items"] = items
    for key in DROP:
        shot.pop(key, None)
    for c in shot.get("chars") or []:
        c.pop("talk", None)                       # nobody's mouth talks: the voice tells it
    shot["labels"] = (shot.get("labels") or [])[:2]
    if shot.get("kind") == "versus":
        # owner 2026-12-01 ("subscription" and "never built" both landed on the right, the left side stood empty): a
        # versus card puts each side's own words over that side, and each side gets one of the cast when the
        # storyboard left it empty
        sides = [dict(shot.get(k) or {}) for k in ("left", "right")]
        labels = list(shot.get("labels") or [])
        for d in sides:
            if not d.get("title") and labels:
                lab = labels.pop(0)
                d["title"] = lab.get("text") if isinstance(lab, dict) else str(lab)
        free = [i for i in cast if i not in {d.get("who") for d in sides}]
        for d in sides:
            if not d.get("who") and free:
                d["who"] = free.pop(0)
        shot["left"], shot["right"] = sides
        shot["labels"] = labels
    if shot.get("kind") == "crowd":
        shot.pop("highlight", None)       # its ring can sit on the frame edge (seen 2026-11-17): no cut-off shapes
    used = {c.get("id") for c in shot.get("chars") or []} | {shot.get("who")} | \
        {(shot.get(side) or {}).get("who") for side in ("left", "right")} | {shot.get("highlight")}
    missing = sorted(i for i in used if i and i not in cast)
    if missing:
        raise ValueError(f"puppet shot uses characters not in its cast: {', '.join(missing)}")
    return cast, shot


def prepare(project: Path, text: str, words: list[dict[str, Any]], duration: float, doc: dict[str, Any]) -> None:
    """A one-shot ReachMora project: the beat's words as the script, their timing (seconds from the beat's start),
    a silent voice track of the beat's length (the video's own voice plays over it), and story.json."""
    cast, shot = shot_from(doc, text)
    project.mkdir(parents=True, exist_ok=True)
    script = longform.script_text(text)
    (project / "script.txt").write_text(script, encoding="utf-8")
    timing = longform.timing(script, [{"word": w["text"], "start": w["t"], "end": w["t"] + 0.25} for w in words], duration)
    (project / "timing.json").write_text(json.dumps(timing, indent=1, ensure_ascii=False), encoding="utf-8")
    n = len(timing["sentences"])
    shot["s"] = [0, n - 1] if n > 1 else [0]
    story = {"title": "scene", "mood": "calm", "cast": cast, "shots": [shot]}
    (project / "story.json").write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
    voice = project / "voice.wav"
    if not voice.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t",
                        f"{duration:.3f}", str(voice)], check=True)


def problems(project: Path) -> list[str]:
    """The kit's plan warnings plus our collision check, on real frames."""
    try:
        found = longform.warnings(longform.kit("plan", project, timeout=600))
    except RuntimeError as error:
        return [str(error)[-400:]]
    if found:
        return found
    return list(longform.collisions(project)["problems"])


def make(text: str, words: list[dict[str, Any]], duration: float, doc: dict[str, Any], project: Path,
         res: str | None = None) -> dict[str, Any] | None:
    """Prepare, check and render one puppet shot. Returns {video, size}, or {failed: the reason} (2026-12-02: the
    reason goes back to the storyboard repair)."""
    try:
        prepare(project, text, words, duration, doc)
    except (ValueError, RuntimeError, KeyError, TypeError) as error:
        print(json.dumps({"status": "puppet_unusable", "why": str(error)[:300]}))
        return {"failed": f"the shot cannot be read: {str(error)[:300]}"}
    found = problems(project)
    print(json.dumps({"status": "puppet_check", "ok": not found, "problems": found[:4]}))
    if found:
        return {"failed": "the kit's check: " + "; ".join(str(x)[-300:] for x in found[:3])}
    try:
        longform.kit("render", project, *(["--res", res] if res else []), timeout=1800)
    except RuntimeError as error:
        print(json.dumps({"status": "puppet_render_failed", "why": str(error)[-300:]}))
        return {"failed": f"the render failed: {str(error)[-300:]}"}
    video = project / "work" / "video.mp4"
    if not video.exists():
        return {"failed": "the render made no video"}
    return {"video": str(video), "size": [1280, 720] if res == "720" else [1920, 1080]}
