"""The edit engine inside the daily production run (steps 1 to 5 of the 2026-11-11 plan).

Switched per format in config/edit-engine.json. When on, it replaces the drawn-illustration path
(visual plan, generated pictures, vector render) for that format; everything before (research,
script, the owner's recording) and after (thumbnail, metadata, upload) is unchanged.

Stages, each checkpointed like the rest of the run:
- sources-capture-v1: every research page opened, screenshotted, claims located, faces blurred.
- lipsync-v1: Goli's mouth cues from the recording.
- edit-plan-v1: the editor model call (one text call).
- render-edit-v1: HyperFrames render plus the audio mix.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]


def settings() -> dict[str, Any]:
    path = ROOT / "config/edit-engine.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def enabled(fmt: str, spec: dict[str, Any] | None = None) -> bool:
    """The owner's choice for this video (Studio: Video style) wins; otherwise the default for the format."""
    style = str((spec or {}).get("video_style") or "").lower()
    if style in ("goli", "illustration"):
        return style == "goli"
    return bool(settings().get(fmt))


def outfit_today(folder: Path | None = None) -> str:
    """Goli's kit for this production (owner 2026-11-25: each upload wears the next one, goli3d/kits.py): the kit the
    video was rendered in, so the thumbnail and the video always match; chosen now if the video has not picked it yet.
    Outside a production: the weekday's outfit."""
    from ..goli3d import kits
    if folder is not None:
        return kits.choose(folder, ROOT / "data" / "production-records")
    if os.environ.get("GOLIDE_KIT") in kits.KITS:
        return os.environ["GOLIDE_KIT"]
    from .mascot import outfit_for

    return outfit_for(datetime.now(ZoneInfo("Africa/Lusaka")).date())


def logo_tile_maker(folder: Path):
    """brand name -> path of a glossy 3D logo tile (Simple Icons, CC0), or None when unknown."""
    folder.mkdir(parents=True, exist_ok=True)

    def make(name: str) -> Path | None:
        from ..vector import logos, thumb_styles

        icon = logos.find(name)
        if not icon:
            return None
        target = folder / f"{logos.slug(name)}.png"
        if not target.exists():
            image = thumb_styles.render_tiles({"w": 520, "h": 520, "fov": 30, "dist": 9,
                                               "items": [thumb_styles._tile(icon, pos=[0, 0, 0], rot=[10, -18, 0], size=3.4)]})
            image.crop(image.getbbox()).save(target)
        return target

    return make


RECIPES_MOST = {"short": 10, "long": 24}       # recipe scenes drawn per video (config: recipes.most)
RECIPE_MINUTES = {"short": 40, "long": 100}   # drawing time for them per run (config: recipes.minutes)


def _key(*parts) -> str:
    """A made scene is cached by what it shows (2026-12-02): a row the repair rewrote is made again, an unchanged one
    is never drawn twice."""
    import hashlib
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:10]


def _allow_repair(production, spec: dict[str, Any], model: str, usage) -> None:
    """Owner 2026-12-02 ("I don't care about the cost here, I need quality"): a storyboard repair is never stopped by
    the job's own allowance; it is raised to what the job has spent plus the repair (the monthly ceiling still holds)."""
    try:
        budget = production.budget
        need = budget.tracker.estimate("openai", model, usage)
        budget.ensure_allocation(spec, "openai")
        spent = budget.tracker.provider_total(spec["id"], "openai")
        production.database.execute(
            "UPDATE budget_allocations SET allocated_usd=MAX(allocated_usd, ?) WHERE production_id=? AND provider='openai'",
            (round(spent + need + 0.05, 4), spec["id"]))
    except Exception as error:  # noqa: BLE001 - the reserve below still decides
        print(json.dumps({"status": "repair_allowance_unchanged", "error": str(error)[:200]}))


def _fail(failed: dict | None, sc: dict, why: str) -> None:
    if failed is not None and sc.get("_row") is not None:
        failed.setdefault(int(sc["_row"]), []).append(why)


def _stand_in(edit: dict[str, Any], sc: dict, what: str, ctx: dict | None) -> None:
    """Owner 2026-12-02: a block that still cannot be made takes its stand-in, which is always a picture (never
    removed: a removed block left Goli on an empty stage, the AI Utopia Short's black opening)."""
    from . import editor
    ctx = ctx or {}
    rep = editor.stand_in(sc, ctx.get("lines"), ctx.get("sources") or [], ctx.get("capture_dir"), ctx.get("cues"),
                          ctx.setdefault("used", set()), edit.get("look", "glass"))
    edit["scenes"][next(i for i, x in enumerate(edit["scenes"]) if x is sc)] = rep
    edit["notes"].append(f"{what} could not be made after its repairs: stand-in {rep.get('_stand_in', rep['type'])}")


