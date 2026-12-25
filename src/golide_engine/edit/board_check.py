"""The storyboard check (owner 2026-12-02, after the AI Utopia Short: "the fallback shouldn't even happen, that's a safe
backup, not an intended use... the doctor uses the API when it's deadly needed"; "I don't care about the cost here, I
need quality").

The storyboard is the intended video. Before anything is drawn, every row is checked against what its block needs:
the same checks the blocks run when they are made (a recipe's fill, a puppet shot, a 3D object, a metaphor, a page).
What can be put right from what the row already says is put right for free (a part list written as one string, a
close-up that forgot who it is on, a metaphor's items). Everything else goes back to the model with the exact reasons,
only those rows, and comes back checked again (up to REPAIR_ROUNDS). A block that still cannot be made after that gets
its stand-in (editor.stand_in), which is always a real picture or Goli in the studio, never an empty stage.

The opening is the hook: on a Short the first HOOK_SECONDS are never Goli with words only, they are a moving picture
of what is said.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REPAIR_ROUNDS = 3          # format repairs (before drawing)
MADE_ROUNDS = 2            # repairs of blocks that failed when drawn (the kit's own check)
HOOK_SECONDS = 8.0
# a padlock means locks, access, security. Owner 2026-12-02: "universal income... the storyboard described a lock pad"
UNLOCK_WORDS = ("lock", "locks", "locked", "unlock", "unlocks", "unlocked", "unlocking", "padlock", "access", "password",
                "passwords", "key", "keys", "secure", "security", "barrier", "barriers", "gate", "gated", "unblock",
                "blocked", "permission", "permissions", "open", "opens", "opened", "vault", "safe")
METAPHOR_NEEDS = {     # what each metaphor shows; a row without it draws an empty shape
    "scales": ("left", "right"), "transform": ("left", "right"), "funnel": ("items",), "stack": ("items",),
    "cycle": ("items",), "iceberg": ("items",), "gauge": ("value",), "unlock": ("label",), "magnify": ("label",),
}
ITEMS_MIN = {"funnel": 2, "stack": 2, "cycle": 3, "iceberg": 1}


def _said(lines, s: dict) -> str:
    try:
        return " ".join(str(lines[i].text) for i in range(int(s["first_line"]), int(s["last_line"]) + 1))
    except (KeyError, IndexError, TypeError, ValueError):
        return ""


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9']+", str(text).lower()))


def _parts_list(value: Any) -> Any:
    """A part list the model wrote as one string ("a: box ...; b: cyl ...") is the same list, one part per entry."""
    if isinstance(value, str) and ":" in value:
        return [p.strip() for p in re.split(r"[;\n]+", value) if p.strip()]
    return value


def free_fix(raw: dict[str, Any], notes: list[str] | None = None) -> int:
    """Put right, in place, what a row already says in the wrong shape. Returns how many fixes were made."""
    notes = notes if notes is not None else []
    fixed = 0
    for i, s in enumerate(raw.get("scenes") or []):
        if s.get("fill"):
            try:
                fill = json.loads(s["fill"])
            except (TypeError, ValueError):
                fill = None
            if isinstance(fill, dict):
                changed = False
                if "build" in fill and _parts_list(fill["build"]) is not fill["build"]:
                    fill["build"] = _parts_list(fill["build"])
                    changed = True
                for key in ("stops", "extras"):
                    for item in fill.get(key) or []:
                        if isinstance(item, dict) and "build" in item and _parts_list(item["build"]) is not item["build"]:
                            item["build"] = _parts_list(item["build"])
                            changed = True
                if changed:
                    s["fill"] = json.dumps(fill, ensure_ascii=False)
                    fixed += 1
                    notes.append(f"board row {i}: part list written as one string, split into parts")
        if s.get("puppet"):
            try:
                doc = json.loads(s["puppet"])
            except (TypeError, ValueError):
                doc = None
            shot = doc.get("shot") if isinstance(doc, dict) else None
            if isinstance(shot, dict) and shot.get("kind") == "closeup" and not shot.get("who"):
                # the kit's close-up is on ONE character (shot.who); the storyboard listed it under chars
                chars = [c for c in shot.get("chars") or [] if isinstance(c, dict) and c.get("id")]
                who = chars[0]["id"] if chars else next(iter(doc.get("cast") or {}), None)
                if who:
                    shot["who"] = who
                    for k in ("emotion", "pose", "face"):
                        if chars and chars[0].get(k) is not None and k not in shot:
                            shot[k] = chars[0][k]
                    s["puppet"] = json.dumps(doc, ensure_ascii=False)
                    fixed += 1
                    notes.append(f"board row {i}: close-up without who: on {who}")
    return fixed


def row_time(lines, s: dict) -> float:
    try:
        return float(lines[int(s["first_line"])].start)
    except (KeyError, IndexError, TypeError, ValueError):
        return 0.0


def row_end(lines, s: dict) -> float:
    try:
        return float(lines[int(s["last_line"])].end)
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return row_time(lines, s) + 3.0


def problems(raw: dict[str, Any], lines, fmt: str, looks: dict[str, Any], sources: list[dict],
             capture_dir: Path | None, edit: dict[str, Any] | None = None) -> dict[int, list[str]]:
    """Every row whose block cannot be made as written: {row index: [exact reasons]}. `edit` (editor.build's answer)
    adds what the build itself had to replace (its notes name the row)."""
    from . import editor, recipes
    from ..stickman import scene as puppet

    found: dict[int, list[str]] = {}

    def bad(i: int, why: str) -> None:
        found.setdefault(i, [])
        if why not in found[i]:
            found[i].append(why)

    rows = raw.get("scenes") or []
    used_metaphors: dict[str, int] = {}
    last_stat: float | None = None
    for i, s in enumerate(rows):
        kind = s.get("type")
        said = _said(lines, s)
        start = row_time(lines, s)
        if fmt == "short" and start < HOOK_SECONDS and kind in ("studio", "chapter") and int(s.get("first_line", 0)) < 3:
            bad(i, f"this is the hook (starts at {start:.1f} s): never Goli with words only; show a moving picture of "
                   f"what is said (a photo or page of the thing named, a 3D object, a recipe scene, puppets)")
        if kind in ("source", "photo", "walkthrough"):
            src = s.get("source")
            page = sources[src] if isinstance(src, int) and 0 <= src < len(sources) else None
            if not page:
                bad(i, f"source {src!r} is not one of the listed pages (0 to {len(sources) - 1})")
            elif kind == "photo" and not (page.get("photo") and capture_dir):
                bad(i, f"page {src} has no photo: pick a page marked photo: yes, or another block")
            elif kind != "photo" and not page.get("ok") and not page.get("picture_only"):
                bad(i, f"page {src} was not captured: pick a captured page or another block")
        elif kind == "stat" and not isinstance(s.get("value"), (int, float)):
            bad(i, "stat needs value as a number (the number said in the line)")
        elif kind == "stat":
            # the editor shows one number card in a Short and one a minute in a long video; any other became Goli with
            # words (the AI Utopia re-cut's "HIGH INCOME" card)
            if last_stat is not None and (fmt == "short" or start - last_stat < 60):
                bad(i, "only one number card " + ("in a Short" if fmt == "short" else "a minute") + ": show this number "
                       "another way (a puppet counter, a glass or white scene, a 3D object)")
            else:
                last_stat = start
        elif kind == "object3d":
            name = str(s.get("object3d") or "")
            if not name:
                bad(i, "object3d needs the thing's name")
            elif name not in editor.OBJECTS3D and not editor._hero_name(name) and len(s.get("parts3d") or []) < 2:
                bad(i, f"'{name}' is not a built model: give it 3 to 12 parts in parts3d")
            elif editor._object_unsaid(s, lines, start - 0.12, row_end(lines, s), [], [], i):
                bad(i, f"the words of this line never name '{name}': a 3D object only where the line names it")
        elif kind == "recipe":
            key = s.get("recipe")
            if key not in editor.RECIPE_KEYS:
                bad(i, f"recipe {key!r} is not a style (one of {', '.join(editor.RECIPE_KEYS)})")
            elif key not in looks.get("free", []) and not looks.get("paid", {}).get(key):
                allowed = [k for k in looks.get("free", []) if k in editor.RECIPE_KEYS]
                bad(i, f"the {key} style is not allowed in this video (allowed: {', '.join(allowed) or 'none'})")
            elif key in looks.get("free", []):
                try:
                    fill = json.loads(s.get("fill") or "")
                except (TypeError, ValueError):
                    fill = None
                if not isinstance(fill, dict):
                    bad(i, f"{key}: fill must be a JSON object string in the {key} format")
                else:
                    try:
                        recipes.fill_code(key, fill, 3.0)
                    except (ValueError, KeyError, TypeError) as error:
                        bad(i, f"{key} fill: {error}")
        elif kind == "puppets":
            if "puppets" not in looks.get("free", []):
                bad(i, "puppets are switched off for this video: use another block")
            else:
                try:
                    doc = json.loads(s.get("puppet") or "")
                    if not isinstance(doc, dict):
                        raise ValueError("puppet must be a JSON object {cast, shot}")
                    cast, shot = puppet.shot_from(doc, said)
                    if not cast:
                        raise ValueError("cast is empty")
                    if shot.get("kind") == "closeup" and not shot.get("who"):
                        raise ValueError("a closeup shot needs who (the one character it is on)")
                    if shot.get("kind") in ("wide", "walk", "crowd", "table") and not (shot.get("chars") or shot.get("who")):
                        raise ValueError(f"a {shot.get('kind')} shot needs chars (who stands where)")
                except (TypeError, ValueError) as error:
                    bad(i, f"puppet shot: {error}")
        elif kind == "metaphor":
            m = s.get("metaphor")
            if m not in editor.METAPHORS:
                bad(i, f"metaphor {m!r} is not one of {', '.join(editor.METAPHORS)}")
            else:
                if m in used_metaphors:
                    bad(i, f"{m} is already used in row {used_metaphors[m]}: never the same metaphor twice in a video; "
                           f"pick another that fits the meaning, or another block")
                used_metaphors.setdefault(m, i)
                for need in METAPHOR_NEEDS.get(m, ()):
                    v = s.get(need)
                    if need == "items" and len([x for x in v or [] if str(x).strip()]) < ITEMS_MIN.get(m, 1):
                        bad(i, f"{m} needs items ({ITEMS_MIN.get(m, 1)} at least) or it draws an empty shape")
                    elif need == "value" and not isinstance(v, (int, float)):
                        bad(i, f"{m} needs value 0-100")
                    elif need not in ("items", "value") and not str(v or "").strip():
                        bad(i, f"{m} needs {need}")
                if m == "unlock" and not (_words(said + " " + str(s.get("label") or "")) & set(UNLOCK_WORDS)):
                    bad(i, "unlock draws a PADLOCK: only for lines about locks, access, passwords or security; this "
                           "line is not, pick the metaphor or block that shows its real meaning")
    if edit:
        replaced = re.compile(r"^scene (\d+): .*(Goli says it|Goli and the TV instead|shown as words|unreadable|"
                              r"metaphor instead|Goli in the studio)")
        order = edit.get("rows") or []
        for note in edit.get("notes") or []:
            m = replaced.match(note)
            if m and int(m.group(1)) < len(order) and order[int(m.group(1))] is not None:
                i = order[int(m.group(1))]
                if rows[i].get("type") in ("studio", "follow", "chapter"):
                    continue
                bad(i, "the block could not be built: " + note.split(": ", 1)[1])
        # the picture plan's own promise (owner 2026-11-25): a sentence whose named thing is not on screen
        for miss in edit.get("plan_misses") or []:
            try:
                line = int(miss["first_line"])
            except (KeyError, TypeError, ValueError):
                continue
            i = next((j for j, r in enumerate(rows) if int(r.get("first_line", -1)) <= line <= int(r.get("last_line", -2))), None)
            if i is None or rows[i].get("type") in ("follow", "chapter") or rows[i].get("_person") is True:
                continue
            bad(i, f"your picture plan says this sentence shows \"{miss.get('named')}\", but its scene does not show "
                   f"it: build the scene from the plan row")
    return found


REPAIR_TEXT = """
REPAIR (owner 2026-12-02: "the fallback shouldn't even happen; I need quality"): you wrote this storyboard; the rows
below cannot be made as written, for the exact reasons given. Rewrite ONLY those rows so each one is made as intended:
the same sentence (keep first_line and last_line), the picture that sentence needs, every field in the exact format
its block asks for (read the formats above again). Keep the block when it fits and only fix its data; change the block
when the reason says it is not allowed or does not fit the meaning. Return one entry per row: {"row": its number,
"scene": the whole rewritten scene}.
"""

def repair_schema() -> dict[str, Any]:
    from . import editor
    return {"type": "object", "additionalProperties": False, "required": ["rows"], "properties": {
        "rows": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                            "required": ["row", "scene"],
                                            "properties": {"row": {"type": "integer"}, "scene": editor.SCENE}}}}}


def repair_request(base: str, raw: dict[str, Any], found: dict[int, list[str]], lines) -> str:
    out = [base, "\nTHE STORYBOARD YOU WROTE (row: scene):"]
    for i, s in enumerate(raw.get("scenes") or []):
        out.append(f"{i}: {json.dumps({k: v for k, v in s.items() if v not in (None, '', [], {})}, ensure_ascii=False)}")
    out.append("\nROWS TO REWRITE:")
    for i, why in sorted(found.items()):
        s = raw["scenes"][i]
        out.append(f"row {i} (lines {s.get('first_line')}-{s.get('last_line')}: \"{_said(lines, s)}\"):")
        out += [f"  - {w}" for w in why]
    return "\n".join(out)


def apply(raw: dict[str, Any], answer: dict[str, Any], found: dict[int, list[str]]) -> list[int]:
    """Put the rewritten rows in place (only rows that were asked for; their lines never move). Returns the rows
    replaced."""
    done = []
    for entry in answer.get("rows") or []:
        i = entry.get("row")
        scene = entry.get("scene")
        if not isinstance(i, int) or i not in found or not isinstance(scene, dict) or i >= len(raw["scenes"]):
            continue
        old = raw["scenes"][i]
        raw["scenes"][i] = dict(scene, first_line=old.get("first_line"), last_line=old.get("last_line"))
        done.append(i)
    return done
