"""Two things the owner does to a script in Studio before it is read (owner 2026-11-10).

Replace script: he pastes a YouTube link. That video becomes today's model and its subject today's
title; the engine researches the subject from other sources and writes a new script, the way it
does every day. Used rarely, when the day's script is not right.

Edit script: he edits the words in Studio's editor and taps Done. His words are the script from then
on; the pictures and gold words are picked again for them.

Both apply only while the recording has not been processed, never to a video already built.
"""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path
from typing import Any

# What a new script makes stale: the research, the script, its model transcripts, and the pause.
REPLACE_FILES = ("research.json", "script.txt", "scene-plan.json", "model-scripts.json", "spoken-pass.json",
                 "rescript-done.txt", "script-edit.txt", "thumbnail-words.json", "visual-plan.json", "metadata.json",
                 "thumbnail.jpg", "thumbnail.png", "guide.pdf")
REPLACE_KEEP = ("title", "model_title", "source_breakout", "brief", "platform_demand", "selected_topic_source",
                "model_transcript", "replace_model")
REPLACE_SPEC = "replace-spec.json"
REPLACE_STAGES = ("research", "script")
REPLACE_DONE = "replace-done.txt"
EDIT_DONE = "script-edit.txt"


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", str(text).lower()))


def replace_pending(spec: dict[str, Any], work: Path) -> bool:
    ask = spec.get("replace_model") or {}
    if not ask.get("url") or (work / "timed-words-owner.json").exists():
        return False
    done = work / REPLACE_DONE
    return not done.exists() or done.read_text(encoding="utf-8").strip() != str(ask.get("requested_at", ""))


def model_from_link(youtube: Any, url: str) -> dict[str, Any]:
    """The pasted video as the engine's model (title, channel, length, description, views)."""
    from ..youtube.breakouts import duration_seconds
    from ..youtube.transcripts import video_id

    vid = video_id(url)
    if not vid:
        raise ValueError("that is not a YouTube video link")
    model: dict[str, Any] = {"url": f"https://www.youtube.com/watch?v={vid}", "title": "", "channel": ""}
    if youtube is not None:
        items = youtube.videos().list(part="snippet,statistics,contentDetails", id=vid).execute().get("items", [])
        if items:
            v = items[0]
            snippet, stats = v.get("snippet", {}), v.get("statistics", {})
            model.update(
                title=snippet.get("title", ""), channel=snippet.get("channelTitle", ""),
                views=int(stats.get("viewCount", 0) or 0),
                duration_seconds=duration_seconds((v.get("contentDetails") or {}).get("duration", "")),
                description=str(snippet.get("description", ""))[:600])
    return model


def _with_a_storyteller(spec: dict[str, Any], model: dict[str, Any], words: str, youtube: Any, transcript,
                        ask, production_id: str) -> tuple[dict[str, Any], str]:
    """Owner 2026-12-24: a live launch broadcast was condensed like a creator's video and nobody was telling the story.
    A pasted video without a storyteller keeps its subject; the best-watched video on it that has one becomes the model.
    None found: its transcript is not condensed, the script is written from the research like any other story."""
    from ..engine import storyteller
    from .history import used_source_videos, video_key
    fmt = "short" if spec.get("format") == "short" else "long"
    try:
        verdict = storyteller.told(ask, str(model.get("title") or ""), words)
    except Exception as exc:  # noqa: BLE001 - no verdict: his video stands
        print(json.dumps({"status": "storyteller_check_failed", "error": str(exc)[:200]}))
        return model, words
    print(json.dumps({"status": "storyteller_check", "video": model.get("url"), **verdict}))
    if verdict["told"]:
        return model, words
    found = None
    if youtube is not None:
        from ..youtube.breakouts import find_breakouts
        skip = used_source_videos(production_id) | {video_key(str(model.get("url") or ""))}
        try:
            found = storyteller.find_told(ask, lambda q: find_breakouts(youtube, fmt, queries=(q,), hours=720), transcript,
                                          verdict["subject"], fmt, skip)
        except Exception as exc:  # noqa: BLE001 - no other telling could be read: the research carries the story
            print(json.dumps({"status": "storyteller_search_failed", "error": str(exc)[:200]}))
    if not found:
        print(json.dumps({"status": "storyteller_none", "subject": verdict["subject"]}))
        return model, ""
    other, told_words = found
    print(json.dumps({"status": "storyteller_found", "url": other["url"], "title": other.get("title")}))
    spec["replace_model"] = {**spec["replace_model"], "url": other["url"], "pasted_url": model["url"], "transcript": told_words}
    return {k: other[k] for k in ("url", "title", "channel", "views", "duration_seconds", "description") if k in other}, told_words