def _recipes(production, spec: dict[str, Any], folder: Path, production_id: str, edit: dict[str, Any],
             text_model: str, failed: dict | None = None, final: bool = True, ctx: dict | None = None) -> None:
    """2026-11-17 (owner): every recipe scene the editor chose is made from its Futurepedia recipe, checked and
    rendered as a clip (edit/recipes.py). 2026-12-02 (owner: the fallback is a backup, not the plan): one that cannot
    be made is reported with its reason in `failed` (by storyboard row) so the storyboard is repaired and it is made
    again; only on the final round does it take its stand-in (editor.stand_in), never an empty stage."""
    from ..operations.costs import Usage
    from ..providers.openai_text import OpenAITextProvider
    from . import recipes

    conf = settings().get("recipes") or {}
    scenes = [s for s in edit["scenes"] if s["type"] == "recipe_clip"]
    if not scenes:
        return
    made_path = folder / "recipes.json"
    made = json.loads(made_path.read_text(encoding="utf-8")) if made_path.exists() else {}
    writer = None
    # 2026-11-18: a recipe scene is the slowest picture to draw (a three.js film rendered frame by frame on the
    # runner's CPU), so a video draws at most `most` of them, spread over the video, and stops drawing new ones once
    # its time is used; the others show their stand-in (the run never times out)
    import time as _time
    fmt = str(spec["format"])
    most = int((conf.get("most") or {}).get(fmt, RECIPES_MOST.get(fmt, 10)))
    budget = 60 * float((conf.get("minutes") or {}).get(fmt, RECIPE_MINUTES.get(fmt, 40)))
    keep = set(range(len(scenes))) if len(scenes) <= most else \
        {round(i * (len(scenes) - 1) / max(1, most - 1)) for i in range(most)}
    began = _time.monotonic()
    for k, sc in enumerate(scenes):
        key = f"{k}-{sc['data']['recipe']}-{_key(sc['data'].get('fill'), sc['data'].get('brief'), round(float(sc['duration']), 2))}"
        why = None
        if key not in made and (k not in keep or _time.monotonic() - began > budget):
            print(json.dumps({"status": "recipe_skipped", "scene": key,
                              "why": "over the count" if k not in keep else "out of drawing time"}))
            made[key] = {"failed": "over the count" if k not in keep else "out of drawing time", "final": True}
        if key not in made and sc["data"].get("fill") and sc["data"]["recipe"] in recipes.FREE:
            # 2026-11-17 (owner): a free style: the storyboard filled the reference's content block; no model call
            def free(sc=sc, key=key):
                made[key] = recipes.make_free(sc["data"]["recipe"], sc["data"]["fill"], float(sc["duration"]),
                                              str(spec["format"]), folder / "recipes" / key,
                                              samples=int(conf.get("samples", 5)), workers=int(conf.get("workers", 3)))
                made_path.write_text(json.dumps(made, indent=2) + "\n", encoding="utf-8")
            try:
                production.runner.run(production_id, f"recipe-free-{key}-v1", free, attempts=1)
            except Exception as error:  # noqa: BLE001 - a recipe scene never stops the video
                print(json.dumps({"status": "recipe_failed", "scene": key, "error": str(error)[:300]}))
                made[key] = {"failed": f"it crashed: {str(error)[:200]}"}
        elif key not in made and conf.get("enabled", True) and sc["data"]["recipe"] in recipes.PAID:
            writer = writer or OpenAITextProvider(conf.get("model", "gpt-5.6-sol"), conf.get("reasoning_effort", "medium"))

            def stage(sc=sc, key=key, writer=writer):
                production._reserve(spec, writer.model, Usage(input_tokens=40000, output_tokens=24000))
                result = recipes.make(writer, sc["data"]["recipe"], sc["data"]["brief"], sc["data"]["words"],
                                      float(sc["duration"]), str(spec["format"]), folder / "recipes" / key,
                                      samples=int(conf.get("samples", 5)), workers=int(conf.get("workers", 3)),
                                      record=lambda name, out: production.costs.record_text(
                                          production_id, name, writer.model, out))
                made[key] = result or {"failed": "the written scene did not pass its check"}
                made_path.write_text(json.dumps(made, indent=2) + "\n", encoding="utf-8")
            try:
                production.runner.run(production_id, f"recipe-{key}-v1", stage, attempts=1)
            except Exception as error:  # noqa: BLE001 - a recipe scene never stops the video
                print(json.dumps({"status": "recipe_failed", "scene": key, "error": str(error)[:300]}))
                made[key] = {"failed": f"it crashed: {str(error)[:200]}"}
        elif key not in made:
            free_style = sc["data"]["recipe"] in recipes.FREE
            made[key] = {"failed": "no fill for this free style" if free_style else "the paid style is switched off",
                         "final": not free_style}
        result = made.get(key) or {"failed": "not made"}
        if result.get("video") and Path(result["video"]).exists():
            sc["data"].update(video=result["video"], events=result.get("events") or [], size=result.get("size"))
            print(json.dumps({"status": "recipe_scene", "scene": key, "accent": result.get("accent")}))
            continue
        why = f"the {sc['data']['recipe']} scene could not be made: {result.get('failed') or 'no video'}"
        if final or result.get("final"):
            _stand_in(edit, sc, f"recipe scene {key}", ctx)
        else:
            _fail(failed, sc, why)
    made_path.write_text(json.dumps(made, indent=2) + "\n", encoding="utf-8")


