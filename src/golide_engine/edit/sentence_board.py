"""The storyboard sentence by sentence (owner 2026-12-02: "the core is one. It reads the script, separates each
statement, then each statement per full stop is sent for storyboard, written per full stop, then everything is put
together. That way everything is separated and it never misses.").

Before this, "sentence by sentence" (3D Shorts 2026-11-24, the picture plan 2026-11-25) split the script but still
asked ONE call to write every sentence's scenes at once, in every block format at once: most rows came back in the
wrong shape. Now:

1. one call reads the whole script and writes only the picture plan, one row per sentence (what it names, the proof,
   the block);
2. every sentence is sent ON ITS OWN: its words, its plan row, the pages and photos, what the sentences before it
   already used; the call writes only that sentence's scenes;
3. each sentence's scenes are checked at once (edit/board_check.py) and only that sentence is written again, with the
   exact reasons, until it passes (SENTENCE_TRIES);
4. the sentences are put together in order: the storyboard (plan + scenes) the editor builds the video from.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

SENTENCE_TRIES = 3
_END = re.compile(r"[.!?…][\"')\]]*\s*$")

PLAN_ONLY = """
THIS CALL: write ONLY the picture plan (`plan`), one row for EACH sentence listed under SENTENCES, in that order,
with exactly the first_line and last_line given there. No scenes: each sentence's scenes are written next, one
sentence at a time, from your row.
"""

SENTENCE_TEXT = """
THIS CALL: write ONLY the scenes for ONE sentence, the one under WRITE NOW (its beats first_line..last_line, every beat
covered once, in order). Every scene shows what THIS sentence says, as its plan row decides; use the exact format of
its block (read the format for that block again before writing it). The other sentences are written in their own
calls: do not write them. Keep to the video's rules given what the sentences before already used (listed under
ALREADY IN THE VIDEO): never the same metaphor twice, never the same page shot or photo twice, never two scenes of the
same type in a row across the sentence boundary unless the plan needs it, one number card in a Short.
"""


def sentences(lines) -> list[tuple[int, int]]:
    """Beat ranges, one per sentence (a full stop, question or exclamation mark ends one; the last beat always does)."""
    out, start = [], 0
    for i, line in enumerate(lines):
        if _END.search(str(line.text).strip()) or i == len(lines) - 1:
            out.append((start, i))
            start = i + 1
    return out


def _text(lines, a: int, b: int) -> str:
    return " ".join(str(lines[i].text) for i in range(a, b + 1))


def _used(scenes: list[dict]) -> str:
    if not scenes:
        return "nothing yet"
    rows = []
    for s in scenes:
        bits = [str(s.get("type"))]
        for k in ("metaphor", "recipe", "object3d"):
            if s.get(k):
                bits.append(f"{k}={s[k]}")
        if s.get("source") is not None and s.get("type") in ("source", "photo", "walkthrough"):
            bits.append(f"page {s['source']}" + (f" shot {s['phrase']}" if s.get("phrase") is not None else ""))
        rows.append(f"lines {s.get('first_line')}-{s.get('last_line')}: " + ", ".join(bits))
    return "\n".join(rows)


def write(ask: Callable[[str, str, dict, int, str], dict], base: str, instructions: str, lines, fmt: str,
          looks: dict, sources: list[dict], capture_dir, log: Callable[[dict], None] = print) -> dict[str, Any]:
    """The storyboard, sentence by sentence. `ask(instructions, content, schema, max_tokens, stage)` makes one model
    call and returns its JSON value; `base` is editor.request(...) (the beats, pages, runs, chapters)."""
    from . import board_check, editor

    groups = sentences(lines)
    listing = "\n".join(f"{k}: lines {a}-{b}: {_text(lines, a, b)}" for k, (a, b) in enumerate(groups))
    plan_schema = {"type": "object", "additionalProperties": False, "required": ["plan"],
                   "properties": {"plan": {"type": "array", "items": editor.PLAN_ROW}}}
    got = ask(instructions + PLAN_ONLY, f"{base}\n\nSENTENCES\n{listing}", plan_schema,
              min(24000, 1500 + 260 * len(groups)), "edit-plan-rows")
    plan_rows = list(got.get("plan") or [])
    plan = []
    for k, (a, b) in enumerate(groups):     # the rows are the sentences given, whatever the call numbered them
        row = dict(plan_rows[k]) if k < len(plan_rows) and isinstance(plan_rows[k], dict) else {}
        row.setdefault("named", _text(lines, a, b))
        row.setdefault("proof", "")
        row.setdefault("block", "")
        row.setdefault("shot", "main")
        row.setdefault("goli", "none")
        row.setdefault("stage", "full")
        row.update(first_line=a, last_line=b)
        plan.append(row)
    plan_text = "\n".join(f"{k}: lines {r['first_line']}-{r['last_line']} named: {r['named']} | proof: {r['proof']} | "
                          f"block: {r['block']}" for k, r in enumerate(plan))
    scene_schema = {"type": "object", "additionalProperties": False, "required": ["scenes"],
                    "properties": {"scenes": {"type": "array", "items": editor.SCENE}}}
    scenes: list[dict] = []
    for k, (a, b) in enumerate(groups):
        reasons: list[str] = []
        mine: list[dict] = []
        for t in range(SENTENCE_TRIES):
            fix = ("\n\nYOUR LAST ANSWER FOR THIS SENTENCE COULD NOT BE MADE, for these exact reasons; write it again "
                   "so each is put right:\n" + "\n".join(f"- {r}" for r in reasons)) if reasons else ""
            content = (f"{base}\n\nPICTURE PLAN (one row per sentence)\n{plan_text}\n\nALREADY IN THE VIDEO (sentences "
                       f"before this one)\n{_used(scenes)}\n\nWRITE NOW: sentence {k}, lines {a}-{b}: "
                       f"\"{_text(lines, a, b)}\"\nits plan row: named: {plan[k]['named']} | proof: {plan[k]['proof']} | "
                       f"block: {plan[k]['block']}{fix}")
            got = ask(instructions + SENTENCE_TEXT, content, scene_schema, 6000 + 1200 * (b - a + 1),
                      f"edit-sentence-{k}-{t}")
            mine = []
            for s in got.get("scenes") or []:
                if not isinstance(s, dict):
                    continue
                f, l = int(s.get("first_line") or a), int(s.get("last_line") or b)
                f, l = max(a, min(b, f)), max(a, min(b, l))
                mine.append(dict(s, first_line=f, last_line=max(f, l)))
            mine.sort(key=lambda s: s["first_line"])
            if not mine:
                reasons = ["no scene was written for this sentence"]
                continue
            if mine[0]["first_line"] != a:
                mine[0]["first_line"] = a                  # the sentence is covered from its first beat
            trial = {"scenes": scenes + mine}
            board_check.free_fix(trial)
            mine = trial["scenes"][len(scenes):]
            found = board_check.problems(trial, lines, fmt, looks, sources, capture_dir)
            reasons = [w for i in range(len(scenes), len(trial["scenes"])) for w in found.get(i, [])]
            log({"status": "sentence_board", "sentence": k, "lines": [a, b], "try": t, "scenes": len(mine),
                 "problems": reasons})
            if not reasons:
                break
        scenes += mine
    return {"plan": plan, "scenes": scenes}