def apply_replace(spec: dict[str, Any], spec_path: Path, work: Path, database, production_id: str,
                  youtube: Any, transcript=None, ask=None) -> bool:
    """Make the pasted video today's model and clear the old research and script. True when applied."""
    if not replace_pending(spec, work):
        return False
    link = spec["replace_model"]
    model = model_from_link(youtube, str(link["url"]))
    if transcript is None:
        from ..youtube.transcripts import fetch as transcript
    # 2026-11-17 (owner): a transcript he pasted with the link wins (the engine's own fetch can be refused)
    pasted = " ".join(str(link.get("transcript") or "").split())
    words = pasted if len(pasted.split()) >= 40 else (transcript(model["url"]) or "")
    if not model["title"] and not words:
        raise RuntimeError("the pasted video could not be read (no title and no transcript)")
    if ask is not None and len(words.split()) >= 40:
        model, words = _with_a_storyteller(spec, model, words, youtube, transcript, ask, production_id)
    subject = model["title"] or " ".join(words.split()[:40])
    spec["title"] = model["title"] or spec.get("title", production_id)
    spec["model_title"] = model["title"] or spec.get("title", "")
    spec["source_breakout"] = {k: v for k, v in model.items()}
    if len(words.split()) >= 40:
        # 2026-11-17 (owner): with its transcript, the video is retold closely; research checks its facts
        spec["brief"] = (
            f"Today's video retells the YouTube video \"{subject}\" by {model.get('channel') or 'its creator'} "
            f"({model['url']}), chosen by the owner: the same story, beats and flow. Verify its names, numbers, dates "
            f"and claims from other credible sources, and find the exact figures.\n"
            f"What that video says: {' '.join(words.split()[:900])}")
    else:
        spec["brief"] = (
            f"Today's video is modelled on the YouTube video \"{subject}\" by {model.get('channel') or 'its creator'} "
            f"({model['url']}), chosen by the owner. Explain the same subject: what happened, how it works and what "
            f"the viewer can do with it. Gather the facts from other credible sources, not only that video.\n"
            f"What that video says (for the subject only, never its sentences): {' '.join(words.split()[:350])}")
    # 2026-11-17 (owner): the script follows the video he chose closely: its whole transcript goes to the writer
    if len(words.split()) >= 40:
        spec["model_transcript"] = words
    else:
        spec.pop("model_transcript", None)
    spec["platform_demand"] = {"verdict": "pass", "signal_type": "owner-replace", "query": subject}
    spec["selected_topic_source"] = model["url"]
    spec.pop("topic_candidates", None)
    spec.pop("script_edit", None)          # an edit of the old script never lands on the new one
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    for name in REPLACE_FILES:
        (work / name).unlink(missing_ok=True)
    for stage in REPLACE_STAGES:
        database.execute("DELETE FROM stage_runs WHERE production_id=? AND stage=?", (production_id, stage))
    (work / REPLACE_SPEC).write_text(json.dumps({k: spec[k] for k in REPLACE_KEEP if k in spec}), encoding="utf-8")
    (work / REPLACE_DONE).write_text(str(link.get("requested_at", "")) + "\n", encoding="utf-8")
    print(json.dumps({"status": "script_replaced", "production_id": production_id, "model": model["url"],
                      "title": spec["title"]}))
    return True


def keep_replaced(spec: dict[str, Any], spec_path: Path, work: Path) -> bool:
    """Studio's copy of the job still has the old title and brief, and every claim merges it back.
    Once a replace is applied its title, brief and model win (2026-11-10: a phone title and
    thumbnail went out on a video about Claude models)."""
    saved = work / REPLACE_SPEC
    ask = spec.get("replace_model") or {}
    done = work / REPLACE_DONE
    if not (saved.exists() and done.exists() and done.read_text(encoding="utf-8").strip() == str(ask.get("requested_at", ""))):
        return False
    keep = json.loads(saved.read_text(encoding="utf-8"))
    if all(spec.get(k) == v for k, v in keep.items()):
        return False
    spec.update(keep)
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    return True


def story_from_reading(text: str, chapters: list[dict]) -> dict[str, Any]:
    """The owner's reading copy ("[1 · TITLE]" headings over paragraphs) back into a story the
    engine cuts into screen lines. Headings keep their chapter; a renamed heading renames it."""
    chapters = [dict(c) for c in chapters or []]
    parts: list[str] = []
    index = -1
    for raw in str(text).splitlines():
        line = raw.strip()
        heading = re.fullmatch(r"\[(.+)\]", line)
        if heading:
            index += 1
            title = heading.group(1).split("·", 1)[-1].strip()
            if index >= len(chapters):
                chapters.append({"number": str(index + 1), "title": title.title()})
            elif _norm(title) != _norm(chapters[index].get("title", "")):
                chapters[index]["title"] = title.title()
            parts.append(f"[[{index}]]")
        elif line:
            parts.append(line)
    if index < 0:
        chapters = chapters[:1] if chapters else []
        script = ("[[0]] " if chapters else "") + " ".join(parts)
    else:
        chapters = chapters[: index + 1]
        script = " ".join(parts)
    return {"script": script, "chapters": chapters}