def _puppets(production, spec: dict[str, Any], folder: Path, production_id: str, edit: dict[str, Any],
             failed: dict | None = None, final: bool = True, ctx: dict | None = None) -> None:
    """2026-11-17 (owner): beats about people as ReachMora puppet shots (stickman/scene.py), drawn by the kit's own
    engine from the shot the storyboard wrote: no model call. 2026-12-02: one that cannot be drawn is reported with
    the kit's own reason (by storyboard row) for the storyboard repair; only on the final round its stand-in."""
    from ..stickman import scene as puppet

    scenes = [s for s in edit["scenes"] if s["type"] == "puppet_clip"]
    if not scenes:
        return
    made_path = folder / "puppets.json"
    made = json.loads(made_path.read_text(encoding="utf-8")) if made_path.exists() else {}
    res = (settings().get("stickman") or {}).get("res")
    for k, sc in enumerate(scenes):
        key = f"{k}-{_key(sc['data'].get('doc'), sc['data'].get('text'), round(float(sc['duration']), 2))}"
        if key not in made:
            def stage(sc=sc, key=key):
                made[key] = puppet.make(sc["data"]["text"], sc["data"]["words"], float(sc["duration"]),
                                        sc["data"]["doc"], folder / "puppets" / key, res=res)
                made_path.write_text(json.dumps(made, indent=2) + "\n", encoding="utf-8")
            try:
                production.runner.run(production_id, f"puppet-{key}-v1", stage, attempts=1)
            except Exception as error:  # noqa: BLE001 - a puppet scene never stops the video
                print(json.dumps({"status": "puppet_failed", "scene": key, "error": str(error)[:300]}))
                made[key] = {"failed": f"it crashed: {str(error)[:200]}"}
        result = made.get(key) or {"failed": "not drawn"}
        if result.get("video") and Path(result["video"]).exists():
            sc["data"] = {"video": result["video"], "size": result.get("size")}
            print(json.dumps({"status": "puppet_scene", "scene": key}))
            continue
        if final:
            _stand_in(edit, sc, f"puppet scene {key}", ctx)
        else:
            _fail(failed, sc, f"the puppet shot could not be drawn: {result.get('failed') or 'no video'}")
    made_path.write_text(json.dumps(made, indent=2) + "\n", encoding="utf-8")


def run(production, spec: dict[str, Any], work: Path, production_id: str, plan: dict[str, Any],
        timed_words: list[dict[str, Any]], narration: Path, narration_seconds: float, video_path: Path,
        text, text_model: str, research: dict[str, Any]) -> dict | None:
    """Make the day's video with the edit engine. Returns the music track used (for the ledger)."""
    from ..operations.costs import Usage
    from ..vector.align import align_lines
    from ..vector.chapters import chapter_marks
    from ..vector.music_bed import pick as pick_music
    from . import editor
    from .render import lipsync, render

    fmt = str(spec["format"])
    folder = work / "edit"
    folder.mkdir(parents=True, exist_ok=True)
    capture_dir = folder / "sources"
    sources_log = capture_dir / "sources.json"

    def capture_stage():
        from ..engine.model_frames import pages_for
        from ..engine.source_capture import capture
        said = " ".join(str(x.get("text") or "") for x in plan.get("lines") or [])
        screens = work / "model-frames.json"
        model_read = json.loads(screens.read_text(encoding="utf-8")) if screens.exists() else None
        capture(research, capture_dir, script=said, leads=pages_for(said, model_read))

    production.runner.run(production_id, "sources-capture-v1", capture_stage, attempts=1)
    sources = json.loads(sources_log.read_text(encoding="utf-8")) if sources_log.exists() else []

    # owner 2026-12-25: a video about a real person shows the real person (engine/people.py). Kept apart from the pages above and
    # added after them, so a storyboard already written keeps its page numbers
    people_path = folder / "people.json"

    def people_stage():
        from ..engine import people
        said = f"TITLE: {spec.get('title') or ''}\n\nSCRIPT\n" + " ".join(str(x.get("text") or "") for x in plan.get("lines") or [])
        production._reserve(spec, text_model, Usage(input_tokens=len(said) // 3 + 400, output_tokens=1500))
        output = text.generate_json(people.WHO, said, people.SCHEMA, max_output_tokens=1500)
        production._record_text(production_id, "people", output)
        asked = list(output.value.get("people") or [])

        def same(name: str, about: str) -> bool:
            got = text.generate_json(people.SAME, f"PERSON: {name}\n\n{said}\n\nFOUND\n{about}", people.SAME_SCHEMA, max_output_tokens=1200)
            production._record_text(production_id, f"people-same-{re.sub(r'[^a-z0-9]+', '-', name.lower())}", got)
            print(json.dumps({"status": "same_person", "name": name, "found": about[:80], **dict(got.value)}))
            return got.value.get("same") is True

        leads = {str(c.get("source_url")): str(c.get("source_title") or "") for c in research.get("claims") or []}
        found = people.find(asked, production.youtube, capture_dir, same=same,
                            pages=[{**s, "lead": leads.get(str(s.get("url")), "")} for s in sources]) if production.youtube else []
        if people.strangers(sources, asked, found):
            sources_log.write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
        people.capture_pages(found, capture_dir)
        people_path.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")

    try:
        production.runner.run(production_id, "people-v1", people_stage, attempts=1)
    except Exception as error:  # noqa: BLE001 - said loudly, the video goes on with its other pages
        print(json.dumps({"status": "people_failed", "error": str(error)[:300]}))
        print(f"::warning title=The real person was not found::{str(error)[:300]}")
    if people_path.exists():
        sources = sources + json.loads(people_path.read_text(encoding="utf-8"))
    from ..providers.openai_text import whole_text
    sources = whole_text(sources)

    # 2026-11-13 (owner, modelled on Outskill): the tool the story is about, really run and shown in a terminal
    demos_path = folder / "demos.json"

    def demo_stage():
        from . import demos as demo_runs
        if fmt != "long":
            demo_runs.save([], demos_path)
            return
        content = demo_runs.request(str(spec.get("title", "")), str(plan.get("voice_script") or ""), research)
        production._reserve(spec, text_model, Usage(input_tokens=len(content) // 3 + 1500, output_tokens=2000))
        output = text.generate_json(demo_runs.INSTRUCTIONS, content, demo_runs.DEMO_SCHEMA, max_output_tokens=3000)
        production._record_text(production_id, "demo-plan", output)
        try:
            ask = demo_runs.openai_asker()
        except Exception:  # noqa: BLE001 - no OpenAI client: the AI demo is skipped, the rest still run
            ask = None
        ran = demo_runs.run(list(output.value.get("demos") or []), ask)
        demo_runs.save(ran, demos_path)
        print(json.dumps({"status": "demos", "planned": len(output.value.get("demos") or []), "ran": len(ran),
                          "what": [d["purpose"] for d in ran]}))

    try:
        production.runner.run(production_id, "demos-v1", demo_stage, attempts=1)
    except Exception as error:  # noqa: BLE001 - a demo that cannot run never stops the video
        print(json.dumps({"status": "demos_failed", "error": str(error)[:300]}))
    demo_list = json.loads(demos_path.read_text(encoding="utf-8")) if demos_path.exists() else []

    cues_path = folder / "mouth-cues-v3.json"      # v3 (owner 2026-12-24): opened by the voice itself
    production.runner.run(production_id, "lipsync-v3", lambda: lipsync(narration, cues_path), attempts=1)
    cues = json.loads(cues_path.read_text(encoding="utf-8"))

    lines = align_lines(plan, timed_words, narration_seconds)
    marks = chapter_marks(plan, lines) if plan.get("chapters") else []
    (work / "chapters.json").write_text(json.dumps(
        [{"start": m.start, "number": m.number, "title": m.title} for m in marks], indent=2) + "\n", encoding="utf-8")
    spoken = [line for line in plan.get("lines", []) if str(line.get("text", "")).strip()]
    follow_lines = {i for i, line in enumerate(spoken) if line.get("follow") is True}
    # 2026-11-11 (owner): a picture per beat of about two seconds, each showing what that beat says
    beat_lines = editor.beats(lines, fmt)
    follow = {b.index for b in beat_lines for i in follow_lines
              if i < len(lines) and lines[i].start - 0.01 <= b.start <= lines[i].end}
    raw_path = folder / "edit-plan-raw-v2.json"     # v2: planned per beat (2026-11-11)
    # the living studio films this video (owner 2026-11-26): its storyboard has the studio's columns (shot, Goli's act,
    # room or full), so a studio video gets its own plan (one paid editor call, kept)
    studio = fmt == "long" and live_switch(spec, json.loads((ROOT / "config" / "edit-engine.json").read_text(encoding="utf-8")))
    if studio:
        raw_path = folder / "edit-plan-raw-v3-studio.json"
    looks = editor.looks_for(spec.get("looks"), fmt)     # 2026-11-17 (owner): the video's style switches from Studio
    print(json.dumps({"status": "edit_looks", **looks}))

    def plan_stage():
        production._require_absent(raw_path, "edit-plan")
        content = editor.request(str(spec.get("title", "")), beat_lines, sources, marks, follow, demo_list)
        out_tokens = min(64000, 7000 + 300 * len(beat_lines))     # 2026-11-25: + the picture plan
        from . import lessons
        learned = lessons.for_editor(lessons.load())         # owner 2026-11-25: the doctor's fixes, learned
        print(json.dumps({"status": "edit_lessons", "count": len(learned)}))
        rules = editor.instructions(fmt, looks, learned, studio=studio)
        production._reserve(spec, text_model, Usage(input_tokens=len(content) // 3 + 3000, output_tokens=out_tokens))
        output = text.generate_json(rules, content, editor.EDIT_SCHEMA, max_output_tokens=out_tokens)
        production._record_text(production_id, "edit-plan", output)
        raw_path.write_text(json.dumps(output.value, indent=2) + "\n", encoding="utf-8")

    production.runner.run(production_id, "edit-plan-v3-studio" if studio else "edit-plan-v2", plan_stage)
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    bookends = None
    from .shotkit import story_ends
    if fmt == "long" and not story_ends({"format": fmt}):        # 2026-11-12 (owner): seven openings, five endings, never the same as the last videos
        picked = folder / "bookends.json"
        if not picked.exists():
            used = []
            for path in (ROOT / "data" / "production-records").glob("*.json"):
                try:
                    params = json.loads(path.read_text(encoding="utf-8")).get("generation_parameters") or {}
                    rec = json.loads(path.read_text(encoding="utf-8")).get("recorded_at", "")
                except (OSError, ValueError, AttributeError):
                    continue
                if isinstance(params, dict) and params.get("intro"):
                    used.append((str(rec), params["intro"], params.get("outro", "")))
            used.sort(reverse=True)
            intro, outro = editor.pick_bookends(str(spec.get("title", "")), [u[1] for u in used], [u[2] for u in used],
                                                len(used))
            picked.write_text(json.dumps({"intro": intro, "outro": outro}) + "\n", encoding="utf-8")
        chosen = json.loads(picked.read_text(encoding="utf-8"))
        bookends = (chosen["intro"], chosen["outro"])
        print(json.dumps({"status": "edit_bookends", **chosen}))
    look_path = folder / "look.json"      # 2026-11-17 (owner): one 3D look per video, never the last video's
    if not look_path.exists():
        recent = []
        for path in (ROOT / "data" / "production-records").glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                params = record.get("generation_parameters") or {}
            except (OSError, ValueError, AttributeError):
                continue
            if isinstance(params, dict) and params.get("look3d"):
                recent.append((str(record.get("recorded_at", "")), params["look3d"]))
        recent.sort(reverse=True)
        story = f"{spec.get('title', '')} {plan.get('title', '')} {plan.get('voice_script') or ''}"
        look_path.write_text(json.dumps({"look3d": editor.pick_look(story, [r[1] for r in recent])}) + "\n",
                             encoding="utf-8")
    look = json.loads(look_path.read_text(encoding="utf-8"))["look3d"]
    print(json.dumps({"status": "edit_look", "look3d": look}))
    # owner 2026-12-02 ("the fallback shouldn't even happen... the doctor uses the API when it's deadly needed"; "I
    # don't care about the cost, I need quality"): the storyboard is checked row by row before anything is drawn and
    # after the drawing; a row that cannot be made goes back to the model with its exact reasons (only those rows),
    # then it is built and made again. Stand-ins only after the last round, and they are always pictures.
    from . import board_check
    from ..engine.people import place as place_people

    def build_edit():
        return editor.build(raw, beat_lines, narration_seconds, fmt, sources, capture_dir, cues, marks,
                            logo_tile_maker(folder / "logos"), bookends=bookends, demos=demo_list, look=look, looks=looks,
                            studio=studio)

    def repair(found: dict[int, list[str]], r: int) -> bool:
        path = folder / f"edit-plan-repair-{r}.json"

        def stage():
            base = editor.request(str(spec.get("title", "")), beat_lines, sources, marks, follow, demo_list)
            content = board_check.repair_request(base, raw, found, beat_lines)
            out_tokens = min(32000, 3000 + 1800 * len(found))
            usage = Usage(input_tokens=len(content) // 3 + 3000, output_tokens=out_tokens)
            _allow_repair(production, spec, text_model, usage)
            production._reserve(spec, text_model, usage)
            output = text.generate_json(editor.instructions(fmt, looks, [], studio=studio) + board_check.REPAIR_TEXT,
                                        content, board_check.repair_schema(), max_output_tokens=out_tokens)
            production._record_text(production_id, f"edit-repair-{r}", output)
            path.write_text(json.dumps({"found": found, "answer": output.value}, indent=2) + "\n", encoding="utf-8")

        try:
            production.runner.run(production_id, f"edit-repair-{r}-v1", stage, attempts=2)
        except Exception as error:  # noqa: BLE001 - no answer: the stand-ins still give every block a picture
            print(json.dumps({"status": "edit_repair_failed", "round": r, "error": str(error)[:300]}))
            return False
        saved = json.loads(path.read_text(encoding="utf-8"))
        done = board_check.apply(raw, saved.get("answer") or {}, {int(k): v for k, v in (saved.get("found") or {}).items()})
        print(json.dumps({"status": "edit_repair", "round": r, "asked": sorted(found), "rewritten": done}))
        return bool(done)

    board_notes: list[str] = []
    ctx = {"lines": beat_lines, "sources": sources, "capture_dir": capture_dir, "cues": cues}
    # 2026-12-02 (first engine re-cut of the AI Utopia Short): the format repairs used every round, so a scene that
    # then failed when drawn (an X-ray whose two labels touched) went straight to its stand-in. Blocks that fail when
    # made get rounds of their own.
    static_left, made_left, r = board_check.REPAIR_ROUNDS, board_check.MADE_ROUNDS, 0
    while True:
        board_check.free_fix(raw, board_notes)
        people_placed = place_people(raw, beat_lines, sources, board_notes)
        edit = build_edit()
        found = board_check.problems(raw, beat_lines, fmt, looks, sources, capture_dir, edit)
        print(json.dumps({"status": "board_check", "round": r, "rows": {str(k): v for k, v in found.items()}, "real_people": people_placed}))
        if found and static_left > 0:
            if repair(found, r):
                static_left -= 1
                r += 1
                continue
            static_left = made_left = 0           # the model could not answer: make what can be made, stand-ins after
        final = made_left <= 0
        failed: dict[int, list[str]] = {}
        _recipes(production, spec, folder, production_id, edit, text_model, failed, final=final, ctx=ctx)
        _puppets(production, spec, folder, production_id, edit, failed, final=final, ctx=ctx)
        if failed and not final:
            print(json.dumps({"status": "board_made_failed", "round": r, "rows": {str(k): v for k, v in failed.items()}}))
            if repair(failed, r):
                made_left -= 1
                r += 1
                continue
            _recipes(production, spec, folder, production_id, edit, text_model, None, final=True, ctx=ctx)
            _puppets(production, spec, folder, production_id, edit, None, final=True, ctx=ctx)
        break
    edit["scenes"] = editor.one_goli(sorted(edit["scenes"], key=lambda s: (s["start"], s["type"] == "host")))
    edit["notes"] = board_notes + edit["notes"]
    (folder / "edit-plan-final.json").write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    edit["title"] = str(spec.get("title", ""))
    edit["production_id"] = production_id
    # music drops for these; a Short keeps one steady bed (owner 2026-11-13: the dips sounded like the music changing)
    edit["quiet"] = [] if fmt == "short" else editor.quiet_windows(str(plan.get("voice_script") or ""), lines)
    editor.save(edit, folder / "edit-list.json")
    for note in edit["notes"]:
        print(f"::notice title=Editor::{note}")
    # every note also in the log itself (annotations keep only the first 10): how each block was placed or replaced
    print(json.dumps({"status": "edit_notes", "notes": edit["notes"]}))
    print(json.dumps({"status": "edit_list", "scenes": len(edit["scenes"]),
                      "types": sorted({s["type"] for s in edit["scenes"]})}))

    track_path = work / "music.json"

    def render_stage():
        rendered_before = production.database.rows(
            "SELECT COUNT(DISTINCT production_id) n FROM stage_runs WHERE stage IN ('render-vector-v1','render-edit-v1') "
            "AND status='completed' AND production_id<>?", (production_id,))
        n = int(rendered_before[0]["n"]) if rendered_before else None
        track = pick_music(fmt, n, f"{plan.get('title', '')} {spec.get('title', '')}")
        track_path.write_text(json.dumps(track or {}) + "\n", encoding="utf-8")
        from ..goli3d import kits        # owner 2026-11-25: every upload wears the next kit in the rotation
        outfit = kits.choose(folder, ROOT / "data" / "production-records")
        # the living studio (owner 2026-11-26): the 3D room with the live Goli in long studio scenes; per video in
        # Studio (spec.live_studio) or for all by config (edit-engine.json live_studio); off until the owner approves
        cfg = json.loads((ROOT / "config" / "edit-engine.json").read_text(encoding="utf-8"))
        edit["live_studio"] = live_switch(spec, cfg)
        print(json.dumps({"status": "edit_render", "outfit": outfit, "music": (track or {}).get("title", "bed"),
                          "live_studio": edit["live_studio"]}))
        render(edit, folder, narration, video_path, outfit, track)

    # owner 2026-12-15: real pages are played the repos' way: ShotCraft's capture-template + its crash-zoom-punch
    # demo (edit/shotcraft.py), in place of the page card; Goli, voice, captions, the ReachMora mix and the doctor stay
    cfg_now = json.loads((ROOT / "config" / "edit-engine.json").read_text(encoding="utf-8"))
    if (cfg_now.get("shotcraft") or {}).get("enabled", False):
        def shotcraft_stage():
            from . import shotcraft
            from .render import _browser
            made = shotcraft.apply_to_edit(edit, folder, _browser())
            editor.save(edit, folder / "edit-list.json")
            print(json.dumps({"status": "shotcraft", "pages": made}))
        try:
            production.runner.run(production_id, "shotcraft-pages-v1", shotcraft_stage, attempts=1)
        except Exception as error:  # noqa: BLE001 - the page cards stay as they were
            print(f"::warning title=ShotCraft pages::{str(error)[:300]}")

    # owner 2026-12-16 ("So it has 125 we used 1?" ... "Wire."): ShotCraft's ready-made shots take the lines they fit
    # (edit/shotkit.py): a director call picks the shot per scene, a second writes our words in place of its samples;
    # the repo's demo is rendered as it is with only its texts and palette swapped
    from . import scene_writer
    if scene_writer.switched_on(fmt, cfg_now):
        # owner 2026-12-22 (approved from stills): the pictures are WRITTEN from the repos' recipes, one scene per whole
        # sentence (edit/scene_writer.py). No fallback: a missing scene stops the video
        # owner 2026-12-26: real pictures first, at least 8 a video, found by the engine itself (engine/pictures.py)
        from ..engine import pictures
        album = folder / "pictures.json"
        said_all = f"TITLE: {spec.get('title') or ''}\n\nSCRIPT\n" + " ".join(str(x.get("text") or "") for x in plan.get("lines") or [])

        def small(rules, content, schema, most, name):
            production._reserve(spec, text_model, Usage(input_tokens=len(content) // 3 + 600, output_tokens=most))
            output = text.generate_json(rules, content, schema, max_output_tokens=most)
            production._record_text(production_id, name, output)
            return output.value

        def pictures_stage():
            got = pictures.collect(sources, capture_dir, folder / "real", lambda: list(small(
                pictures.THINGS, said_all, pictures.THINGS_SCHEMA, 2500, "picture-subjects").get("things") or []), production.youtube)
            album.write_text(json.dumps(got, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        try:
            production.runner.run(production_id, "pictures-v1", pictures_stage, attempts=1)
        except Exception as error:  # noqa: BLE001 - said loudly; the scenes are written from the pages and drawings
            print(json.dumps({"status": "pictures_failed", "error": str(error)[:300]}))
            print(f"::warning title=Real pictures::{str(error)[:300]}")
        items = json.loads(album.read_text(encoding="utf-8")) if album.exists() else []

        def deal(todo):
            pictures.deal(items, todo, lambda content: list(small(
                pictures.MATCH, content, pictures.MATCH_SCHEMA, 5000, "picture-scenes").get("scenes") or []))

        def written_stage():
            made = scene_writer.make(edit, lines, timed_words, narration, folder, str(spec.get("title", "")), production_id, cues,
                                     deal=deal if items else None)
            editor.save(edit, folder / "edit-list.json")
            from . import shotkit
            print(json.dumps({"status": "written_scenes", "scenes": made, "goli_share": round(shotkit.goli_share(edit), 3)}))
        production.runner.run(production_id, "written-scenes-v1", written_stage, attempts=1)
    elif (cfg_now.get("shotkit") or {}).get("enabled", False):
        def shotkit_stage():
            from . import shotkit
            from .render import _browser
            plan_path = folder / "shotkit-plan-v2.json"

            def ask(instructions, content, schema, out_tokens, stage_name):
                usage = Usage(input_tokens=len(content) // 3 + 1500, output_tokens=out_tokens)
                production._reserve(spec, text_model, usage)
                output = text.generate_json(instructions, content, schema, max_output_tokens=out_tokens)
                production._record_text(production_id, stage_name, output)
                return output.value
            if plan_path.exists() and not json.loads(plan_path.read_text(encoding="utf-8") or "[]"):
                plan_path.unlink()          # an empty saved plan is never reused: the director is asked again
            print(json.dumps({"status": "shotkit_plan", "reused": plan_path.exists()}))
            if not plan_path.exists():
                chosen = shotkit.direct(edit, lines, str(spec.get("title", "")), ask)
                plan_path.write_text(json.dumps(chosen, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            made = shotkit.apply_to_edit(edit, folder, json.loads(plan_path.read_text(encoding="utf-8")), _browser(),
                                         ask=ask, title=str(spec.get("title", "")))
            editor.save(edit, folder / "edit-list.json")
            print(json.dumps({"status": "shotkit", "shots": made, "goli_share": round(shotkit.goli_share(edit), 3)}))
        # owner 2026-12-22: no fallback to Goli; when the repo shots fail, the video fails (it is not published)
        production.runner.run(production_id, "shotkit-v2", shotkit_stage, attempts=1)

    # owner 2026-12-15 ("finish everything"): numbers with Manim, named things with Blender (MCP for Blender, Poly
    # Haven), in Lemo Opuscar's dark-keynote look (edit/repo_scenes.py); a scene that cannot be made keeps its block
    if (cfg_now.get("repo_scenes") or {}).get("enabled", False):
        def repo_scenes_stage():
            from . import repo_scenes
            made = repo_scenes.apply_to_edit(edit, folder, fmt, int((cfg_now.get("repo_scenes") or {}).get("most3d", 4)))
            editor.save(edit, folder / "edit-list.json")
            print(json.dumps({"status": "repo_scenes", **made}))
        try:
            production.runner.run(production_id, "repo-scenes-v1", repo_scenes_stage, attempts=1)
        except Exception as error:  # noqa: BLE001 - the engine's own blocks stay
            print(f"::warning title=Repo scenes::{str(error)[:300]}")

    production.runner.run(production_id, "render-edit-v1", render_stage, attempts=1)

    def doctor_stage():
        """Owner 2026-11-25: the finished video is read against the script and every broken block is fixed (free)
        and rendered again before it goes; the fixes become lessons for the next video (edit/lessons.py)."""
        from . import doctor, lessons
        from ..goli3d import kits
        outfit = kits.choose(folder, ROOT / "data" / "production-records")
        track = json.loads(track_path.read_text(encoding="utf-8")) if track_path.exists() else None
        report = doctor.run(edit, folder, video_path, beat_lines, cues, sources, capture_dir,
                            lambda: render(edit, folder, narration, video_path, outfit, track or None))
        editor.save(edit, folder / "edit-list.json")
        try:
            lessons.learn(production, report)
        except Exception as error:  # noqa: BLE001 - learning never stops a video
            print(f"::warning title=Lessons::{str(error)[:200]}")
        print(json.dumps({"status": "doctor", "fixed": report.get("fixed", 0), "left": len(report.get("left") or [])}))

    production.runner.run(production_id, "doctor-v1", doctor_stage, attempts=1)

    def remix_stage():
        """2026-11-12: the sound is mixed again over the finished pictures (no new render) with the
        -2 dBFS limiter, so a video rendered before that change still passes the loudness check."""
        from .render import mix
        track = json.loads(track_path.read_text(encoding="utf-8")) if track_path.exists() else None
        mix(edit, folder, narration, video_path, video_path, track or None, copy_video=True)

    production.runner.run(production_id, "mix-edit-v3", remix_stage, attempts=1)   # v3: true-peak safe
    labels = video_path.with_name("visual-labels.srt")
    if not labels.exists():
        from ..captions import words_to_srt
        try:      # a side file for review: it never stops a finished video (2026-12-03)
            labels.write_text(words_to_srt([{"word": s["type"].replace("_", " ").upper(), "start": s["start"],
                                             "end": s["start"] + s["duration"]}
                                            for s in sorted(edit["scenes"], key=lambda s: s["start"]) if s["duration"] > 0]),
                              encoding="utf-8")
        except ValueError as error:
            print(f"::warning title=Visual labels::{error}")
    return json.loads(track_path.read_text(encoding="utf-8")) if track_path.exists() else None


def live_switch(spec: dict, cfg: dict) -> bool:
    """The living studio for this video (owner 2026-11-26): his TRIAL tick in Studio (spec.looks.live), spec.live_studio,
    the rebuild's TRIAL input (GOLIDE_LIVE_STUDIO=1), or the config's live_studio for every video."""
    return (bool(spec.get("live_studio", cfg.get("live_studio", False))) or bool((spec.get("looks") or {}).get("live"))
            or os.environ.get("GOLIDE_LIVE_STUDIO") == "1")