def edit_pending(spec: dict[str, Any], work: Path, current_display: str) -> str:
    """The owner's edited words when they differ from the script on disk and are not applied yet."""
    edited = str(spec.get("script_edit") or "").strip()
    if not edited or (work / "timed-words-owner.json").exists():
        return ""
    done = work / EDIT_DONE
    if done.exists() and _norm(done.read_text(encoding="utf-8")) == _norm(edited):
        return ""
    if _norm(edited) == _norm(current_display):
        done.write_text(edited + "\n", encoding="utf-8")
        return ""
    return edited


def mark_edit_done(work: Path, edited: str) -> None:
    (work / EDIT_DONE).write_text(edited + "\n", encoding="utf-8")


def _tok(word: str) -> str:
    return re.sub(r"[^a-z0-9']", "", str(word).lower().replace("\u2019", "'"))


def mishearing(heard: int, wanted: int) -> bool:
    """A gap small enough to be speech-to-text mishearing a word or two, not words he changed."""
    return heard <= 2 and wanted <= 3


def reading_from_audio(display: str, words: list[dict[str, Any]]) -> str:
    """2026-11-14 (owner): what he actually said is the script. His reading copy ("[n · TITLE]" headings over
    paragraphs) with every part he changed, added or left out in the recording replaced by the words heard. A
    word or two that only looks different is speech-to-text mishearing and keeps the script's spelling.
    Returns "" when the recording says the script."""
    lines = display.splitlines()
    slots: list[tuple[int, str]] = []            # (line index, script word) for every spoken word
    for li, line in enumerate(lines):
        if re.fullmatch(r"\s*\[(.+)\]\s*", line) or not line.strip():
            continue
        slots.extend((li, w) for w in line.split() if _tok(w))
    heard = [str(w.get("word", "")).strip() for w in words if _tok(str(w.get("word", "")))]
    if not slots or not heard:
        return ""
    matcher = difflib.SequenceMatcher(None, [_tok(h) for h in heard], [_tok(w) for _, w in slots], autojunk=False)
    out: dict[int, list[str]] = {i: [] for i in range(len(lines))}
    changed = False
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        where = slots[min(j1, len(slots) - 1)][0]
        if tag == "equal" or (tag == "replace" and mishearing(i2 - i1, j2 - j1)):
            for li, w in slots[j1:j2]:
                out[li].append(w)
        elif tag == "insert":                      # script words he did not say
            changed = True
        else:                                      # he said something else, or more
            changed = True
            out[where].extend(heard[i1:i2])
    if not changed:
        return ""
    rebuilt = []
    for li, line in enumerate(lines):
        if re.fullmatch(r"\s*\[(.+)\]\s*", line):
            rebuilt.append(line.strip())
        elif out[li]:
            rebuilt.append(" ".join(out[li]))
        elif not line.strip():
            rebuilt.append("")
    return "\n".join(rebuilt).strip()

# 2026-12-02 (owner: "it brought the same with a script... YouTube recap. I need another topic"): "Find a topic" means
# ANOTHER topic. The shown pick (and any model this slot already used) is rejected for this slot, the old research and
# script are cleared, and the engine finds the next makeable topic (`breakouts.makeable`).
NEW_TOPIC_DONE = "new-topic-done.txt"
TOPIC_KEYS = ("suggested_model", "source_breakout", "replace_model", "model_transcript", "model_title", "topic_candidates",
              "script_edit", "selected_topic_source", "platform_demand", "topic_focus")


def apply_new_topic(spec: dict[str, Any], spec_path: Path, work: Path, database, production_id: str) -> bool:
    ask = spec.get("new_topic") or {}
    stamp = str(ask.get("requested_at") or "")
    done = work / NEW_TOPIC_DONE
    if not stamp or (done.exists() and done.read_text(encoding="utf-8").strip() == stamp):
        return False
    rejected = [str(u) for u in (spec.get("rejected_models") or []) if u]
    for key in ("suggested_model", "source_breakout", "replace_model"):
        url = str((spec.get(key) or {}).get("url") or "")
        if url and url not in rejected:
            rejected.append(url)
    spec["rejected_models"] = rejected
    for key in TOPIC_KEYS:
        spec.pop(key, None)
    spec["research_now"] = True
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    for name in REPLACE_FILES + (REPLACE_SPEC, REPLACE_DONE, "platform-demand.json", "trend-candidates.json",
                                 "breakouts.json", "model-frames.json"):
        (work / name).unlink(missing_ok=True)
    # the topic stages too: a stage marked done whose file was cleared would be skipped and its file read
    for stage in REPLACE_STAGES + ("trend-candidates", "visual-plan-v1", "metadata", "thumbnail"):
        database.execute("DELETE FROM stage_runs WHERE production_id=? AND stage=?", (production_id, stage))
    done.write_text(stamp + "\n", encoding="utf-8")
    print(json.dumps({"status": "new_topic", "production_id": production_id, "rejected": rejected}))
    return True
