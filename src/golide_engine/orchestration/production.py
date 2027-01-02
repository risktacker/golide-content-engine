from __future__ import annotations

import difflib
import json
import os
import re
import shutil
import subprocess
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ..captions import respell_from_script, clean_timed_words, words_to_beats, words_to_srt
from ..feedback.engine import FeedbackEngine
from ..manifest import load_project
from ..music.registry import MusicRegistry
from ..operations.budget import MonthlyBudget
from ..operations.costs import CostTracker, Usage
from ..operations.notifications import Notifier
from ..providers.base import ProviderOutput
from ..providers.registry import ProviderRegistry
from ..quality.editorial import check_editorial
from ..quality.runner import QualityRunner
from ..quality.visual import normalize_thumbnail
from ..release.package import ReleasePackager
from ..render import render
from ..scoring import score_concept
from ..storage.database import Database
from ..youtube.demand import TopicDemandRejected, YouTubeDemandGate
from ..youtube_metadata import load_metadata_policy, validate_upload_metadata
from .schemas import METADATA_SCHEMA, RESEARCH_SCHEMA, STORYBOARD_SCHEMA, TREND_CANDIDATES_SCHEMA
from .topic_check import (RESEARCH_RULE, TITLE_CHECK_SCHEMA, TITLE_RULE, checked_title, core_problem, title_input,
                          topic_packet)
from ..engine.content_rules import recording_copy, SCRIPT_SCHEMA, chapter_problems, follow_problems, length_problems, line_problems, script_display, script_instructions, script_text, SPOKEN_SCHEMA, SPOKEN_PASS_EFFORT, spoken_pass_instructions, merge_spoken
from .recording import RecordingLengthError, check_recording_length
from .stage_runner import StageRunner


TITLE_FIX_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"titles": {"type": "array", "items": {"type": "string"}}},
    "required": ["titles"],
}

MAX_REDRAWS = 2                    # extra pictures per video for unclear drawings
REDRAW_COUNTER = ".redraws"        # lives in the video's illustration folder


def redraws_used(counter: Path) -> int:
    try:
        return int(counter.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0

class RenderHeld(RuntimeError):
    """The owner has paused rendering until a new visual style is approved."""


def transcription_prompt(script: str) -> str:
    """Spelling hints for speech-to-text: the brand plus the script's names.

    Whisper-style models copy the spelling of words they see in the prompt, so
    "GOLIDE" (said "GO-lide") is written correctly instead of a sound-alike.
    """
    names: list[str] = []
    for word in re.findall(r"\b[A-Z][A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)?\b", script):
        if word not in names and word.lower() not in {"i", "the", "a", "an", "and", "but", "so", "you", "it", "this", "that"}:
            names.append(word)
    return "GOLIDE, golidee.com. " + ", ".join(names[:60]) + "."


def report_modelled(spec: dict, breakout: dict) -> bool:
    """Owner 2026-11-22: the script card in Studio shows the video this one is modelled on (title, channel, link)."""
    url = os.getenv("GOLIDE_STUDIO_BASE_URL", "").strip()
    if not url or not str(breakout.get("url") or "").startswith("https://"):
        return False
    try:
        from ..studio_bridge import StudioBridge
        keep = ("url", "title", "channel", "views", "views_per_hour", "hours_old", "style")
        return StudioBridge(url).suggest(str(spec.get("_studio_job_id") or spec["id"]),
                                         {"modelled": True, **{k: breakout.get(k) for k in keep if k in breakout}})
    except Exception as exc:  # noqa: BLE001 — a note for the card; never stops the video
        print(json.dumps({"status": "modelled_report_failed", "error": str(exc)[:200]}))
        return False


def render_hold_reason(root: Path, format_name: str) -> str | None:
    path = Path(root) / "config" / "render-hold.json"
    if not path.exists():
        return None
    if os.getenv("GOLIDE_RENDER_HOLD_BYPASS") == "1":
        return None  # private previews for the owner's approval only
    hold = json.loads(path.read_text(encoding="utf-8"))
    if format_name in hold.get("hold_formats", []):
        return str(hold.get("reason") or "rendering is on hold")
    return None


def youtube_thumbnail_prompt(title: str, moment: str = "", colors: list[str] | None = None) -> str:
    """The YouTube thumbnail brief: the static-post look in two or three meaning colours
    (owner direction 2026-10-18; see vector.thumbnail_style). No people; the short hook
    is typeset afterwards by code, so the image itself has no text."""
    from ..vector.thumbnail_style import DEFAULT, thumbnail_prompt

    return thumbnail_prompt(title, moment, list(colors or DEFAULT))


class WaitingOwnerVoice(RuntimeError):
    """Checkpointed pause after topic research and script generation."""

    def __init__(self, production_id: str, title: str, script: str):
        super().__init__("owner voice recording is required to resume production")
        self.production_id = production_id
        self.title = title
        self.script = script


def model_video_metadata(youtube: Any, spec: dict[str, Any]) -> str:
    """The modelled video's own title, description and tags (owner 2026-11-22: we model what works, and the YouTube
    API shows another channel's description and tags too). Empty when there is no model or the API can't say."""
    url = str((spec.get("replace_model") or {}).get("url") or (spec.get("source_breakout") or {}).get("url") or "")
    import re as _re
    m = _re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)
    pick = spec.get("suggested_model") or {}               # the title he saw on the card (2026-12-26), for this same video
    shown = (f"OUR PLANNED TITLE (the owner saw it; keep it unless the script does not back it): {pick['our_title']}\n\n"
             if m and pick.get("our_title") and m.group(1) in str(pick.get("url")) else "")
    if not m or youtube is None:
        return shown
    try:
        item = (youtube.videos().list(part="snippet", id=m.group(1)).execute().get("items") or [{}])[0]
    except Exception:  # noqa: BLE001 - the metadata is written from the script alone
        return shown
    sn = item.get("snippet") or {}
    if not sn:
        return shown
    return (shown + "MODEL VIDEO (the video we modelled; copy what makes viewers find and click it)\n"
            f"title: {sn.get('title', '')}\n"
            f"tags: {', '.join((sn.get('tags') or [])[:40])}\n"
            f"description (start): {str(sn.get('description', ''))[:900]}\n\n")


def model_credit(youtube: Any, spec: dict[str, Any]) -> str:
    """The creator we modelled, credited by name with a link at the end of the description (owner 2026-12-23: "include
    them, as credit"). Never in the title, tags or hashtags: they are not in our video. Empty when the API can't say."""
    url = str((spec.get("replace_model") or {}).get("url") or (spec.get("source_breakout") or {}).get("url") or "")
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)
    if not m or youtube is None:
        return ""
    try:
        name = youtube.videos().list(part="snippet", id=m.group(1)).execute()["items"][0]["snippet"]["channelTitle"].strip()
    except Exception:  # noqa: BLE001 - no name, no credit line; the video still goes out
        return ""
    return f"Inspired by {name}: https://youtu.be/{m.group(1)}" if name else ""


def apply_locked_upload_defaults(metadata: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    """Apply deterministic channel defaults after creative metadata generation."""
    normalized = dict(metadata)
    defaults = policy["upload_defaults"]
    normalized["video_language"] = defaults["video_language"]
    normalized["title_description_language"] = defaults["title_description_language"]
    return normalized


class ProductionService:
    """Runs one explicitly approved production through a checkpointed release build."""

    def __init__(
        self, root: str | Path, database: Database, youtube: Any | None = None,
        stage_listener=None,
    ):
        self.root = Path(root).resolve()
        self.database = database
        self.youtube = youtube
        self.providers = ProviderRegistry(self.root / "config/providers.json")
        self.costs = CostTracker(database, self.root / "config/provider-pricing.json")
        self.budget = MonthlyBudget(
            database, self.costs, self.root / "config/budget-policy.json"
        )
        self.runner = StageRunner(
            database, Notifier(self.root / "failure-events"), on_update=stage_listener
        )

    def _assert_authorized(self, spec: dict[str, Any]) -> None:
        if os.getenv("GOLIDE_ENABLE_PAID_PRODUCTION") != "1":
            raise RuntimeError("paid production lock is closed")
        if spec.get("production_authorized") is not True or spec.get("release", {}).get("approved") is not True:
            raise RuntimeError("production and release must both be explicitly approved")
        if spec.get("release", {}).get("channel_id") != "UCqaXVBSBz7iQsRHOupKt-3w":
            raise RuntimeError("production does not target the locked G$LIDE channel")
        voice_cfg = self.providers.config.get("voice", {})
        # 2026-11-06 (owner): Bradford on ElevenLabs or the owner's own recording; never a clone.
        if voice_cfg.get("provider") not in ("owner_recording", "elevenlabs") or voice_cfg.get("cloned_voice_allowed"):
            raise RuntimeError("narration must be the owner's recording or the approved ElevenLabs voice")

    @staticmethod
    def _storyboard_facts(spec: dict, work: Path) -> str:
        """What the storyboard artist needs to draw the real things (2026-10-23)."""
        parts = []
        source = spec.get("source_breakout") or {}
        if source.get("title"):
            parts.append("TRENDING VIDEO THIS MODELS: " + str(source["title"]) + " | "
                         + str(source.get("description", ""))[:300])
        try:
            research = json.loads((work / "research.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            research = {}
        claims = research.get("claims") or research.get("facts") or []
        lines = []
        for item in claims[:12]:
            text = item.get("claim") or item.get("text") or item.get("fact") if isinstance(item, dict) else item
            if text:
                lines.append("- " + str(text)[:220])
        if research.get("summary"):
            parts.append("STORY: " + str(research["summary"])[:600])
        if lines:
            parts.append("RESEARCH FACTS:\n" + "\n".join(lines))
        parts.append("LOOK IT UP: before describing any real, named product, vehicle, robot or device, "
                     "use web search to see what it actually looks like, and describe that real design.")
        return "\n".join(parts) + "\n"

    @staticmethod
    def _source_video_block(spec: dict) -> str:
        """The trending video this script models (2026-10-22: model it, not just reference it)."""
        b = spec.get("source_breakout") or {}
        if not b.get("title"):
            return ""
        return ("\n\nSOURCE VIDEO (the trending video we are modelling: follow its angle and the order "
                "it tells the story in, our facts and our words)\n"
                + json.dumps({k: b.get(k) for k in ("title", "channel", "views", "views_per_hour",
                                                     "duration_seconds", "description")}))

    def _recent_scripts(self, production_id: str, limit: int = 6) -> list[str]:
        """The last few published scripts, so a new one never reuses their openings."""
        records = []
        for path in (self.root / "data" / "production-records").glob("*.json"):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if record.get("production_id") != production_id and record.get("narration"):
                records.append((str(record.get("recorded_at", "")), str(record["narration"])))
        return [text for _, text in sorted(records, reverse=True)[:limit]]

    def _modelled_titles(self, spec, production_id: str, text, text_model: str,
                         candidates: list[dict]) -> list[dict]:
        """Keep candidates whose title is the source title with 1 to 3 words changed.
        Titles that fail get one cheap fix; a title still failing falls back to the
        source title plus "Now" (one word; "Explained" reads like a course, owner 2026-12-28)."""
        from ..youtube.breakouts import title_changes, title_tweak_problem

        def problem(c: dict) -> str:
            # 2026-11-10 (owner): a news channel's title is never copied; a creator-style title stands.
            if c["breakout"].get("news"):
                ours = str(c.get("model_title", "")).strip()
                return "" if ours and len(ours) <= 100 and ours.lower() != str(c["breakout"]["title"]).lower() \
                    else "write a creator-style title"
            return title_tweak_problem(c["breakout"]["title"], str(c.get("model_title", "")))

        bad = [c for c in candidates if problem(c)]
        if bad:
            ask = [{"source_title": c["breakout"]["title"], "our_title": c.get("model_title", ""),
                    "problem": problem(c), "news_channel": bool(c["breakout"].get("news"))}
                   for c in bad]
            self._reserve(spec, text_model, Usage(input_tokens=300 + 60 * len(ask), output_tokens=1500),
                          stage="trend-candidates")
            try:
                fixed = text.generate_json(
                    "Each item has a trending video's exact title (source_title). Write our_title: that "
                    "exact title with ONE to THREE words changed so it is ours. Keep its order, hook, "
                    "keywords and capitals; drop hashtags. When news_channel is true, do not copy it: write "
                    "the title a top tech creator would use for that story (to the viewer or first person, a "
                    "promise of what they will understand, the same keywords, under 70 characters). "
                    "Return the titles in the same order.",
                    json.dumps(ask), TITLE_FIX_SCHEMA, max_output_tokens=1500,
                )
                self._record_text(production_id, "trend-titles", fixed)
                for c, title in zip(bad, fixed.value.get("titles", [])):
                    c["model_title"] = str(title).strip()
            except Exception as exc:  # noqa: BLE001 - the fallback below still applies
                print(json.dumps({"status": "title_fix_failed", "error": str(exc)[:200]}))
        for c in candidates:
            source = c["breakout"]["title"]
            if c["breakout"].get("news") and not problem(c):
                c["title_changes"] = title_changes(source, c["model_title"])
                continue
            if title_tweak_problem(source, str(c.get("model_title", ""))):
                clean = " ".join(re.sub(r"#\w+", " ", source).split())
                c["model_title"] = (clean + " Now")[:100]
            c["title_changes"] = title_changes(source, c["model_title"])
        from ..youtube.breakouts import is_english
        # 2026-10-28: an English channel never publishes a title in another language.
        return [c for c in candidates if not (problem(c) if c["breakout"].get("news")
                                              else title_tweak_problem(c["breakout"]["title"], c["model_title"]))
                and is_english(c["model_title"]) and is_english(c["breakout"]["title"])]

    def _redraw_if_unclear(self, spec, part, prompt: str, target: Path, line_art, cost_model: str,
                           production_id: str, reference: Path | None = None) -> None:
        """2026-10-21: a picture that would read as an undefined block (all glow, empty, a
        tangle) is drawn once more with the problem named; the better of the two is kept.
        At most MAX_REDRAWS per video (owner: "cap it 2 per video"), counted on disk so a
        resumed run never starts the count again."""
        from ..vector.illustrate import picture_problems, vectorize
        from ..vector.scene_art import picture_size

        counter = target.parent / REDRAW_COUNTER
        used = redraws_used(counter)
        if used >= MAX_REDRAWS:
            return
        try:
            problems = picture_problems(vectorize(target))
        except Exception:  # a picture the tracer cannot read at all
            problems = ["the drawing has no clear lines; draw the object with a clean white outline"]
        if not problems:
            return
        print(json.dumps({"status": "picture_redrawn", "picture": part.picture_id, "problems": problems,
                          "redraw": used + 1, "of": MAX_REDRAWS}))
        retry = target.with_name(target.stem + "-retry.png")
        try:
            self._reserve(spec, cost_model, Usage(images=1), stage="illustrations")
            counter.write_text(str(used + 1), encoding="utf-8")  # counted before the paid call
            output = line_art.create(prompt + " FIX THESE: " + "; ".join(problems) + ".", retry,
                                     picture_size(str(spec["format"]), part),
                                     **({"reference": reference} if reference else {}))
            self._record_image(production_id, "illustrations", cost_model, output)
            if len(picture_problems(vectorize(retry))) <= len(problems):
                retry.replace(target)
        except Exception as exc:  # the first picture still stands
            print(json.dumps({"status": "picture_redraw_failed", "picture": part.picture_id,
                              "error": str(exc)[:200]}))
        finally:
            retry.unlink(missing_ok=True)

    @staticmethod
    def _stamp_thumbnail(work: Path, thumbnail: Path) -> None:
        """Typeset the opening card's line on the dark left, ending before the art (2026-10-25)."""
        try:
            from ..vector.thumbnail_style import palette_rgb, thumbnail_colors
            from ..vector.thumbnail_v2 import stamp_overlap as stamp_thumbnail
            plan = json.loads((work / "visual-plan.json").read_text(encoding="utf-8"))
            cover = plan.get("cover") or {}
            colors = thumbnail_colors(cover, plan.get("scenes") or [])
            # 2026-10-25: the thumbnail carried the opening card's line; 2026-11-05 (owner): big
            # words instead, 2 to 4 of them, written for the thumbnail (thumbnail-words.json).
            words = str(cover.get("text") or cover.get("thumbnail_text") or "")
            punch = str(cover.get("gold") or cover.get("thumbnail_punch") or "")
            big = work / "thumbnail-words.json"
            brands: list[str] = []
            if big.exists():
                chosen = json.loads(big.read_text(encoding="utf-8"))
                words, punch = str(chosen.get("words") or words), str(chosen.get("punch") or "")
                brands = [str(b) for b in chosen.get("brands") or []]
            if brands:   # 2026-11-10 (owner): the real logos of what the video is about, big, in front
                from PIL import Image as _Image
                from ..vector.logos import place
                from ..vector.thumbnail_v2 import art_left_edge
                art = _Image.open(thumbnail).convert("RGB")
                used = place(art, brands, max(0.34, min(0.56, art_left_edge(art))))
                art.save(thumbnail)
                print(json.dumps({"status": "thumbnail_logos", "asked": brands, "placed": used}))
            stamp_thumbnail(thumbnail, words, punch, palette_rgb(colors))
        except Exception as exc:  # the plain artwork still works as a thumbnail
            print(json.dumps({"status": "thumbnail_text_skipped", "error": str(exc)[:300]}))

    def _sharpen_cover_line(self, spec, production_id: str, text, text_model: str, cover: dict,
                            recent: list[dict]) -> dict:
        """The opening-card line is also the thumbnail (2026-10-25): one cheap fix when it
        repeats the title, uses the worn "Who ...?" shape or opens like a recent line."""
        from ..vector.cover import clean_cover_text
        from ..vector.cover_line import line_problems, record_line
        title = str(spec.get("title", ""))
        topic = str((spec.get("source_breakout") or {}).get("url") or spec.get("selected_topic_source") or "")
        problems = line_problems(str(cover.get("text", "")), title, recent, topic)
        if problems:
            schema = {"type": "object", "additionalProperties": False,
                      "properties": {"text": {"type": "string"}, "gold": {"type": "string"}},
                      "required": ["text", "gold"]}
            try:
                self._reserve(spec, text_model, Usage(input_tokens=1500, output_tokens=1500))
                fixed = text.generate_json(
                    "Rewrite the line that opens a GOLIDE video and is printed on its thumbnail. 3 to 6 "
                    "words, Title Case: a claim or a sharp question about this story that the title sets up "
                    "but does not say. Never repeat the title's words, never start with \"Who\", never open "
                    "like a recent line. \"gold\" is the 1 to 3 punch words copied exactly from the line.",
                    f"TITLE: {title}\nBRIEF: {str(spec.get('brief', ''))[:800]}\nLINE: {cover.get('text', '')}\n"
                    f"PROBLEMS: {'; '.join(problems)}\nRECENT LINES: "
                    + "; ".join(r.get("text", "") for r in recent),
                    schema, max_output_tokens=1500)
                self._record_text(production_id, "cover-line", fixed)
                new_text, new_gold = clean_cover_text(str(fixed.value.get("text", "")), str(fixed.value.get("gold", "")))
                if new_text and len(line_problems(new_text, title, recent, topic)) < len(problems):
                    cover["text"], cover["gold"] = new_text, new_gold
            except Exception as exc:  # the first line still stands
                print(json.dumps({"status": "cover_line_fix_failed", "error": str(exc)[:200]}))
        cover["thumbnail_text"], cover["thumbnail_punch"] = cover.get("text", ""), cover.get("gold", "")
        record_line(self.root, production_id, str(spec.get("format", "")), title, str(cover.get("text", "")), topic)
        return cover

    @staticmethod
    def _thumbnail_moment(work: Path) -> str:
        try:
            plan = json.loads((work / "visual-plan.json").read_text(encoding="utf-8"))
            return str((plan.get("cover") or {}).get("thumbnail_moment") or "")
        except (OSError, ValueError):
            return ""

    @staticmethod
    def _limit_peaks(video: Path, ceiling_db: float = -1.0) -> None:
        """2026-11-17: the kit's own mix can peak above the channel's ceiling (the Nvidia video measured +0.16 dBTP
        against -1). Only the peaks are held down, the picture is copied and nothing else in the sound changes."""
        from ..quality.audio import measure_loudness
        if measure_loudness(video)["true_peak_dbtp"] <= ceiling_db:
            return
        fixed = video.with_name(video.stem + "-limited" + video.suffix)
        # the encoder adds a little back after the limiter (+1.1 dB on the Nvidia video): measure, and go lower until
        # the finished file is under the ceiling with room to spare
        for limit_db in (-2.5, -3.5, -4.5, -6.0):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                            "-af", f"aresample=192000,alimiter=limit={10 ** (limit_db / 20):.4f}:attack=1:release=60:level=disabled,"
                                   "aresample=48000", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(fixed)], check=True)
            peak = measure_loudness(fixed)["true_peak_dbtp"]
            print(json.dumps({"status": "peaks_limited", "limit_db": limit_db, "true_peak_dbtp": peak}))
            if peak <= ceiling_db - 0.3:
                break
        fixed.replace(video)

    def _stickman_long(self, spec, work: Path, production_id: str, timed_words, narration: Path,
                       narration_seconds: float, video_path: Path, research) -> None:
        """A long video in the Stickman style: the ReachMora engine (vendor/reachmora) fed with the words as they were
        spoken (so its sentences are exactly the voice), our word timings, and a storyboard written by the model
        from the kit's story format. Runs once; the finished MP4 (picture, the kit's music and sound) is the video."""
        from ..edit.pipeline import settings
        from ..providers.openai_text import OpenAITextProvider
        from ..stickman import longform

        conf = settings().get("stickman") or {}
        project = work / "stickman"
        writer = OpenAITextProvider(conf.get("model", "gpt-5.6-sol"), conf.get("reasoning_effort", "medium"))

        def stage() -> None:
            spoken = " ".join(str(w.get("word", "")).strip() for w in timed_words if str(w.get("word", "")).strip())
            doc = longform.prepare(project, spoken, timed_words, narration_seconds, narration)
            if not (project / "story.json").exists():
                self._reserve(spec, writer.model, Usage(input_tokens=30000, output_tokens=30000))
                left = longform.storyboard(
                    writer, project, str(spec.get("title") or "GOLIDE"), doc, research,
                    record=lambda name, out: self.costs.record_text(production_id, name, writer.model, out))
                if left:
                    print(json.dumps({"status": "stickman_plan_warnings_left", "warnings": left[:10]}))
                (project / "checked").write_text("ok\n")
            elif not (project / "checked").exists():
                # 2026-11-17: a run that stopped after the story was written (paid for) but before its collision
                # check finished: check and clean the saved story, never write it again
                longform.fix_story_icons(project)
                left = longform.warnings(longform.kit("plan", project, timeout=900))
                print(json.dumps({"status": "stickman_saved_story_checked", "warnings": left[:10]}))
                longform.clean_up(project)
                (project / "checked").write_text("ok\n")
            mp4 = longform.render(project, conf.get("res"))
            video_path.parent.mkdir(parents=True, exist_ok=True)
            video_path.write_bytes(mp4.read_bytes())

        self.runner.run(production_id, "render-stickman-v1", stage, attempts=1)
        story = json.loads((project / "story.json").read_text(encoding="utf-8"))
        timing_doc = json.loads((project / "timing.json").read_text(encoding="utf-8"))
        starts = {s["i"]: s["start"] for s in timing_doc["sentences"]}
        scenes = []
        for k, shot in enumerate(story.get("shots") or []):
            s = shot.get("s") or []
            if s and s[0] in starts:
                scenes.append({"id": f"scene-{k:03d}", "start": starts[s[0]], "visual": shot.get("kind", "wide"),
                               "visual_caption": shot.get("kind", "wide")})
        for a, b in zip(scenes, scenes[1:] + [{"start": narration_seconds}]):
            a["end"] = b["start"]
            a["duration"] = round(a["end"] - a["start"], 3)
        (work / "storyboard-vector.json").write_text(json.dumps({"renderer": "stickman", "scenes": scenes}, indent=2) + "\n",
                                                     encoding="utf-8")

    def _goli_layer(self, spec, work: Path, production_id: str, narration: Path, video_path: Path) -> None:
        """Goli beside a finished Stickman video (stickman/goli_layer.py): the video in a framed panel, Goli standing
        beside it with his mouth on the voice and reactions on the story's events; the video's own sound is kept."""
        from ..edit.pipeline import outfit_today
        from ..stickman import goli_layer, longform

        fmt = str(spec["format"])
        made = video_path.with_name("stickman-only.mp4")

        def stage() -> None:
            if not made.exists():
                shutil.copy(video_path, made)
            duration = goli_layer._duration(made)
            if fmt != "long":      # owner 2026-11-17: Goli beside Stickman is long only (a Short runs without him)
                raise RuntimeError("Goli beside Stickman is for long videos only")
            poses = goli_layer.reactions_long(work / "stickman", duration)
            pauses = longform.gaps(work / "stickman")
            goli_layer.add(fmt, made, narration, work / "goli-layer", video_path, outfit_today(work / "edit"), poses, pauses)

        self.runner.run(production_id, "goli-layer-v1", stage, attempts=1)

    def _shorts3d_short(self, spec, work: Path, production_id: str, timed_words, narration: Path,
                        narration_seconds: float, video_path: Path) -> bool:
        """A Short in the 3D Shorts engine (owner 2026-11-22: "Bingo. Now this is the direction"; src/golide_engine/
        shorts3d). Sol writes ONE open storyboard (any place, any thing, any action from the script), saved at once under a fingerprint of the recording and never paid
        for twice; it is repaired for free (shorts3d/board.py) and the director frames and checks every shot; frames
        render across GitHub machines (shorts3d/remote.py); captions, the voice and Discipline Finishes go on here."""
        import hashlib
        from ..edit.pipeline import settings
        from ..providers.openai_text import OpenAITextProvider
        from ..shorts3d import board as board3d, build as build3d, lessons as lessons3d, remote as remote3d
        from ..storage.r2 import r2_store_from_environment

        if not 45.0 <= float(narration_seconds) <= 75.0:     # owner 2026-11-18: every Short is 45-75 s, no two ways
            raise RuntimeError(f"3D Short: the recording is {narration_seconds:.1f} s; a Short is 45-75 s")
        conf = settings().get("shorts3d") or {}
        folder = work / "shorts3d"
        folder.mkdir(parents=True, exist_ok=True)
        words = build3d.scene_words(timed_words, None)
        writer = OpenAITextProvider(conf.get("model", "gpt-5.6-sol"), conf.get("reasoning_effort", "medium"))
        store = r2_store_from_environment()
        mark = hashlib.sha256(json.dumps([[w["word"], round(w["start"], 2)] for w in words]
                                         + [round(float(narration_seconds), 2)]).encode()).hexdigest()[:24]
        saved_key = f"shorts3d-board-v2/{mark}.json"   # v2: the open storyboard (owner 2026-11-23); old office boards are never reused
        board_file = folder / "board.json"

        def saved() -> dict[str, Any] | None:
            if board_file.exists():
                return json.loads(board_file.read_text(encoding="utf-8"))
            if store is None:
                return None
            try:
                with urllib.request.urlopen(store.resolve(f"r2://{saved_key}", expires_seconds=600), timeout=30) as r:
                    return json.loads(r.read().decode("utf-8"))
            except Exception:  # noqa: BLE001 - nothing saved yet: Sol writes it (once)
                return None

        def stage() -> None:
            raw = saved()
            learned = lessons3d.for_sol(lessons3d.load(store))      # owner 2026-11-24: the engine learns from every film
            if raw is None:
                ins = board3d.instructions(learned)
                est = board3d.estimate_input_tokens(ins + board3d.request(str(spec.get("title") or ""), words, board3d.phrases(words)))
                self._reserve(spec, writer.model, Usage(input_tokens=est, output_tokens=board3d.max_output_tokens(est)))
                raw, out = board3d.write(writer, str(spec.get("title") or "GOLIDE"), words, learned)
                before = self.costs.total(production_id)
                self.costs.record(production_id, "shorts3d-storyboard", "openai", writer.model,
                                  Usage(input_tokens=out.input_tokens, cached_input_tokens=out.cached_input_tokens,
                                        output_tokens=out.output_tokens), out.request_id)
                print(json.dumps({"status": "shorts3d_storyboard_written", "input_tokens": out.input_tokens,
                                  "output_tokens": out.output_tokens,
                                  "cost_usd": round(self.costs.total(production_id) - before, 4)}), flush=True)
                board_file.write_text(json.dumps(raw), encoding="utf-8")     # saved at once: never paid for twice
                if store is not None:
                    try:
                        store.put_object(saved_key, json.dumps(raw).encode("utf-8"), "application/json")
                    except Exception as error:  # noqa: BLE001 - kept on this machine; the video goes on
                        print(json.dumps({"status": "shorts3d_storyboard_not_saved", "error": str(error)[:200]}))
            fixed, notes = board3d.repair(raw, words)
            for n in notes:
                print(json.dumps({"status": "shorts3d_storyboard_repaired", "note": n}))
            cover = board3d.coverage(fixed, words)
            print(json.dumps({"status": "shorts3d_sentences", "sentences": len(cover),
                              "short": [c["sentence"] for c in cover if c["short"]]}))
            (folder / "board-fixed.json").write_text(json.dumps(fixed, indent=1), encoding="utf-8")
            try:
                picture = remote3d.render(production_id, fixed, words, folder / "picture.mp4",
                                          parts=int(conf.get("parts", remote3d.PARTS)))
            finally:
                try:
                    rep = remote3d.get(production_id, "report.json")
                    print(json.dumps({"status": "shorts3d_lessons",
                                      **lessons3d.learn(store, notes, json.loads(rep) if rep else None, cover, fixed)}))
                except Exception as error:  # noqa: BLE001 - learning never stops a video
                    print(json.dumps({"status": "shorts3d_lessons_failed", "error": str(error)[:200]}))
            build3d.finish(picture, words, narration, folder / "finish", video_path)

        self.runner.run(production_id, "render-shorts3d-v1", stage, attempts=1)
        if not video_path.exists():
            raise RuntimeError("3D Short: the render did not make a video (the storyboard is kept; re-run renders it again)")
        fixed = json.loads((folder / "board-fixed.json").read_text(encoding="utf-8"))
        starts = [words[s["from"]]["start"] if s["from"] else 0.0 for s in fixed["shots"]] + [words[-1]["end"]]
        scenes = [{"id": f"scene-{k:03d}", "start": round(a, 3), "end": round(b, 3), "duration": round(b - a, 3),
                   "visual": "shorts3d", "visual_caption": "3D"} for k, (a, b) in enumerate(zip(starts, starts[1:]))]
        (work / "storyboard-vector.json").write_text(json.dumps({"renderer": "shorts3d", "scenes": scenes}, indent=2) + "\n",
                                                     encoding="utf-8")
        if conf.get("hold_private", True):
            self._hold_private = getattr(self, "_hold_private", set()) | {production_id}
        return True

    def _record_text(self, production_id: str, stage: str, output: ProviderOutput) -> None:
        self.costs.record_text(production_id, stage, self.providers.config["text"]["model"], output)

    def _record_image(self, production_id: str, stage: str, fallback_model: str, output: ProviderOutput) -> None:
        # Published per-image output prices are the predictable reservation unit.
        # Request IDs remain attached for provider reconciliation and audit.
        self.costs.record(
            production_id, stage, "openai", fallback_model,
            Usage(images=1), output.request_id,
        )

    def _budget(self, spec: dict[str, Any]) -> None:
        spent = self.costs.total(spec["id"])
        if spent > float(spec["max_cost_usd"]):
            raise RuntimeError(f"production cost ${spent:.4f} exceeded ${float(spec['max_cost_usd']):.2f} ceiling")

    @staticmethod
    def _require_absent(path: Path, stage: str) -> None:
        if path.exists():
            raise RuntimeError(f"{stage} has an uncheckpointed artifact at {path}; reconcile it instead of repeating a paid request")

    def _reserve(
        self,
        spec: dict[str, Any],
        model: str,
        usage: Usage,
        provider: str = "openai",
        stage: str = "paid-request",
    ) -> None:
        self.budget.reserve(spec, model, usage, provider=provider, stage=stage)

    def _small_ask(self, spec: dict[str, Any], production_id: str, text: Any, text_model: str):
        """A small question to the text model (the cheap one), paid for and recorded like every other call."""
        def ask(instructions: str, packet: str, schema: dict, max_output_tokens: int, label: str) -> dict:
            self._reserve(spec, text_model, Usage(input_tokens=len(packet) // 3 + 1500, output_tokens=max_output_tokens))
            out = text.generate_json(instructions, packet, schema, max_output_tokens=max_output_tokens + 4000)
            self._record_text(production_id, label, out)
            return dict(out.value)
        return ask

    def _footage_source(self, ref: str, production_id: str) -> Path:
        """His upload on this machine, outside the folders kept between runs (it can be gigabytes)."""
        from ..edit.footage import fetch
        return fetch(ref, self.root / ".footage" / production_id / "source.mov")

    def _own_footage(self, spec: dict[str, Any], ref: str, work: Path, production_id: str, text: Any, text_model: str) -> dict[str, Any]:
        """The cut of his own video, once; its words, sound and plan take the places a script and a recording have."""
        from ..edit import footage
        from .external import owner_script_plan
        kept = work / "footage"
        if not ((kept / "cut.json").exists() and (kept / "voice.wav").exists()):
            footage.plan_cut(self._footage_source(ref, production_id), kept, str(spec["format"]),
                             self._small_ask(spec, production_id, text, text_model))
        cut = json.loads((kept / "cut.json").read_text(encoding="utf-8"))
        voice = kept / "voice.wav"
        if not (work / "timed-words-owner.json").exists():
            plan = owner_script_plan(cut["script"], "")
            (work / "scene-plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
            (work / "script.txt").write_text(cut["script"] + "\n", encoding="utf-8")
            (work / "owner-voice-ref.txt").write_text(str(voice) + "\n", encoding="utf-8")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), "-ac", "1", "-ar", "44100", str(work / "narration-owner.wav")], check=True)
            shutil.copyfile(kept / "words.json", work / "timed-words-owner.json")
        return {**spec, "owner_voice_media_ref": str(voice), "video_style": "footage",
                "external": {**spec["external"], "script": cut["script"]}}

    @staticmethod
    def _duration(audio: Path) -> float:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(audio)],
            capture_output=True, text=True, check=True,
        )
        return float(result.stdout.strip())

    @staticmethod
    def _safe_id(value: str) -> str:
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value):
            raise RuntimeError(f"unsafe generated identifier: {value!r}")
        return value

    @staticmethod
    def _fit_annotation(raw: dict[str, Any] | None, beat_duration: float) -> dict[str, Any]:
        """Fit model-authored annotation timing inside its authoritative narration beat."""
        annotation = dict(raw or {})
        if annotation.get("kind", "none") == "none":
            return annotation
        beat = max(0.0, float(beat_duration))
        if beat <= 0.02:
            return {"kind": "none"}
        start = max(0.0, min(float(annotation.get("start_offset", 0)), beat - 0.01))
        remaining = beat - start
        duration = max(0.001, min(float(annotation.get("duration", remaining)), remaining))
        annotation["start_offset"] = round(start, 6)
        annotation["duration"] = round(duration, 6)
        return annotation

    @classmethod
    def _normalize_editorial_intent(
        cls, storyboard: dict[str, Any], policy: dict[str, Any]
    ) -> dict[str, Any]:
        """Enforce premium rhythm without repeating a paid planning request."""
        normalized = json.loads(json.dumps(storyboard))
        scenes = normalized.get("scenes", [])
        if not scenes:
            return normalized
        rules = policy["editorial"]

        def spread(indices: list[int], limit: int) -> set[int]:
            if len(indices) <= limit:
                return set(indices)
            if limit <= 0:
                return set()
            if limit == 1:
                return {indices[len(indices) // 2]}
            return {
                indices[round(position * (len(indices) - 1) / (limit - 1))]
                for position in range(limit)
            }

        non_cuts = [
            index for index, scene in enumerate(scenes)
            if (scene.get("motion") or {}).get("transition") != "cut"
        ]
        keep_transitions = spread(
            non_cuts,
            int(len(scenes) * float(rules["maximum_non_cut_transition_ratio"])),
        )
        cue_indices = [
            index for index, scene in enumerate(scenes)
            if (scene.get("motion") or {}).get("audio_cue", "none") != "none"
        ]
        keep_cues = spread(
            cue_indices,
            int(len(scenes) * float(rules["maximum_sfx_beat_ratio"])),
        )
        strong_indices = [
            index for index, scene in enumerate(scenes)
            if (scene.get("motion") or {}).get("intensity") == "strong"
        ]
        keep_strong = spread(
            strong_indices,
            int(len(scenes) * float(rules["maximum_strong_motion_ratio"])),
        )

        last_impact = -100.0
        for index, scene in enumerate(scenes):
            motion = scene.setdefault("motion", {})
            if index in non_cuts and index not in keep_transitions:
                motion["transition"] = "cut"
            if index in cue_indices and index not in keep_cues:
                motion["audio_cue"] = "none"
            if index in strong_indices and index not in keep_strong:
                motion["intensity"] = "medium"
            if motion.get("audio_cue") == "impact":
                start = float(scene.get("start", 0))
                if start - last_impact < float(rules["minimum_impact_spacing_seconds"]):
                    motion["audio_cue"] = "tick"
                else:
                    last_impact = start
            motion["annotation"] = cls._fit_annotation(
                motion.get("annotation"), float(scene.get("duration", 0))
            )
        return normalized

    @staticmethod
    def _build_recovery_storyboard(
        beats: list[dict[str, Any]], primary_limit: int
    ) -> list[dict[str, Any]]:
        """Build a deterministic no-text-API storyboard after a failed paid planner call."""
        if not beats:
            return []
        asset_count = min(primary_limit, len(beats))
        roles = ["CONTEXT", "PROCESS", "CAUSE_EFFECT", "CONTRAST", "REVEAL", "DATA"]
        motion_types = [
            "push-in", "pan-left", "reframe", "pull-out", "pan-right", "layer-reveal",
        ]
        templates: list[dict[str, str]] = []
        for slot in range(asset_count):
            representative_index = (
                0 if asset_count == 1
                else round(slot * (len(beats) - 1) / (asset_count - 1))
            )
            representative = str(beats[representative_index]["text"])
            prompt_excerpt = " ".join(representative.split()[:18]).rstrip(".,;:!?")
            templates.append({
                "asset_key": f"recovery-visual-{slot:02d}",
                "visual_role": roles[slot % len(roles)],
                "visual_prompt": (
                    "Blue and gold paper-cut scientific explainer scene showing "
                    f"{prompt_excerpt}. Clean mechanism or diagram composition, no readable text."
                ),
            })

        scenes: list[dict[str, Any]] = []
        for index, beat in enumerate(beats):
            base_slot = min(asset_count - 1, (index * asset_count) // len(beats))
            slot = (base_slot + (index % 2)) % asset_count
            template = templates[slot]
            caption = " ".join(str(beat["text"]).split()[:6]).rstrip(".,;:!?")
            duration = max(0.05, float(beat["duration"]))
            secondary_assets = []
            if index % 4 == 0 and asset_count > 1:
                detail = templates[(slot + 1) % asset_count]
                start_offset = min(0.10, max(0.0, duration - 0.01))
                secondary_assets.append({
                    "asset_key": detail["asset_key"],
                    "visual_prompt": detail["visual_prompt"],
                    "role": "detail",
                    "position": "right" if index % 8 == 0 else "left",
                    "scale": 0.42,
                    "entrance": "fade",
                    "start_offset": round(start_offset, 6),
                    "duration": round(max(0.01, duration - start_offset), 6),
                })
            scenes.append({
                "beat_id": beat["id"],
                "asset_key": template["asset_key"],
                "visual_role": template["visual_role"],
                "visual_caption": caption,
                "visual_prompt": template["visual_prompt"],
                "motion": {
                    "type": motion_types[index % len(motion_types)],
                    "intensity": "strong" if index % 8 == 0 else "medium",
                    "transition": "match-cut" if index % 5 == 0 else "cut",
                    "easing": "ease-in-out",
                    "emphasis": caption,
                    "audio_cue": "tick" if index % 7 == 0 else "none",
                    "annotation": {"kind": "none"},
                },
                "secondary_assets": secondary_assets,
                "subject_bounds": [],
            })
        return scenes

    def run(self, spec_path: str | Path) -> Path:
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
        self._assert_authorized(spec)
        self.database.initialize()
        self.database.upsert_production(spec, "running")
        production_id = spec["id"]
        work = self.root / "productions" / production_id
        work.mkdir(parents=True, exist_ok=True)
        # 2026-11-18 (owner: "remove the broken stuff"): spec.fresh_start = a new token wipes this production's work
        # files and step records once, so a run stopped halfway can never leave half-made files behind for the next
        fresh = str(spec.get("fresh_start") or "")
        marker = work / ".fresh-start"
        if fresh and (not marker.exists() or marker.read_text(encoding="utf-8").strip() != fresh):
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True, exist_ok=True)
            self.database.execute("DELETE FROM stage_runs WHERE production_id=?", (production_id,))
            marker.write_text(fresh + "\n", encoding="utf-8")
            print(json.dumps({"status": "fresh_start", "production_id": production_id}))
        # 2026-11-21 (owner: "do it one more time"): spec.redo_picture = a new token remakes only the PICTURE once
        # (storyboard, Stickman, Goli layer, captions, QA, package). The script, research and the paid voice stay.
        redo = str(spec.get("redo_picture") or "")
        redo_marker = work / ".redo-picture"
        if redo and (not redo_marker.exists() or redo_marker.read_text(encoding="utf-8").strip() != redo):
            # owner 2026-11-21: the storyboard is never deleted; the errors come after it. Only drawn output goes.
            keep = {"story.json", "timing.json", "script.txt"}
            sm = work / "stickman"
            if sm.is_dir():
                for path in sm.iterdir():
                    if path.name not in keep:
                        shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
            for name in ("goli-layer", "stickman-captions", "edit", "qa-report.json"):
                path = work / name
                shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
            shutil.rmtree(self.root / "build" / production_id, ignore_errors=True)
            shutil.rmtree(self.root / "release-packages" / production_id, ignore_errors=True)
            (self.root / "release-packages" / f"{production_id}.zip").unlink(missing_ok=True)
            stages = ("render-stickman-v1", "render-stickman-short-v1", "render-stickman-short-v2", "goli-layer-v1", "render-vector-v1",
                      "render-edit-v1", "qa", "release")
            self.database.execute(f"DELETE FROM stage_runs WHERE production_id=? AND stage IN ({','.join('?' for _ in stages)})",
                                  (production_id, *stages))
            redo_marker.write_text(redo + "\n", encoding="utf-8")
            print(json.dumps({"status": "redo_picture", "production_id": production_id}))

        # Validate every paid unit before the first API request.
        text_model = self.providers.config["text"]["model"]
        orientation = "portrait" if spec["format"] == "short" else "landscape"
        support_image_cost_model = f"{self.providers.config['assets']['support_model']}-medium-{orientation}"  # 2026-11-05: gpt-image-1-mini retires 1 Dec
        hero_image_cost_model = f"gpt-image-2-medium-{orientation}"
        thumbnail_cost_model = "gpt-image-2-medium-landscape"
        self.costs.require_rate(text_model, "input_per_million_tokens")
        self.costs.require_rate(text_model, "output_per_million_tokens")
        self.costs.require_rate(support_image_cost_model, "fallback_per_image")
        self.costs.require_rate(hero_image_cost_model, "fallback_per_image")
        self.costs.require_rate(thumbnail_cost_model, "fallback_per_image")
        self.costs.require_rate("gpt-image-2-text-input", "input_per_million_tokens")
        self.costs.require_rate("gpt-image-2-image-input", "input_per_million_tokens")
        self.costs.require_rate("gpt-image-2-image-output", "output_per_million_tokens")
        self.costs.require_rate("web-search", "per_tool_call")
        text = self.providers.text(live=True)
        # 2026-11-03: an external video started by hand in Studio skips topic discovery,
        # research and script writing; the owner's script and recording drive it.
        from .external import is_external, owner_script_plan, external_info, external_research
        external = is_external(spec)
        # 2026-12-25 (owner): "My video": he uploads only the video; it is cut here, and what he says in the cut is the
        # script, the voice and the captions of everything that follows
        own_video = str(external_info(spec).get("video_ref") or "") if external else ""
        if own_video:
            spec = self._own_footage(spec, own_video, work, production_id, text, text_model)
        # 2026-11-10 (owner): "Replace script" in Studio: the pasted video becomes today's model.
        from .owner_changes import apply_new_topic, apply_replace, keep_replaced
        if not external:
            apply_new_topic(spec, Path(spec_path), work, self.database, production_id)
            if not apply_replace(spec, Path(spec_path), work, self.database, production_id, self.youtube,
                                 ask=self._small_ask(spec, production_id, text, text_model)):
                keep_replaced(spec, Path(spec_path), work)

        demand_path = work / "platform-demand.json"
        # 2026-10-22: once a topic is chosen it is locked. A resumed run (after the owner's
        # recording) used to choose again and swapped the Roadster video's title for another
        # candidate's ("Apple CEO John Ternus..."), while the script and visuals stayed.
        topic_locked = bool(spec.get("selected_topic_source")) and \
            spec.get("platform_demand", {}).get("verdict") == "pass"
        if self.youtube is not None and not topic_locked and not external:
            gate = YouTubeDemandGate(self.youtube, self.database)
            # Scheduled automation specs are deliberately generic. They must always
            # discover and compare fresh niche topics rather than allowing the generic
            # seed query (or an old trial topic) to become the production topic.
            requires_fresh_topic = (
                spec.get("purpose") == "channel-automation"
                and not spec.get("topic_candidates")
            )
            try:
                if requires_fresh_topic:
                    raise TopicDemandRejected("scheduled automation requires fresh topic discovery")
                # A breakout candidate always wins, here as in the fresh-discovery path.
                from ..youtube.pulse import choose as choose_breakout_first
                candidate, demand = choose_breakout_first(gate, spec)
            except TopicDemandRejected:
                candidate_path = work / "trend-candidates.json"

                def trend_candidate_stage():
                    self._require_absent(candidate_path, "trend-candidates")
                    seeds = gate.trending_seeds()
                    if not seeds:
                        raise TopicDemandRejected(
                            "the YouTube trend feed returned no usable Science & Technology seeds"
                        )
                    recent_titles = [
                        row["title"] for row in self.database.rows(
                            "SELECT title FROM productions WHERE production_id<>? ORDER BY updated_at DESC LIMIT 25",
                            (production_id,),
                        )
                        if row.get("title")
                    ]
                    seed_packet = json.dumps(
                        [{
                            "title": item["title"],
                            "markets": item.get("markets", []),
                            "views_per_day": item.get("views_per_day", 0),
                        } for item in seeds[:60]],
                        separators=(",", ":"),
                    )
                    self._reserve(
                        spec,
                        text_model,
                        Usage(
                            input_tokens=max(1, (len(spec["brief"]) + len(seed_packet)) // 4),
                            output_tokens=3000,
                        ),
                        stage="trend-candidates",
                    )
                    from ..youtube.breakouts import BREAKOUT_RULES, find_breakouts
                    from ..youtube.pulse import fresh_headlines

                    headlines = json.dumps(fresh_headlines(), separators=(",", ":"))
                    # 2026-10-21: YouTube decides the topic; the news only supplies facts.
                    # 2026-10-22: same format only, numbers bar, and NO news fallback: with
                    # no trending video to model there is no script that day.
                    fmt = str(spec["format"])
                    # 2026-11-06 (owner): a video can carry a topic focus (search terms and a
                    # wider window), e.g. the Binance heist: the big story of the week can be
                    # a week old and live outside the tech feeds. Same modelling after that.
                    focus = spec.get("topic_focus") or {}
                    focus_queries = tuple(str(q) for q in focus.get("queries", []) if str(q).strip())
                    try:
                        if focus_queries:
                            breakouts = find_breakouts(self.youtube, fmt, queries=focus_queries,
                                                       hours=int(focus.get("hours", 240)))
                        else:
                            breakouts = find_breakouts(self.youtube, fmt)
                    except Exception as exc:  # noqa: BLE001
                        print(json.dumps({"status": "breakouts_unavailable", "error": str(exc)[:200]}))
                        breakouts = []
                    # 2026-11-05 (owner): never model the same video twice. The same channel is
                    # fine, a different video of theirs; the "F-You" source was picked again 2 days on.
                    # 2026-11-22 (owner): the morning pick shown in Studio is the video this slot makes when he
                    # pasted nothing (the same video he may have fetched a transcript for).
                    pick = spec.get("suggested_model") or {}
                    if pick.get("url") and not (spec.get("topic_focus") or {}).get("queries"):
                        breakouts = [dict(pick)]
                    elif fmt == "short" and not focus_queries:      # owner 2026-12-24: Shorts are stories
                        from ..engine.storyteller import choose_story
                        from .history import used_source_videos as _made, video_key as _key
                        gone = _made(production_id)
                        breakouts = choose_story(self._small_ask(spec, production_id, text, text_model),
                                                 [b for b in breakouts if _key(b.get("url", "")) not in gone], recent_titles) or breakouts
                    elif fmt == "long" and not focus_queries:       # owner 2026-12-27: trending in the last 48 hours leads
                        from ..youtube.trending import first as trending_first
                        breakouts = trending_first(self.youtube, self._small_ask(spec, production_id, text, text_model),
                                                   recent_titles) + breakouts
                    from .history import used_source_videos, video_key
                    used = used_source_videos(production_id) | {video_key(u) for u in spec.get("rejected_models") or []}
                    from ..youtube.breakouts import makeable
                    breakouts = [b for b in breakouts if video_key(b.get("url", "")) not in used and makeable(b)]
                    (work / "breakouts.json").write_text(json.dumps(breakouts, indent=2) + "\n", encoding="utf-8")
                    if not breakouts:
                        raise TopicDemandRejected(
                            f"no trending {fmt} video cleared the numbers bar in the last 96 hours, "
                            "so there is nothing to model today"
                        )
                    instructions = (
                        "Create 3 to 5 GOLIDE video topic candidates built on the YouTube BREAKOUTS below.\n\n"
                        + BREAKOUT_RULES
                        + "\nEach candidate needs a concise search query, a brief (what the video explains in "
                        "plain words and the science or engineering underneath), an evidence summary, one direct "
                        "credible source URL found through web search (the company, the original report or a "
                        "major outlet), broke_on and science_angle. Reject rumours and unsupported claims."
                    )
                    packet = (f"CURRENT BRIEF\n{spec['brief']}\n\nBREAKOUTS\n"
                              + json.dumps([{k: b.get(k) for k in ("title", "channel", "news", "views", "views_per_hour",
                                                                    "breakout", "hours_old", "duration_seconds",
                                                                    "description")}
                                            for b in breakouts], separators=(",", ":"))
                              + f"\n\nRECENT GOLIDE TITLES (never repeat one of these titles. The same subject may come back only "
                              f"from a different video, told from a different angle under a different title)\n"
                              f"{json.dumps(recent_titles)}\n\nFRESH HEADLINES (facts only)\n{headlines}")
                    output = text.generate_json(
                        instructions,
                        packet,
                        TREND_CANDIDATES_SCHEMA,
                        web_search=True,
                        # 2026-10-19: 3,000 cut the answer off once trend fields and
                        # headlines were added (the budget includes reasoning).
                        max_output_tokens=12000,
                    )
                    candidates = []
                    for item in output.value["candidates"]:
                        url = item["authoritative_source_url"].strip()
                        if not url.startswith(("https://", "http://")):
                            continue
                        seed_demand = gate.evaluate_trending_candidate(
                            item.get("query") or item["title"],
                            spec["format"],
                            seeds,
                        )
                        source = int(item.get("source_breakout", -1))
                        candidates.append({
                            **item,
                            "evidence_valid": True,
                            "platform_seed_demand": asdict(seed_demand),
                            **({"breakout": breakouts[source]} if 0 <= source < len(breakouts) else {}),
                        })
                    # Every candidate models a trending video, and its title is that video's
                    # title with one to three words changed (checked here, not trusted).
                    candidates = self._modelled_titles(spec, production_id, text, text_model,
                                                       [c for c in candidates if c.get("breakout")])
                    # 2026-11-05 (owner): never the same title on our channel twice.
                    from .history import title_key, used_titles
                    taken = used_titles(production_id) | {title_key(t) for t in recent_titles}
                    candidates = [c for c in candidates if title_key(c.get("model_title") or c.get("title", "")) not in taken]
                    if not candidates:
                        raise TopicDemandRejected(
                            "no candidate modelled a trending video with a properly tweaked, unused title"
                        )
                    from ..youtube.pulse import attach as attach_pulse
                    attach_pulse(self.youtube, candidates)
                    candidate_path.write_text(
                        json.dumps({"candidates": candidates}, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    self._record_text(production_id, "trend-candidates", output)
                    self.costs.record(
                        production_id, "trend-candidates-search", "openai",
                        "web-search", Usage(tool_calls=1),
                    )

                self.runner.run(
                    production_id, "trend-candidates", trend_candidate_stage, attempts=1
                )
                packet = json.loads(candidate_path.read_text(encoding="utf-8"))
                candidates = packet["candidates"]
                if any(
                    "platform_seed_demand" not in item for item in candidates
                ):
                    current_seeds = gate.trending_seeds()
                    if not current_seeds:
                        raise TopicDemandRejected(
                            "the YouTube trend feed returned no usable Science & Technology seeds"
                        )
                    for item in candidates:
                        item["platform_seed_demand"] = asdict(
                            gate.evaluate_trending_candidate(
                                item.get("query") or item["title"],
                                spec["format"],
                                current_seeds,
                            )
                        )
                    candidate_path.write_text(
                        json.dumps({"candidates": candidates}, indent=2) + "\n",
                        encoding="utf-8",
                    )
                spec["topic_candidates"] = candidates
                from ..youtube.pulse import choose as choose_with_pulse
                candidate, demand = choose_with_pulse(gate, spec)

            spec["brief"] = candidate["brief"]
            spec["title"] = candidate.get("model_title") or candidate.get("title", spec.get("title", production_id))
            if candidate.get("breakout"):
                # The YouTube title is modelled on the winning video's title (2026-10-21).
                spec["model_title"] = str(candidate.get("model_title") or candidate["title"]).strip()
                spec["source_breakout"] = candidate["breakout"]
                report_modelled(spec, candidate["breakout"])
                # owner 2026-11-22: the month's model channels suggest the style (Crayon Capital -> Stickman + Goli,
                # the AI how-to channels -> Goli); the owner's own pick in Studio always wins.
                if not spec.get("video_style") and candidate["breakout"].get("style"):
                    spec["video_style"] = str(candidate["breakout"]["style"])
            spec["platform_demand"] = asdict(demand)
            spec["selected_topic_source"] = candidate.get("authoritative_source_url")
            Path(spec_path).write_text(
                json.dumps(spec, indent=2) + "\n", encoding="utf-8"
            )
            demand_path.write_text(
                json.dumps(spec["platform_demand"], indent=2) + "\n",
                encoding="utf-8",
            )
            self.database.upsert_production(spec, "running")
        elif not external and spec.get("platform_demand", {}).get("verdict") != "pass":
            raise TopicDemandRejected(
                "platform-wide YouTube demand validation is required before production"
            )

        adjustment = FeedbackEngine(self.database).adjustment(spec["format"], spec.get("generation_parameters", {}))
        score = score_concept(spec["format"], spec["concept"]["scores"], adjustment)
        if score.verdict != "produce" and not external:
            raise RuntimeError(f"concept is not production-ready: {score.verdict} {score.blockers}")
        (work / "concept-score.json").write_text(json.dumps({"total": score.total, "verdict": score.verdict, "feedback_adjustment": adjustment}, indent=2) + "\n", encoding="utf-8")

        research_path = work / "research.json"
        def research_stage():
            self._require_absent(research_path, "research")
            self._reserve(spec, text_model, Usage(input_tokens=max(1, len(spec["brief"]) // 4), output_tokens=12000))
            output = text.generate_json(
                "Research only verifiable claims for an original G$LIDE explainer. Every claim requires a direct source URL. Reject sensational claims unsupported by evidence."
                + RESEARCH_RULE,
                topic_packet(spec) + "BRIEF\n" + spec["brief"], RESEARCH_SCHEMA, web_search=True,
            )
            research_path.write_text(json.dumps(output.value, indent=2) + "\n", encoding="utf-8")
            self._record_text(production_id, "research", output)
            self.costs.record(production_id, "research-search", "openai", "web-search", Usage(tool_calls=1))
        def own_script_research():
            # owner 2026-12-25: a pasted script is only another way in, "after that the pipeline was to be same". The daily
            # research runs before the script is written, so it was lost here and the storyboard had no real pages to show
            from .external import SCRIPT_RESEARCH, merge_research
            self._require_absent(research_path, "research")
            words = str(external_info(spec).get("script", ""))
            self._reserve(spec, text_model, Usage(input_tokens=len(words) // 3 + 2000, output_tokens=12000))
            output = text.generate_json(SCRIPT_RESEARCH, f"TITLE: {external_info(spec).get('title') or ''}\n\nTHE FINISHED SCRIPT\n{words}",
                                        RESEARCH_SCHEMA, web_search=True)
            found = merge_research(external_research(spec), dict(output.value))
            research_path.write_text(json.dumps(found, indent=2) + "\n", encoding="utf-8")
            self._record_text(production_id, "research", output)
            self.costs.record(production_id, "research-search", "openai", "web-search", Usage(tool_calls=1))
            print(json.dumps({"status": "own_script_research", "pages": sorted({c["source_url"] for c in found["claims"] if c.get("source_url")})}))
        if external and own_video:             # his own footage has its own pipeline (edit/footage.py)
            if not research_path.exists():
                research_path.write_text(json.dumps(external_research(spec), indent=2) + "\n", encoding="utf-8")
        elif external:
            if not research_path.exists():
                self.runner.run(production_id, "research", own_script_research)
        else:
            self.runner.run(production_id, "research", research_stage)
        # An owner-approved topic change ships its own research next to the
        # script override (production-queue/<id>.research.json).
        research_override = self.root / "production-queue" / f"{production_id}.research.json"
        if research_override.exists():
            research_path.write_text(research_override.read_text(encoding="utf-8"), encoding="utf-8")
        research = json.loads(research_path.read_text(encoding="utf-8"))
        # 2026-11-12 (owner): no script and no voice for a topic the research could not verify
        if (problem := core_problem(research)) and not (work / "script.txt").exists():
            # 2026-11-17 (owner, after the Nvidia link stopped with no script): a video HE pasted is his call. The
            # script is written from what the research did verify, and he reads and edits it in Studio before any
            # voice; only a topic the engine picked itself stops here.
            if not external and not (spec.get("replace_model") or {}).get("url"):
                raise RuntimeError(f"research did not find this video's topic, stopped before the script: {problem}")
            print(json.dumps({"status": "core_fact_unverified_owner_link", "problem": problem[:300]}))
            print(f"::warning title=Check the script::{problem[:300]}")
        self._budget(spec)

        script_path = work / "script.txt"
        scene_plan_path = work / "scene-plan.json"
        source_video = self._source_video_block(spec)

        # 2026-11-01: the length follows the modelled video (long videos, 3 to 8 minutes).
        model_seconds = (spec.get("source_breakout") or {}).get("duration_seconds")

        def script_problems(plan: dict) -> list[str]:
            # 2026-10-29: only what the engine needs (length, chapters, the follow line);
            # the style comes from the modelled videos, not from rules.
            return (length_problems(plan, str(spec["format"]), model_seconds) + line_problems(plan)
                    + chapter_problems(plan, str(spec["format"]), model_seconds)
                    + follow_problems(plan, str(spec["format"])))

        models_path = work / "model-scripts.json"
        # 2026-10-29: production-queue/<id>.rescript asks for a fresh script (new token, new
        # script), only while the recording has not been made.
        rescript = self.root / "production-queue" / f"{production_id}.rescript"
        if rescript.exists() and not (work / "timed-words-owner.json").exists():
            token = rescript.read_text(encoding="utf-8").strip()
            done = work / "rescript-done.txt"
            if not done.exists() or done.read_text(encoding="utf-8").strip() != token:
                for name in ("script.txt", "scene-plan.json", "model-scripts.json", "spoken-pass.json"):
                    (work / name).unlink(missing_ok=True)
                self.database.execute("DELETE FROM stage_runs WHERE production_id=? AND stage='script'",
                                      (production_id,))
                done.write_text(token + "\n", encoding="utf-8")
                print(json.dumps({"status": "rescript", "production_id": production_id, "token": token}))

        def model_scripts_block() -> str:
            """Transcripts of the videos this script models (fetched once, kept for a resume)."""
            if models_path.exists():
                models = json.loads(models_path.read_text(encoding="utf-8"))
            else:
                from ..youtube.transcripts import choose_models
                try:
                    breakouts = json.loads((work / "breakouts.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    breakouts = []
                models = choose_models(spec.get("source_breakout"), breakouts if isinstance(breakouts, list) else [],
                                       str(spec["format"]))
                models_path.write_text(json.dumps(models, indent=2) + "\n", encoding="utf-8")
                print(json.dumps({"status": "model_scripts", "count": len(models),
                                  "videos": [m["url"] for m in models]}))
            if not models:
                return ""
            return "\n\nMODEL SCRIPTS (videos working on YouTube now; study how they talk to the viewer)\n" + "\n\n".join(
                f"--- {m.get('title') or m['url']} ({m.get('channel', '')}) ---\n{m['transcript']}" for m in models)

        # 2026-10-22: an 8-minute script plus its visual fields needs a bigger budget.
        script_tokens = 16000 if str(spec["format"]) == "long" else 6000

        def script_stage():
            """2026-11-06 (owner): "break every script rule... model what we have seen that is
            working." The writer only writes the story, the way the videos that work tell theirs,
            in the owner's voice guide; code cuts it into screen lines; a storyboard call picks
            each line's gold word and pictures without touching the words. No rule-driven
            rewrites, no second pass."""
            from ..engine.story import (BOARD_SCHEMA, STORY_SCHEMA, apply_board, board_input, board_instructions,
                                        plan_from_story, story_instructions)
            if not isinstance(spec.get("fixed_script"), dict):
                # (an approved fixed script costs nothing to lay out again: a half-done earlier try is simply redone)
                self._require_absent(script_path, "script")
            # 2026-11-17 (owner): a video he chose with its transcript is retold closely (engine/story.py CLOSE_MODEL)
            # 2026-11-22 (owner): a video from the month's model channels is condensed the same way, when its
            # transcript can be read (the Studio Worker first, free).
            focus_src = spec.get("source_breakout") or {}
            if (not (spec.get("replace_model") or {}).get("url") and focus_src.get("style") and focus_src.get("url")
                    and len(str(spec.get("model_transcript") or "").split()) < 40):
                from ..youtube.transcripts import fetch as read_transcript
                spec["model_transcript"] = read_transcript(str(focus_src["url"])) or ""
            close = bool(((spec.get("replace_model") or {}).get("url") or focus_src.get("style"))
                         and len(str(spec.get("model_transcript") or "").split()) >= 40)
            models_block = ("\n\nMODEL SCRIPT (the video to retell, whole)\n" + str(spec["model_transcript"])) if close \
                else model_scripts_block()
            fmt = str(spec["format"])
            from ..engine import storyteller
            from ..engine.content_rules import length_target
            ask = self._small_ask(spec, production_id, text, text_model)
            # owner 2026-12-24: a Short that is already our length cannot be condensed (it would be their script, whole):
            # its story is retold beat by beat in new sentences
            retell = bool(close and fmt == "short" and len(str(spec["model_transcript"]).split())
                          <= length_target(fmt, model_seconds)["words_max"] * 1.6)
            if retell:
                close = False
                models_block = "\n\nMODEL SHORT (the story to retell, whole)\n" + str(spec["model_transcript"])
            print(json.dumps({"status": "script_mode", "close_model": close, "retell": retell}))
            script_input = spec["brief"] + json.dumps(research) + source_video + models_block
            self._reserve(spec, text_model,
                          Usage(input_tokens=max(1, len(script_input) // 4) + 9000, output_tokens=script_tokens * 2),
                          stage="script")
            if close:
                # 2026-11-17 (owner): the one job, like the free tool that did it better: the transcript, a short fact
                # check of names and numbers, nothing else (no brief, no topic packet, no research dump)
                checks = "\n".join(f"- {c.get('claim', '')}" for c in (research.get("claims") or [])[:40] if c.get("claim"))
                # owner 2026-12-01: the model video's screen is read every 0.5 s for its information only (who the
                # channels are, the sites, the numbers shown); its frames are never used (engine/model_frames.py)
                screen = ""
                model_url = str((spec.get("replace_model") or {}).get("url") or focus_src.get("url") or "")
                if model_url:
                    from ..engine import model_frames
                    screen = model_frames.for_writer(model_frames.read(model_url, work / "model-frames.json"))
                script_request = (f"{models_block}\n\nFACT CHECK (names, numbers and dates only)\n{checks or '(none)'}"
                                  + (f"\n\nON THE MODEL VIDEO'S SCREEN (text read from it, with the second it showed)"
                                     f"\n{screen}" if screen else ""))
            else:
                script_request = (f"{topic_packet(spec)}TOPIC BRIEF\n{spec['brief']}{source_video}{models_block}\n\n"
                                  f"VERIFIED RESEARCH\n{json.dumps(research)}")
            fixed = spec.get("fixed_script") if isinstance(spec.get("fixed_script"), dict) else None
            if fixed and str(fixed.get("script") or "").strip():
                # owner 2026-11-27 ("same script, new voice, new storyboard"): a script he has already approved is used
                # word for word: no writer call, no resize, no delivery rewrite (the voice director still marks it)
                # a real provider result with no tokens (nothing was asked of the writer; costs record zero)
                output = ProviderOutput(value={"title": str(fixed.get("title") or spec.get("title") or ""),
                                                "chapters": list(fixed.get("chapters") or []),
                                                "script": str(fixed["script"])})
                print(json.dumps({"status": "script_fixed", "words": len(str(fixed["script"]).split())}))
            else:
                output = text.generate_json(
                    story_instructions(fmt, model_seconds, close_model=close, retell=retell),
                    script_request,
                    STORY_SCHEMA,
                    max_output_tokens=script_tokens * 2,   # high effort thinks first
                    reasoning_effort=SPOKEN_PASS_EFFORT,
                )
                self._record_text(production_id, "script-story", output)
            # 2026-11-12: if it still lands well off its length, the same writer gets the real count and
            # rewrites it to size (same story, nothing chopped off). One call, rarely needed.
            target = length_target(fmt, model_seconds)
            from ..engine.story import strip_cues
            spoken = len(re.sub(r"\[\[\d+\]\]", " ", strip_cues(str(output.value.get("script") or ""))).split())
            if not fixed and not (target["words_min"] * .9 <= spoken <= target["words_max"] * (1.1 if fmt == "long" else 1.03)):
                print(json.dumps({"status": "script_resize", "words": spoken,
                                  "target": [target["words_min"], target["words_max"]]}))
                self._reserve(spec, text_model, Usage(input_tokens=len(json.dumps(output.value)) // 3 + 9000,
                                                      output_tokens=script_tokens * 2), stage="script")
                output = text.generate_json(
                    story_instructions(fmt, model_seconds, close_model=close, retell=retell),
                    f"YOUR SCRIPT (it is {spoken} spoken words; it must be {target['words_min']} to "
                    f"{target['words_max']}). Rewrite it to that size: the same story, facts, order, chapters and "
                    f"markers, every part kept in proportion; {'tighten every part' if spoken > target['words_max'] else ('keep more of each beat from the MODEL SCRIPT' if close else 'go deeper inside every part with real facts from the research')}.\n"
                    f"{json.dumps(output.value)}\n\n" + (script_request if close else f"VERIFIED RESEARCH\n{json.dumps(research)}"),
                    STORY_SCHEMA, max_output_tokens=script_tokens * 2, reasoning_effort=SPOKEN_PASS_EFFORT)
                self._record_text(production_id, "script-story-resize", output)
            if retell and not fixed:
                share = storyteller.copied(str(output.value.get("script") or ""), str(spec["model_transcript"]))
                print(json.dumps({"status": "script_retell", "copied_share": round(share, 3)}))
                if share > storyteller.COPIED_MAX:
                    self._reserve(spec, text_model, Usage(input_tokens=len(json.dumps(output.value)) // 3 + 9000,
                                                          output_tokens=script_tokens * 2), stage="script")
                    output = text.generate_json(
                        story_instructions(fmt, model_seconds, close_model=close, retell=retell),
                        f"YOUR SCRIPT still carries the model's own sentences ({share:.0%} of the words). Write every one of "
                        "those sentences new: the same beats, order, facts and length.\n" + json.dumps(output.value)
                        + "\n\n" + script_request,
                        STORY_SCHEMA, max_output_tokens=script_tokens * 2, reasoning_effort=SPOKEN_PASS_EFFORT)
                    self._record_text(production_id, "script-story-retell", output)
                    share = storyteller.copied(str(output.value.get("script") or ""), str(spec["model_transcript"]))
                    print(json.dumps({"status": "script_retell_after", "copied_share": round(share, 3)}))
                    if share > storyteller.COPIED_MAX * 2:
                        raise RuntimeError(f"the Short's script is still {share:.0%} the model's own sentences")
            # owner 2026-12-24 ("the story line was a bit confusing"): someone who never saw the model hears it once
            if not fixed:
                try:
                    heard = storyteller.listen(ask, strip_cues(str(output.value.get("script") or "")))
                    print(json.dumps({"status": "script_listener", "story": heard["story"][:300], "lost": heard["lost"]}))
                    if heard["lost"]:
                        self._reserve(spec, text_model, Usage(input_tokens=len(script_request) // 3 + 12000,
                                                              output_tokens=script_tokens * 2), stage="script")
                        clear = text.generate_json(
                            story_instructions(fmt, model_seconds, close_model=close, retell=retell),
                            storyteller.clear_request(dict(output.value), heard["lost"]) + "\n\n" + script_request,
                            STORY_SCHEMA, max_output_tokens=script_tokens * 2, reasoning_effort=SPOKEN_PASS_EFFORT)
                        self._record_text(production_id, "script-story-clear", clear)
                        size = len(re.sub(r"\[\[\d+\]\]", " ", strip_cues(str(clear.value.get("script") or ""))).split())
                        kept = target["words_min"] * .85 <= size <= target["words_max"] * (1.12 if fmt == "long" else 1.05)
                        print(json.dumps({"status": "script_clear", "words": size, "used": kept}))
                        if kept:
                            output = clear
                except Exception as error:  # noqa: BLE001 - the script stands as it was written
                    print(json.dumps({"status": "script_listener_failed", "error": str(error)[:200]}))
            # 2026-11-13 (owner): problems that would make the read sound wrong ("..." stops, loose sentences in a
            # Short, the same thing said twice) go back to the writer once, before any voice is bought.
            from ..engine.story import delivery_problems
            flat = [] if fixed else delivery_problems(str(output.value.get("script") or ""), fmt)
            if flat:
                print(json.dumps({"status": "script_delivery_pass", "problems": flat}))
                self._reserve(spec, text_model, Usage(input_tokens=len(json.dumps(output.value)) // 3 + 9000,
                                                      output_tokens=script_tokens * 2), stage="script")
                output = text.generate_json(
                    story_instructions(fmt, model_seconds, close_model=close, retell=retell),
                    "YOUR SCRIPT has these problems: " + "; ".join(flat) + ". Fix only those: the same story, facts, "
                    "order, chapters, markers and length (within 5%).\n" + json.dumps(output.value),
                    STORY_SCHEMA, max_output_tokens=script_tokens * 2, reasoning_effort=SPOKEN_PASS_EFFORT)
                self._record_text(production_id, "script-story-delivery", output)
                print(json.dumps({"status": "script_delivery_after",
                                  "problems": delivery_problems(str(output.value.get("script") or ""), fmt)}))
            # 2026-11-13 (owner, after his own Eleven v4 test): a separate voice director marks the performance on
            # the finished script: a few tags only where the feeling changes, never a word changed (checked; on any
            # change the plain script is read as it is). About $0.01.
            from ..engine.story import (DIRECTION_SCHEMA, apply_direction, direction_instructions, drop_checker_notes,
                                        ensure_close)
            # (a script he approved word for word is his: only a written or condensed one is cleaned)
            plain, notes_out = (str(output.value.get("script") or ""), []) if fixed else \
                drop_checker_notes(str(output.value.get("script") or ""))
            if notes_out:
                print(json.dumps({"status": "checker_notes_removed", "sentences": notes_out}))
            plain, closing = ensure_close(plain, fmt)
            if closing:
                print(json.dumps({"status": "script_close_added", "sentences": closing}))
            try:
                self._reserve(spec, text_model, Usage(input_tokens=len(plain) // 3 + 1500,
                                                      output_tokens=len(plain) // 2 + 2000), stage="script")
                directed = text.generate_json(direction_instructions(fmt), plain, DIRECTION_SCHEMA,
                                              max_output_tokens=len(plain) // 2 + 6000)
                self._record_text(production_id, "script-voice-direction", directed)
                script_now, why = apply_direction(plain, str(directed.value.get("script") or ""))
            except Exception as error:  # noqa: BLE001 - the plain script is read as it is
                script_now, why = plain, f"direction failed: {str(error)[:120]}"
            print(json.dumps({"status": "voice_direction", "result": why}))
            output.value["script"] = script_now
            plan = plan_from_story(dict(output.value), fmt)
            if len(plan["lines"]) < 6:
                raise RuntimeError("the story came back too short to make a video")
            try:
                self._reserve(spec, text_model, Usage(input_tokens=len(board_input(plan)) // 3 + 1500,
                                                      output_tokens=6000))
                board = text.generate_json(board_instructions(), board_input(plan), BOARD_SCHEMA,
                                           max_output_tokens=8000)
                self._record_text(production_id, "script-board", board)
                plan = apply_board(plan, dict(board.value))
            except Exception as error:  # the words stand; pictures fall back to defaults
                print(json.dumps({"status": "storyboard_failed", "error": str(error)[:300]}))
                plan = apply_board(plan, {})
            (work / "spoken-pass.json").write_text(json.dumps({"status": "story"}) + "\n", encoding="utf-8")
            info = length_problems(plan, fmt, model_seconds) + chapter_problems(plan, fmt, model_seconds)
            print(json.dumps({"status": "script_story", "lines": len(plan["lines"]), "notes": info}))
            scene_plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
            script_path.write_text(script_text(plan) + "\n", encoding="utf-8")
            self._record_text(production_id, "script", output)
        if external:
            # The owner's own words, exactly as recorded, split into screen lines.
            if not script_path.exists():
                own_words = str(external_info(spec).get("script", ""))
                plan = owner_script_plan(own_words, "")
                if spec.get("voice_choice") == "ai" and not spec.get("owner_voice_media_ref"):
                    # 2026-12-25 (owner: "the AI voice was missing, add it"): the voice director puts its tags in his
                    # script; a word is never changed (checked), and the screen and captions keep the plain one
                    from ..engine.story import DIRECTION_SCHEMA, apply_direction, direction_instructions
                    try:
                        tagged = str(external_info(spec).get("voice_script") or "")      # its tags are placed already: only checked
                        if not tagged:
                            directed = self.providers.text(live=True).generate_json(
                                direction_instructions(str(spec["format"])), own_words, DIRECTION_SCHEMA,
                                max_output_tokens=len(own_words) // 2 + 6000)
                            self._record_text(production_id, "script-voice-direction", directed)
                            tagged = str(directed.value.get("script") or "")
                        plan["voice_script"], why = apply_direction(own_words, tagged)
                    except Exception as error:  # noqa: BLE001 - read plainly, never held back
                        plan["voice_script"], why = own_words, f"direction failed: {str(error)[:120]}"
                    print(json.dumps({"status": "voice_direction", "result": why,
                                      "tags": len(re.findall(r"\[[a-z ]+\]", plan["voice_script"]))}))
                if not own_video:              # the daily script's own step: gold words, pictures and the follow line per line
                    from ..engine.story import BOARD_SCHEMA, apply_board, board_input, board_instructions
                    try:
                        self._reserve(spec, text_model, Usage(input_tokens=len(board_input(plan)) // 3 + 1500, output_tokens=6000))
                        board = text.generate_json(board_instructions(), board_input(plan), BOARD_SCHEMA, max_output_tokens=8000)
                        self._record_text(production_id, "script-board", board)
                        plan = apply_board(plan, dict(board.value))
                    except Exception as error:  # noqa: BLE001 - as the daily one: the words stand, the storyboard still plans the pictures
                        print(json.dumps({"status": "storyboard_failed", "error": str(error)[:300]}))
                        plan = apply_board(plan, {})
                scene_plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
                script_path.write_text(script_text(plan) + "\n", encoding="utf-8")
        else:
            self.runner.run(production_id, "script", script_stage)
        # An owner-approved rewrite committed as production-queue/<id>.script-plan.json
        # replaces the generated script until the recording has been processed; the
        # owner reads the rewrite shown in Studio, so words and voice stay matched.
        override = self.root / "production-queue" / f"{production_id}.script-plan.json"
        if override.exists() and not (work / "timed-words-owner.json").exists():
            plan = json.loads(override.read_text(encoding="utf-8"))
            if script_text(plan) != script_path.read_text(encoding="utf-8").strip():
                scene_plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
                script_path.write_text(script_text(plan) + "\n", encoding="utf-8")
        # 2026-10-27: every number in the script is written as digits (also fixes a plan
        # written before the rule, until the recording has been processed).
        if scene_plan_path.exists() and not external and not (work / "timed-words-owner.json").exists():
            from ..engine.numerals import plan_digits
            current = json.loads(scene_plan_path.read_text(encoding="utf-8"))
            fixed = plan_digits(current)
            if fixed != current:
                scene_plan_path.write_text(json.dumps(fixed, indent=2) + "\n", encoding="utf-8")
                script_path.write_text(script_text(fixed) + "\n", encoding="utf-8")
        # 2026-11-10 (owner): his edits from Studio's script editor ("Done") are the script now;
        # the gold words and pictures are picked again for his words.
        if not external and scene_plan_path.exists():
            from ..engine.story import BOARD_SCHEMA, apply_board, board_input, board_instructions, plan_from_story
            from .owner_changes import edit_pending, mark_edit_done, story_from_reading
            current = json.loads(scene_plan_path.read_text(encoding="utf-8"))
            edited = edit_pending(spec, work, script_display(current))
            if edited:
                plan = plan_from_story(story_from_reading(edited, current.get("chapters") or []), str(spec["format"]))
                plan["title"] = current.get("title", "")
                try:
                    self._reserve(spec, text_model, Usage(input_tokens=len(board_input(plan)) // 3 + 1500,
                                                          output_tokens=6000))
                    board = text.generate_json(board_instructions(), board_input(plan), BOARD_SCHEMA,
                                               max_output_tokens=8000)
                    self._record_text(production_id, "script-edit-board", board)
                    plan = apply_board(plan, dict(board.value))
                except Exception as error:  # his words stand; pictures fall back to defaults
                    print(json.dumps({"status": "edit_storyboard_failed", "error": str(error)[:300]}))
                    plan = apply_board(plan, {})
                from ..engine.numerals import plan_digits
                plan = plan_digits(plan)
                scene_plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
                script_path.write_text(script_text(plan) + "\n", encoding="utf-8")
                mark_edit_done(work, edited)
                print(json.dumps({"status": "script_edited_by_owner", "lines": len(plan["lines"])}))
        script = script_path.read_text(encoding="utf-8").strip()
        self._budget(spec)

        owner_voice_ref = str(spec.get("owner_voice_media_ref", "")).strip()
        # 2026-11-06 (owner): scheduled videos are read by the AI voice (Bradford, ElevenLabs).
        # An uploaded recording always wins; own (external) videos too (2026-12-25).
        voice_cfg = self.providers.config.get("voice", {})
        # Owner direction (same day): he chooses each video in Studio, "AI voice" or his recording.
        ai_voice = (not owner_voice_ref and spec.get("voice_choice") == "ai"
                    and voice_cfg.get("provider") == "elevenlabs" and bool(voice_cfg.get("ai_voice_allowed")))
        if not owner_voice_ref and not ai_voice:
            plan_for_display = json.loads(scene_plan_path.read_text(encoding="utf-8")) if scene_plan_path.exists() else None
            raise WaitingOwnerVoice(
                production_id,
                str(spec.get("title", production_id)),
                recording_copy(plan_for_display) if plan_for_display else script,
            )

        if owner_voice_ref:
            from .voice_reset import reset_if_recording_changed
            reset_if_recording_changed(self.database, self.root, production_id, work, owner_voice_ref)

        narration = work / "narration-owner.wav"
        timed_words_path = work / "timed-words-owner.json"

        def _normalized_words(value: str) -> str:
            return " ".join(re.findall(r"[a-z0-9']+", value.lower()))

        def voice_stage():
            # 2026-10-27: the timed words are written only after every check passed, so
            # both files on disk mean the stage finished and only its checkpoint record
            # was lost (a run stopped right after). Reconcile instead of failing forever.
            if timed_words_path.exists():
                try:
                    finished = bool(json.loads(timed_words_path.read_text(encoding="utf-8")))
                except ValueError:
                    finished = False
                if finished:
                    # 2026-11-18: a run stopped mid-write can leave a broken file in the restored cache: fetch again
                    if narration.exists() and subprocess.run(
                            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1",
                             str(narration)], capture_output=True).returncode != 0:
                        narration.unlink()
                    if not narration.exists():
                        fetch_narration()  # free: the paid transcription is kept
                    print(json.dumps({"status": "owner_voice_reconciled", "production_id": production_id}))
                    return
                timed_words_path.unlink(missing_ok=True)
            # A failed attempt leaves only free-to-redo local files; clear them
            # so a retry (for example after a fixed recording) can run again.
            if not timed_words_path.exists():
                narration.unlink(missing_ok=True)
            try:
                _voice_stage_body()
            except Exception:
                narration.unlink(missing_ok=True)
                (work / "owner-voice-source").unlink(missing_ok=True)
                raise

        ai_audio = work / "narration-ai.mp3"

        def fetch_narration():
            if ai_voice:
                # The AI read is kept with the checkpoints: converting it again is free.
                if not ai_audio.exists():
                    raise RuntimeError("the AI narration file is missing; the voice stage must run again")
                subprocess.run(["ffmpeg", "-y", "-i", str(ai_audio), "-vn", "-ac", "1", "-ar", "44100", str(narration)],
                               capture_output=True, text=True, check=True)
                return
            _fetch_owner_recording()

        def _fetch_owner_recording():
            """Download the owner's recording and convert it (free; 2026-10-27: also used to
            restore a narration file a failed retry removed after the stage had finished)."""
            source = work / "owner-voice-source"
            if owner_voice_ref.startswith("r2://"):
                from ..storage.r2 import r2_store_from_environment
                store = r2_store_from_environment()
                if store is None:
                    raise RuntimeError("R2 is required to resolve the owner voice recording")
                source_url = store.resolve(owner_voice_ref, expires_seconds=3600)
                with urllib.request.urlopen(source_url, timeout=90) as response:
                    source.write_bytes(response.read())
            elif owner_voice_ref.startswith("https://"):
                with urllib.request.urlopen(owner_voice_ref, timeout=90) as response:
                    source.write_bytes(response.read())
            else:
                local = Path(owner_voice_ref).expanduser()
                if not local.is_file():
                    raise RuntimeError("owner voice recording could not be found")
                shutil.copyfile(local, source)

            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(source),
                    "-vn", "-ac", "1", "-ar", "44100", str(narration),
                ],
                capture_output=True, text=True, check=True,
            )

        def _ai_voice_body():
            """Bradford reads the finished script once; the word timings come back with the audio,
            so the captions follow the voice exactly (no transcription needed)."""
            voice = self.providers.voice(live=True)
            # The voice reads the flowing paragraphs (the owner's reading copy), never the short
            # screen lines: a line break makes it pause mid-sentence. Captions and scenes then
            # follow its audio, exactly as they follow his recording.
            plan_now = json.loads(scene_plan_path.read_text(encoding="utf-8")) if scene_plan_path.exists() else None
            text = ("\n\n".join(row for row in script_display(plan_now).splitlines()
                                  if row.strip() and not row.startswith("["))
                    if plan_now else " ".join(script.split()))
            # 2026-11-12 (owner): Eleven v3 reads the copy that carries the emotion cues ([excited]...)
            if plan_now and str(plan_now.get("voice_script") or "").strip():
                text = str(plan_now["voice_script"]).strip()
            ai_words = work / "narration-ai-words.json"
            if ai_audio.exists() and ai_words.exists():
                # Already paid for (a retry after a later failure): never read it twice.
                details = json.loads(ai_words.read_text(encoding="utf-8"))
            elif ai_audio.exists() and ai_audio.stat().st_size > 10_000:
                # 2026-11-12: the read was paid for but the run stopped before its timings were saved. Never
                # buy it again: keep the audio and take the timings from a transcription below.
                details = {"characters": len(text), "words": []}
                ai_words.write_text(json.dumps(details) + "\n", encoding="utf-8")
            else:
                # 2026-11-13 (owner): best of 3 reads for the hook of long videos only (about 9,000 characters a
                # month); Shorts are read once, paragraph by paragraph
                takes = None if str(spec.get("format")) == "long" else 1
                if hasattr(voice, "planned_characters"):
                    planned = voice.planned_characters(text, takes)
                    out_args = {"hook_takes": takes}
                else:
                    planned, out_args = len(text), {}
                self.costs.require_monthly_character_capacity("elevenlabs", planned, voice.monthly_character_limit)
                out = voice.synthesize(text, ai_audio, **out_args)
                details = {"characters": out.details["characters"], "words": out.details["words"]}
                ai_words.write_text(json.dumps(details) + "\n", encoding="utf-8")   # saved before anything can fail
                try:
                    self.costs.record(production_id, "owner-voice", "elevenlabs", voice.model,
                                      Usage(characters=int(out.details["characters"])), out.request_id)
                except Exception as exc:  # noqa: BLE001 - a missing price must never stop a paid-for video
                    print(json.dumps({"warning": "voice cost not recorded", "error": str(exc)[:200]}))
            fetch_narration()
            try:
                check_recording_length(str(spec["format"]), self._duration(narration))
            except RecordingLengthError as exc:
                raise RuntimeError(f"the AI read is the wrong length for this format: {exc}") from exc
            words = details["words"]
            if not words:
                # the model sent no timings (Eleven v3 may not): the joined read is transcribed instead
                captioner = self.providers.captions(live=True)
                try:
                    words = captioner.transcribe_words(narration, prompt=transcription_prompt(script)).value
                except TypeError:
                    words = captioner.transcribe_words(narration).value
                if not words:
                    raise RuntimeError("the AI read has no word timing and could not be transcribed")
                details["words"] = words
                ai_words.write_text(json.dumps(details) + "\n", encoding="utf-8")
            timed_words_path.write_text(json.dumps(words, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"status": "ai_voice", "production_id": production_id, "voice": voice.voice_id,
                              "characters": details["characters"]}))

        def _voice_stage_body():
            if ai_voice:
                return _ai_voice_body()
            self._require_absent(narration, "owner-voice")
            self._require_absent(timed_words_path, "owner-voice")
            source = work / "owner-voice-source"
            fetch_narration()
            # Reject a wrong-length recording before paying for transcription.
            try:
                check_recording_length(str(spec["format"]), self._duration(narration))
            except RecordingLengthError:
                narration.unlink(missing_ok=True)
                source.unlink(missing_ok=True)
                raise

            captioner = self.providers.captions(live=True)
            try:
                output = captioner.transcribe_words(narration, prompt=transcription_prompt(script))
            except TypeError:  # providers without spelling hints
                output = captioner.transcribe_words(narration)
            words = output.value
            if not words:
                raise RuntimeError("owner voice transcription returned no word timing")

            transcript = " ".join(str(item.get("word", "")) for item in words)
            # Compare words, not characters, and disable autojunk: on long
            # strings difflib treats common letters and spaces as junk, which
            # scored a faithful reading as 0.11.
            similarity = difflib.SequenceMatcher(
                None,
                _normalized_words(script).split(),
                _normalized_words(transcript).split(),
                autojunk=False,
            ).ratio()
            # 2026-11-20 (owner: a Short failed at 0.49): what he says IS the script (owner 2026-11-14). A reading that
            # differs from the written script goes on and the lines, captions and pictures are rebuilt from his words
            # below; only a recording with almost nothing in common (the wrong file) stops the run.
            print(json.dumps({"status": "owner_voice_match", "similarity": round(similarity, 2)}))
            if similarity < 0.2:
                raise RuntimeError(
                    f"this recording does not seem to be this video's script ({similarity:.2f} in common): "
                    "check that the right audio file was uploaded"
                )
            (work / "owner-voice-differs.json").write_text(json.dumps({"similarity": round(similarity, 3)}),
                                                           encoding="utf-8")

            timed_words_path.write_text(
                json.dumps(words, indent=2) + "\n", encoding="utf-8"
            )

        self.runner.run(production_id, "owner-voice", voice_stage)
        if not narration.exists() and timed_words_path.exists():
            fetch_narration()
            print(json.dumps({"status": "owner_voice_restored", "production_id": production_id}))
        self._budget(spec)
        # 2026-11-14 (owner): what he says in his recording IS the script. When he changed the words (in Studio or
        # on ElevenLabs) the lines, gold words and pictures are made again from what was said, so the captions
        # and the blocks follow the audio (the 14 Nov hook showed the old script's words). About $0.03.
        replan_done = work / "script-from-audio.done"
        # (a pasted script, "Create my own video", is rebuilt too when his reading changed it: 2026-11-20)
        differs = (work / "owner-voice-differs.json").exists() and json.loads(
            (work / "owner-voice-differs.json").read_text(encoding="utf-8")).get("similarity", 1) < 0.9
        if not ai_voice and (not external or differs) and (work / "scene-plan.json").exists() \
                and not replan_done.exists() and timed_words_path.exists():
            from ..engine.story import BOARD_SCHEMA, apply_board, board_input, board_instructions, plan_from_story
            from .owner_changes import reading_from_audio, story_from_reading
            plan_path = work / "scene-plan.json"
            current = json.loads(plan_path.read_text(encoding="utf-8"))
            said = reading_from_audio(script_display(current),
                                      json.loads(timed_words_path.read_text(encoding="utf-8")))
            if said:
                plan = plan_from_story(story_from_reading(said, current.get("chapters") or []), str(spec["format"]))
                plan["title"] = current.get("title", "")
                try:
                    self._reserve(spec, text_model, Usage(input_tokens=len(board_input(plan)) // 3 + 1500,
                                                          output_tokens=6000))
                    board = text.generate_json(board_instructions(), board_input(plan), BOARD_SCHEMA,
                                               max_output_tokens=8000)
                    self._record_text(production_id, "script-from-audio-board", board)
                    plan = apply_board(plan, dict(board.value))
                except Exception as error:  # noqa: BLE001 - his words stand; pictures fall back to defaults
                    print(json.dumps({"status": "audio_storyboard_failed", "error": str(error)[:300]}))
                    plan = apply_board(plan, {})
                from ..engine.numerals import plan_digits
                plan = plan_digits(plan)
                plan_path.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
                script_path.write_text(script_text(plan) + "\n", encoding="utf-8")
                script = script_path.read_text(encoding="utf-8").strip()
                print(json.dumps({"status": "script_from_recording", "lines": len(plan["lines"])}))
            replan_done.write_text("done\n", encoding="utf-8")
        # 2026-11-18: a stopped run can leave a broken or missing voice file in the restored cache while its stage
        # counts as done: fetch his recording again (free) instead of failing on it
        if (owner_voice_ref or ai_voice) and (not narration.exists() or subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(narration)],
                capture_output=True).returncode != 0):
            narration.unlink(missing_ok=True)
            fetch_narration()
            print(json.dumps({"status": "owner_voice_refetched", "production_id": production_id}))
        narration_seconds = self._duration(narration)
        # 2026-12-24 (owner): a Short is 45 seconds to 1:30 (it was 45-75 s). Outside that it stops here,
        # before the paid picture work, with the reason (the 2:55 Elon Short cost an hour of drawing and $1)
        if str(spec.get("format")) == "short" and owner_voice_ref and not own_video and not 44.5 <= narration_seconds <= 91.5:
            raise RuntimeError(f"This Short's recording is {narration_seconds:.0f} s; a Short must be 45 seconds to 1:30. "
                               "Re-record it in that length and upload again.")
        # The owner recording is the master timeline: never retime the voice.
        if not own_video:                  # his own video is already cut to its limit; it may be shorter than a script's
            check_recording_length(str(spec["format"]), narration_seconds)

        raw_timed_words = json.loads(timed_words_path.read_text(encoding="utf-8"))
        authoritative_words_path = work / "timed-words-authoritative-v3.json"
        if authoritative_words_path.exists():
            timed_words = json.loads(authoritative_words_path.read_text(encoding="utf-8"))
        else:
            timed_words = json.loads(json.dumps(raw_timed_words))
            alignment_seconds = float(timed_words[-1]["end"])
            timing_tolerance = max(0.75, narration_seconds * 0.01)
            if alignment_seconds <= 0:
                raise RuntimeError("owner-voice timing alignment has no positive duration")
            if abs(alignment_seconds - narration_seconds) > timing_tolerance:
                timing_scale = narration_seconds / alignment_seconds
                for word in timed_words:
                    word["start"] = round(float(word["start"]) * timing_scale, 4)
                    word["end"] = round(float(word["end"]) * timing_scale, 4)
            authoritative_words_path.write_text(
                json.dumps(timed_words, indent=2) + "\n", encoding="utf-8"
            )

        timed_words = clean_timed_words(respell_from_script(clean_timed_words(timed_words), script))
        if not timed_words:
            raise RuntimeError("owner-voice transcription produced no usable words")

        spoken_srt = work / "spoken-captions-authoritative-v3.srt"

        def caption_stage():
            self._require_absent(spoken_srt, "captions-authoritative-v3")
            spoken_srt.write_text(words_to_srt(timed_words), encoding="utf-8")

        self.runner.run(
            production_id, "captions-authoritative-v3", caption_stage, attempts=1
        )

        # Locked 2026-10-04: new jobs are drawn by the GOLIDE Black vector
        # renderer (code-drawn line art synced to the owner's words). Jobs
        # created before the change, which have no scene plan, keep the old
        # still-image path so their checkpoints remain valid.
        scene_plan_path = work / "scene-plan.json"
        vector_mode = scene_plan_path.exists()
        video_path = self.root / "build" / production_id / "video.mp4"
        from ..edit import pipeline as edit_pipeline
        # 2026-11-11 (owner): the edit engine (real sources, Goli the host, HyperFrames motion design),
        # switched on per format in config/edit-engine.json.
        # 2026-11-17 (owner): Stickman, the third visual style: long videos with the ReachMora 2D long-form engine
        # (stickman/longform.py); Shorts (owner 2026-11-22) with the 3D Shorts engine (shorts3d/).
        stickman_made = False
        style_now = str(spec.get("video_style") or "").lower()
        # 2026-11-18 (owner, after the fast-cut Elon test): Stickman is on Shorts again; Stickman + Goli stays long only
        if style_now == "stickman_goli" and str(spec["format"]) != "long":
            style_now = "stickman"
        if (style_now == "stickman" and str(spec["format"]) != "long"
                and not (edit_pipeline.settings().get("shorts3d") or {}).get("enabled", True)):
            # owner 2026-11-24: "call this off" - 3D Shorts are off; a Stickman Short is made in Goli's style
            style_now = "goli"; spec = {**spec, "video_style": "goli"}
            print(json.dumps({"status": "shorts3d_off_goli_short", "production_id": production_id}))
        if vector_mode and style_now in ("stickman", "stickman_goli"):
            if str(spec["format"]) == "long":
                self._stickman_long(spec, work, production_id, timed_words, narration, narration_seconds, video_path,
                                    research)
                stickman_made = True
                from ..stickman import longform
                pauses = longform.gaps(work / "stickman")
                if pauses:     # the kit's silent chapter cards: the captions move with the voice
                    shifted = work / "spoken-captions-stickman.srt"
                    shifted.write_text(longform.shift_srt(spoken_srt.read_text(encoding="utf-8"), pauses), encoding="utf-8")
                    spoken_srt = shifted
            else:
                # owner 2026-11-22: Shorts move to the 3D Shorts engine (the flat-card cartoon kit is retired)
                stickman_made = self._shorts3d_short(spec, work, production_id, timed_words, narration,
                                                     narration_seconds, video_path)
            if stickman_made and style_now == "stickman_goli" and str(spec["format"]) != "long":
                # 2026-11-17: beside a vertical video on a phone screen the picture would be under half the width;
                # until the owner picks a Short layout, a Short asked for with Goli is the Stickman video alone
                print(json.dumps({"status": "goli_layer_long_only", "production_id": production_id}))
            elif stickman_made and style_now == "stickman_goli":
                # 2026-11-17 (owner): Goli beside the Stickman scene as the explainer (his channel), per video
                self._goli_layer(spec, work, production_id, narration, video_path)
            if stickman_made and str(spec["format"]) == "long":
                # 2026-11-21 (owner): Inkee's small captions as one more layer over ReachMora's own edit (its cuts,
                # object sounds and chapter cards stay); under the panel beside Goli, else under the floor line
                from ..stickman import captions as stickman_captions
                stickman_captions.add(video_path, timed_words, pauses, "beside" if style_now == "stickman_goli" else "full",
                                      work / "stickman-captions")
            if not stickman_made:
                # owner 2026-11-22: "I ain't paying for retries": no new storyboard in another style either. The
                # storyboard Sol wrote is kept; the engine is fixed and the same storyboard re-renders.
                raise RuntimeError("Stickman Short: the page could not load the saved storyboard; it is kept, "
                                   "re-render after the engine fix (no new storyboard is paid for)")
        if own_video:
            music = MusicRegistry(self.root / "config/music-registry.json").select(
                spec["music"]["mood"], spec["music"].get("track_id")
            )

            def footage_stage():
                from ..edit import footage
                footage.picture(production_id, str(spec.get("title") or script[:80]), str(spec["format"]),
                                self._footage_source(own_video, production_id), work / "footage",
                                self.root / ".footage" / production_id / "work", video_path)
                self._limit_peaks(video_path)
                shutil.rmtree(self.root / ".footage" / production_id, ignore_errors=True)

            # the first ones wait private on YouTube until he has watched them (edit-engine.json footage.hold_private);
            # one with a date is kept and watched before its day anyway
            if (edit_pipeline.settings().get("footage") or {}).get("hold_private") and not (spec.get("release") or {}).get("keep"):
                self._hold_private = getattr(self, "_hold_private", set()) | {production_id}
            if not video_path.exists():
                self.database.execute("DELETE FROM stage_runs WHERE production_id=? AND stage='render-footage-v1'", (production_id,))
            self.runner.run(production_id, "render-footage-v1", footage_stage, attempts=1)
            made = json.loads((work / "footage" / "edit.json").read_text(encoding="utf-8"))
            storyboard = {"renderer": "footage", "scenes": [
                {"id": f"scene-{k:03d}", "start": b["start"], "end": b["start"] + b["seconds"], "duration": b["seconds"],
                 "visual": "footage", "visual_caption": "his own video"} for k, b in enumerate(made["beats"])]}
            (work / "storyboard-vector.json").write_text(json.dumps(storyboard, indent=2) + "\n", encoding="utf-8")
            rendered_seconds = self._duration(video_path)
            if abs(rendered_seconds - narration_seconds) > max(0.75, narration_seconds * 0.01):
                raise RuntimeError(f"render duration {rendered_seconds:.2f}s does not match narration {narration_seconds:.2f}s")
        elif stickman_made:
            # the kit makes its own music bed; the registry entry keeps the ledger's shape
            music = MusicRegistry(self.root / "config/music-registry.json").select(
                spec["music"]["mood"], spec["music"].get("track_id")
            )
            # 2026-11-17: QA and the release record read the storyboard (the Nvidia video stopped at QA without it):
            # the Stickman shots are this video's beats
            board_path = work / "storyboard-vector.json"
            storyboard = json.loads(board_path.read_text(encoding="utf-8")) if board_path.exists() else \
                {"renderer": "stickman", "scenes": [{"id": "scene-000", "start": 0.0, "end": narration_seconds,
                                                     "duration": narration_seconds, "visual": "stickman",
                                                     "visual_caption": "stickman"}]}
            rendered_seconds = self._duration(video_path)
            self._limit_peaks(video_path)
        elif vector_mode and edit_pipeline.enabled(str(spec["format"]), spec):
            held = render_hold_reason(self.root, str(spec["format"]))
            already = self.database.rows(
                "SELECT 1 FROM stage_runs WHERE production_id=? AND stage='render-edit-v1' AND status='completed' LIMIT 1",
                (production_id,),
            )
            if held and not already:
                raise RenderHeld(held)
            music = MusicRegistry(self.root / "config/music-registry.json").select(
                spec["music"]["mood"], spec["music"].get("track_id")
            )
            edit_pipeline.run(self, spec, work, production_id, json.loads(scene_plan_path.read_text(encoding="utf-8")),
                              timed_words, narration, narration_seconds, video_path, text, text_model, research)
            edit_list = json.loads((work / "edit" / "edit-list.json").read_text(encoding="utf-8"))
            # QA and the release record read the storyboard: the edit list's scenes are this video's beats
            storyboard = {"renderer": "edit", "scenes": [
                {"id": f"scene-{k:03d}", "start": sc["start"], "end": sc["start"] + sc["duration"],
                 "duration": sc["duration"], "visual": sc["type"],
                 "visual_caption": str((sc.get("data") or {}).get("place") or sc["type"])}
                for k, sc in enumerate(edit_list["scenes"])]}
            (work / "storyboard-vector.json").write_text(json.dumps(storyboard, indent=2) + "\n", encoding="utf-8")
            rendered_seconds = self._duration(video_path)
            if abs(rendered_seconds - narration_seconds) > max(0.75, narration_seconds * 0.01):
                raise RuntimeError(f"render duration {rendered_seconds:.2f}s does not match narration {narration_seconds:.2f}s")
        elif vector_mode:
            from ..vector.align import align_lines
            from ..vector.render import VectorRenderer

            music = MusicRegistry(self.root / "config/music-registry.json").select(
                spec["music"]["mood"], spec["music"].get("track_id")
            )
            plan = json.loads(scene_plan_path.read_text(encoding="utf-8"))
            held = render_hold_reason(self.root, str(spec["format"]))
            already = self.database.rows(
                "SELECT 1 FROM stage_runs WHERE production_id=? AND stage='render-vector-v1' AND status='completed' LIMIT 1",
                (production_id,),
            )
            if held and not already:
                raise RenderHeld(held)

            # Owner direction 2026-10-05: each idea is one animated line
            # illustration, not icons. The storyboard is planned from the
            # final words (never changing them), then one picture per scene.
            from ..providers.openai_media import OpenAILineArtProvider
            from ..vector.illustrate import (
                VISUAL_PLAN_SCHEMA, illustration_prompt, scene_plan_instructions, validate_scenes,
            )

            spoken_lines = [line for line in plan["lines"] if str(line.get("text", "")).strip()]
            visual_plan_path = work / "visual-plan.json"
            illustration_dir = work / "illustrations"

            def spoken_line_times() -> list[tuple[float, float]]:
                timed = align_lines(plan, timed_words, narration_seconds)
                return [(line.start, line.end) for line in timed][:len(spoken_lines)]

            def visual_plan_stage():
                self._require_absent(visual_plan_path, "visual-plan")
                from ..vector.chapters import line_chapters
                owners = line_chapters(plan)
                rows = []
                times = spoken_line_times()
                for i, line in enumerate(spoken_lines):
                    if owners[i] is not None and (i == 0 or owners[i] != owners[i - 1]):
                        chapter = plan["chapters"][owners[i]]
                        rows.append(f"== CHAPTER {chapter.get('number', '')} {chapter.get('title', '')} ==".replace("  ", " "))
                    rows.append(f"{i}: [{times[i][0]:.1f}s] {line['text']}")
                numbered = "\n".join(rows)
                self._reserve(spec, text_model, Usage(input_tokens=len(numbered) // 3 + 1500, output_tokens=16000))
                # 2026-10-23: the storyboard knows what the real things look like: the
                # research, the trending video it models, and one web search for the look of
                # any named product (a brand-new robot is otherwise drawn as a generic one).
                facts = self._storyboard_facts(spec, work)
                if external:
                    from .external import reference_note
                    facts += reference_note(spec)
                from ..vector.cover_line import recent_block, recent_lines
                recent = recent_lines(self.root, production_id)
                output = text.generate_json(
                    scene_plan_instructions(str(spec["format"]), narration_seconds),
                    f"TITLE={spec.get('title', '')}\n{facts}{recent_block(recent)}LINES\n{numbered}",
                    VISUAL_PLAN_SCHEMA,
                    max_output_tokens=16000,  # up to 48 scenes on a long video (2026-10-31)
                    web_search=True,
                )
                self.costs.record(production_id, "visual-plan-search", "openai", "web-search",
                                  Usage(tool_calls=1))
                breaks = {i for i in range(1, len(owners)) if owners[i] is not None and owners[i] != owners[i - 1]}
                from ..vector.pacing import scene_range
                raw_scenes = list(output.value["scenes"])
                scenes = validate_scenes(raw_scenes, len(spoken_lines), breaks,
                                         max_scenes=scene_range(str(spec["format"]), narration_seconds)[1] + 2)
                cover = dict(output.value.get("cover") or {})
                number = cover.get("scene")
                cover["scene"] = ""
                if isinstance(number, int) and 1 <= number <= len(raw_scenes):
                    # Map through a line of the chosen scene: validation may re-order,
                    # merge or split scenes, so positions shift but lines do not.
                    line = int(raw_scenes[number - 1].get("first_line", 0))
                    cover["scene"] = next((sc["id"] for sc in scenes
                                           if sc["first_line"] <= line <= sc["last_line"]), "")
                from ..vector.cover import clean_cover_text
                cover["text"], cover["gold"] = clean_cover_text(str(cover.get("text", "")), str(cover.get("gold", "")))
                cover = self._sharpen_cover_line(spec, production_id, text, text_model, cover, recent)
                visual_plan_path.write_text(json.dumps({"scenes": scenes, "cover": cover}, indent=2) + "\n",
                                            encoding="utf-8")
                self._record_text(production_id, "visual-plan", output)

            self.runner.run(production_id, "visual-plan-v1", visual_plan_stage)
            visual_plan = json.loads(visual_plan_path.read_text(encoding="utf-8"))
            from ..vector.layouts import normalize as normalize_layouts
            from ..vector.scene_art import parts as scene_parts
            from ..vector.scene_art import picture_size, try_figure

            from ..vector.pacing import limit_products, pace_scenes
            # Pacing applies to plans made before it existed too (idempotent).
            scenes = pace_scenes(limit_products(normalize_layouts(visual_plan["scenes"], str(spec["format"])),
                                                spoken_line_times(), str(spec["format"])),
                                 spoken_line_times(), str(spec["format"]))
            line_art = OpenAILineArtProvider(
                self.providers.config["assets"]["support_model"],
                self.providers.config["assets"]["support_quality"],
            )

            def illustrations_stage():
                from ..providers.openai_media import is_moderation_block
                from ..vector.scene_art import calm_prompt, fill_from_neighbours
                from ..vector.thumbnail_v2 import fetch_reference
                # 2026-10-25: scenes that draw the video's real product get a picture of it
                # (the modelled video's thumbnail) for its structure, so a Tesla Roadster or a
                # Centa Painter is drawn as itself, never as a generic car or robot.
                product = str((visual_plan.get("cover") or {}).get("product_name") or "").strip()
                product_ref = None
                if product:
                    product_ref = fetch_reference(str((spec.get("source_breakout") or {}).get("url") or ""),
                                                  work / "product-reference.jpg")
                print(json.dumps({"status": "product_reference", "product": product, "used": product_ref is not None}))

                from ..vector.structures import structures_for

                def reference_for(part):
                    """The real product's picture, else (2026-10-28) code-drawn sketches of the money
                    and business objects the drawing names, so they come out properly built."""
                    if product_ref and product.lower() in str(part.drawing).lower():
                        return product_ref
                    return structures_for(str(part.drawing), work / "structures") or None

                ordered: list[Path] = []
                refused: set[Path] = set()
                from ..providers.openai_media import OpenAIProductProvider
                product_art = OpenAIProductProvider(self.providers.config["assets"]["support_model"],
                                                    self.providers.config["assets"]["support_quality"])
                for scene in scenes:
                    for part in scene_parts(scene):
                        target = illustration_dir / f"{part.picture_id}.png"
                        ordered.append(target)
                        if target.exists():
                            continue  # already paid for and checkpointed
                        if try_figure(part, target, str(spec["format"])):
                            continue  # math and physics layer: drawn in code, at no cost
                        reference_ref = str(external_info(spec).get("reference_ref") or "") if external else ""
                        if reference_ref and scene.get("product") and not part.figure and part.picture_id == scene["id"]:
                            # 2026-11-03: the owner's own picture of the real thing, shown as it is.
                            try:
                                from .external import fetch_media, reference_plate
                                source_picture = work / "owner-reference"
                                if not source_picture.exists():
                                    fetch_media(reference_ref, source_picture)
                                reference_plate(source_picture, target)
                                continue
                            except Exception as exc:  # the usual product picture below is the fallback
                                print(f"::warning title=Owner reference picture failed::{str(exc)[:200]}")
                        if scene.get("product") and not part.figure and part.picture_id == scene["id"]:
                            # 2026-10-31: the real product, in full colour, shown whole (a plate).
                            self._reserve(spec, support_image_cost_model, Usage(images=1), stage="illustrations")
                            try:
                                ref = reference_for(part)
                                output = product_art.create(part.drawing, target,
                                                            picture_size(str(spec["format"]), part),
                                                            **({"reference": ref} if ref else {}))
                                self._record_image(production_id, "illustrations", support_image_cost_model, output)
                                continue
                            except Exception as exc:  # the line-art picture below is the fallback
                                print(f"::warning title=Product picture failed, using line art::{part.picture_id}: {str(exc)[:200]}")
                                target.unlink(missing_ok=True)
                                target.with_suffix(".plate.json").unlink(missing_ok=True)
                        prompt = illustration_prompt(part.drawing, part.gold, str(spec["format"]), part.layout,
                                                     part.label)
                        for attempt in (prompt, calm_prompt(prompt, part)):
                            self._reserve(spec, support_image_cost_model, Usage(images=1), stage="illustrations")
                            try:
                                ref = reference_for(part)
                                output = line_art.create(attempt, target, picture_size(str(spec["format"]), part),
                                                         **({"reference": ref} if ref else {}))
                            except Exception as exc:
                                if not is_moderation_block(exc):
                                    raise
                                print(f"::warning title=Picture refused by the safety filter::{part.picture_id}")
                                continue
                            self._record_image(production_id, "illustrations", support_image_cost_model, output)
                            self._redraw_if_unclear(spec, part, attempt, target, line_art, support_image_cost_model,
                                                    production_id, reference_for(part))
                            break
                        else:
                            refused.add(target)
                if refused:
                    fill_from_neighbours(ordered, refused)

            self.runner.run(production_id, "illustrations-v1", illustrations_stage)
            illustrations = {part.picture_id: illustration_dir / f"{part.picture_id}.png"
                             for scene in scenes for part in scene_parts(scene)}
            plan = plan | {"scenes": scenes, "cover": visual_plan.get("cover") or {}}
            timed_lines = align_lines(plan, timed_words, narration_seconds)
            from ..vector.chapters import chapter_marks
            (work / "chapters.json").write_text(json.dumps(
                [{"start": m.start, "number": m.number, "title": m.title}
                 for m in chapter_marks(plan, timed_lines)], indent=2) + "\n", encoding="utf-8")
            storyboard = {
                "renderer": "vector",
                "scenes": [
                    {"id": f"line-{line.index:03d}", "start": line.start, "end": line.end,
                     "duration": line.end - line.start, "visual": line.visual,
                     "visual_caption": line.label}
                    for line in timed_lines
                ],
            }
            storyboard_path = work / "storyboard-vector.json"
            storyboard_path.write_text(json.dumps(storyboard, indent=2) + "\n", encoding="utf-8")
            labels_srt = self.root / "build" / production_id / "visual-labels.srt"
            labels_srt.parent.mkdir(parents=True, exist_ok=True)
            labels_srt.write_text(words_to_srt([
                {"word": line.label or line.visual.replace("_", " ").upper(),
                 "start": line.start, "end": line.end}
                for line in timed_lines
            ]), encoding="utf-8")

            # Real objects named in 3D scenes are built with CAD first (off until config/cad3d.json
            # says otherwise). A failure only means that scene uses its drawing.
            from ..vector import cad3d
            if cad3d.settings().get("enabled") and cad3d.named_objects(scenes):
                self._reserve(spec, text_model, Usage(input_tokens=8000, output_tokens=30000))
                cad3d.prepare(scenes, self._storyboard_facts(spec, work), text,
                              lambda name, output: self._record_text(production_id, name, output))
                (work / "3d-credits.json").write_text(json.dumps(cad3d.credits(scenes)) + "\n", encoding="utf-8")

            def vector_render_stage():
                # Rotate the four atmosphere beds in order across videos.
                rendered_before = self.database.rows(
                    "SELECT COUNT(DISTINCT production_id) n FROM stage_runs WHERE stage='render-vector-v1' "
                    "AND status='completed' AND production_id<>?", (production_id,),
                )
                from ..vector.music_bed import pick as pick_music
                n = int(rendered_before[0]["n"]) if rendered_before else None
                track = pick_music(str(spec["format"]), n, f"{plan.get('title', '')} {spec.get('title', '')}")
                (work / "music.json").write_text(json.dumps(track or {}) + "\n", encoding="utf-8")
                print(json.dumps({"status": "music", "track": (track or {}).get("title", "synthesised bed")}))
                VectorRenderer(str(spec["format"])).render(
                    plan, timed_words, narration, video_path, narration_seconds,
                    music=None, illustrations=illustrations, bed_variant=n, track=track,
                )

            self.runner.run(production_id, "render-vector-v1", vector_render_stage, attempts=1)
            rendered_seconds = self._duration(video_path)
            if abs(rendered_seconds - narration_seconds) > max(0.75, narration_seconds * 0.01):
                raise RuntimeError(
                    f"render duration {rendered_seconds:.2f}s does not match narration "
                    f"{narration_seconds:.2f}s"
                )
        else:
            beats_path = work / "editorial-beats-authoritative-v3.json"

            def beat_stage():
                self._require_absent(beats_path, "editorial-beats-authoritative-v3")
                beats = words_to_beats(timed_words, max_seconds=3.2)
                beats_path.write_text(json.dumps(beats, indent=2) + "\n", encoding="utf-8")

            self.runner.run(
                production_id, "editorial-beats-authoritative-v3", beat_stage, attempts=1
            )
            beats = json.loads(beats_path.read_text(encoding="utf-8"))

            previous_storyboard_path = work / "storyboard-authoritative-v2.json"
            asset_inventory: dict[str, dict[str, Any]] = {}
            previous_scenes: list[dict[str, Any]] = []
            if previous_storyboard_path.exists():
                previous_storyboard = json.loads(
                    previous_storyboard_path.read_text(encoding="utf-8")
                )
                previous_scenes = previous_storyboard.get("scenes", [])
                for previous_scene in previous_scenes:
                    asset_inventory.setdefault(
                        previous_scene["asset_key"],
                        {
                            "asset_key": previous_scene["asset_key"],
                            "visual_prompt": previous_scene.get("visual_prompt", ""),
                        },
                    )
                    for previous_layer in previous_scene.get("secondary_assets", []):
                        asset_inventory.setdefault(
                            previous_layer["asset_key"],
                            {
                                "asset_key": previous_layer["asset_key"],
                                "visual_prompt": previous_layer.get("visual_prompt", ""),
                            },
                        )

            storyboard_path = work / "storyboard-authoritative-v5.json"

            def storyboard_stage():
                self._require_absent(storyboard_path, "storyboard")
                primary_limit = 5 if spec["format"] == "short" else 12
                minimum_unique = 5 if spec["format"] == "short" else 12
                minimum_layered_ratio = 0.15 if spec["format"] == "short" else 0.25

                prior_storyboard_failure = bool(self.database.rows(
                    """SELECT 1 FROM stage_runs
                       WHERE production_id=? AND stage='storyboard-authoritative-v5'
                       AND status='failed' LIMIT 1""",
                    (production_id,),
                ))

                if previous_scenes:
                    # Recovery uses already-paid media and never invents replacement assets.
                    def editorial_tokens(value: str) -> set[str]:
                        return {
                            token for token in re.findall(r"[a-z0-9]+", value.lower())
                            if len(token) > 2
                        }

                    template_tokens = []
                    for template in previous_scenes:
                        searchable = " ".join([
                            str(template.get("spoken_excerpt", "")),
                            str(template.get("visual_caption", "")),
                            str(template.get("visual_prompt", "")),
                        ])
                        template_tokens.append(editorial_tokens(searchable))

                    motion_types = [
                        "push-in", "pan-left", "reframe", "pull-out",
                        "pan-right", "layer-reveal",
                    ]
                    transitions = ["cut", "match-cut", "paper-wipe", "object-transition"]
                    roles = ["CONTEXT", "CAUSE_EFFECT", "CONTRAST", "REVEAL"]
                    planned_scenes = []
                    for index, beat in enumerate(beats):
                        beat_tokens = editorial_tokens(beat["text"])
                        scores = [
                            len(beat_tokens & tokens) * 100
                            - ((template_index - index) % len(previous_scenes))
                            for template_index, tokens in enumerate(template_tokens)
                        ]
                        template = previous_scenes[max(range(len(scores)), key=scores.__getitem__)]
                        spoken_words = str(beat["text"]).split()
                        caption = " ".join(spoken_words[:6]).rstrip(".,;:!?")
                        number_match = re.search(r"\b\d+(?:\.\d+)?\b", beat["text"])
                        annotation = {"kind": "none"}
                        if number_match:
                            annotation = {
                                "kind": "number",
                                "text": number_match.group(0),
                                "start_offset": 0.08,
                                "duration": min(1.1, max(0.1, float(beat["duration"]) - 0.1)),
                                "position": "center",
                                "color_token": "golide-gold",
                            }
                        planned_scenes.append({
                            "beat_id": beat["id"],
                            "asset_key": template["asset_key"],
                            "visual_role": template.get("visual_role", roles[index % len(roles)]),
                            "visual_caption": caption,
                            "visual_prompt": template.get("visual_prompt", ""),
                            "motion": {
                                "type": motion_types[index % len(motion_types)],
                                "intensity": "strong" if index % 5 == 0 else "medium",
                                "transition": transitions[index % len(transitions)],
                                "easing": "ease-in-out",
                                "emphasis": caption,
                                "audio_cue": "impact" if index % 9 == 0 else (
                                    "soft-trace" if index % 3 == 0 else "none"
                                ),
                                "annotation": annotation,
                            },
                            "secondary_assets": template.get("secondary_assets", []),
                            "subject_bounds": template.get("subject_bounds", []),
                        })
                elif prior_storyboard_failure:
                    # A prior paid planner response already failed to parse. Recover locally
                    # from checkpointed narration beats rather than buying the same text stage again.
                    planned_scenes = self._build_recovery_storyboard(beats, primary_limit)
                else:
                    # New production: plan the full edit before the first image purchase.
                    # The authoritative caption beats are intentionally merged in pairs for
                    # the paid planning call. A long-form episode can contain ~100 three-second
                    # beats; asking the model to repeat the full nested scene schema for every
                    # beat made the structured JSON hit the output ceiling and truncate.
                    # Pair planning cuts that payload roughly in half while preserving the
                    # final one-scene-per-authoritative-beat contract after local expansion.
                    planning_groups = []
                    for offset in range(0, len(beats), 2):
                        members = beats[offset:offset + 2]
                        planning_groups.append({
                            "id": f"plan-{offset // 2:03d}",
                            "source_beat_ids": [member["id"] for member in members],
                            "start": members[0]["start"],
                            "end": members[-1]["end"],
                            "duration": round(
                                float(members[-1]["end"]) - float(members[0]["start"]), 6
                            ),
                            "text": " ".join(str(member["text"]) for member in members),
                        })
                    compact_beats = [{
                        "id": group["id"],
                        "start": group["start"],
                        "end": group["end"],
                        "duration": group["duration"],
                        "text": group["text"],
                    } for group in planning_groups]
                    planning_input = json.dumps({
                        "format": spec["format"],
                        "brief": spec["brief"],
                        "narration": script,
                        "research": research,
                        "editorial_beats": compact_beats,
                        "primary_asset_limit": primary_limit,
                        "minimum_unique_primary_assets": minimum_unique,
                        "minimum_layered_scene_ratio": minimum_layered_ratio,
                    }, separators=(",", ":"))
                    storyboard_output_tokens = 9000
                    self._reserve(
                        spec, text_model,
                        Usage(
                            input_tokens=max(1, len(planning_input) // 4),
                            output_tokens=storyboard_output_tokens,
                        ),
                        stage="storyboard-authoritative-v5",
                    )
                    output = text.generate_json(
                        """Plan a premium G$LIDE science/technology explanation edit. Return exactly one scene for every supplied planning beat_id and never change narration timing. Each planning beat represents one or two final authoritative beats, so NEVER reuse the same primary asset_key on adjacent planning beats. Build a deliberate Premiere-Pro/After-Effects-like visual language using the available motion grammar: multi-layer composition, 2.5D-feeling parallax through foreground/detail layers, camera push/pull/pan/reframe, diagram-like reveals, tracked labels or numbers, kinetic emphasis, object/match transitions, depth, restrained technical HUD/data overlays, and blue/gold paper-cut compositing. Do not use an effect merely because it exists; each motion, layer and SFX cue must explain what the narrator is saying.

    Use the smallest paid image set that still looks genuinely varied. Respect the supplied primary asset limit. Meet or exceed the supplied minimum unique primary assets. No primary asset may dominate the episode. Reuse an asset only when the viewer is intentionally returning to the same concept, and change framing/layers to show progression. At least the supplied minimum layered-scene ratio must use secondary assets. Reuse secondary detail/HUD assets when sensible rather than generating needless images.

    Keep the structured response compact: visual_caption and motion emphasis at six words or fewer; each visual_prompt at thirty words or fewer; no prose explanations outside schema fields. Sound cues must correspond to visible actions: soft-trace for diagram/data movement, tick for numbers/UI, paper/swipe for directional reveals, impact only for rare major reveals. Keep many beats without SFX so sound has hierarchy. Use hard cuts often; reserve paper-wipe, match-cut and object-transition for motivated transitions. Use annotations sparingly. Visual prompts must describe the actual explanatory image to generate, not editing instructions or text-heavy title cards. Favor diagrams, cutaways, mechanisms, scale comparisons, maps/data or object relationships over generic decorative art. Never request readable paragraphs in generated images.""",
                        planning_input,
                        STORYBOARD_SCHEMA,
                        max_output_tokens=storyboard_output_tokens,
                    )
                    group_scenes = output.value["scenes"]
                    expected_group_ids = {group["id"] for group in planning_groups}
                    planned_group_ids = {scene["beat_id"] for scene in group_scenes}
                    if (
                        len(planned_group_ids) != len(group_scenes)
                        or planned_group_ids != expected_group_ids
                    ):
                        raise RuntimeError(
                            "compact storyboard must contain every planning beat exactly once"
                        )

                    # If the model reuses one asset on adjacent planning beats, repair the
                    # sequence locally from its already-approved asset catalog instead of
                    # repeating the paid planning request.
                    asset_templates = {}
                    for scene in group_scenes:
                        asset_templates.setdefault(scene["asset_key"], scene)

                    def compact_tokens(value: str) -> set[str]:
                        return {
                            token for token in re.findall(r"[a-z0-9]+", value.lower())
                            if len(token) > 2
                        }

                    for index in range(1, len(group_scenes)):
                        current = group_scenes[index]
                        previous = group_scenes[index - 1]
                        if current["asset_key"] != previous["asset_key"]:
                            continue
                        candidates = [
                            template for key, template in asset_templates.items()
                            if key != previous["asset_key"]
                        ]
                        if not candidates:
                            continue
                        beat_tokens = compact_tokens(planning_groups[index]["text"])
                        replacement = max(
                            candidates,
                            key=lambda template: len(
                                beat_tokens & compact_tokens(
                                    " ".join([
                                        str(template.get("visual_caption", "")),
                                        str(template.get("visual_prompt", "")),
                                    ])
                                )
                            ),
                        )
                        current["asset_key"] = replacement["asset_key"]
                        current["visual_role"] = replacement["visual_role"]
                        current["visual_prompt"] = replacement["visual_prompt"]
                        current["secondary_assets"] = json.loads(json.dumps(
                            replacement.get("secondary_assets", [])
                        ))
                        current["subject_bounds"] = json.loads(json.dumps(
                            replacement.get("subject_bounds", [])
                        ))

                    # Expand each compact planning scene back onto the original authoritative
                    # narration beats. Two beats may intentionally share one explanatory
                    # asset, matching the policy's maximum consecutive reuse of two.
                    group_scene_map = {scene["beat_id"]: scene for scene in group_scenes}
                    beat_map = {beat["id"]: beat for beat in beats}
                    motion_types = [
                        "push-in", "pan-left", "reframe", "pull-out",
                        "pan-right", "layer-reveal",
                    ]
                    planned_scenes = []
                    for group_index, group in enumerate(planning_groups):
                        template = group_scene_map[group["id"]]
                        for member_index, beat_id in enumerate(group["source_beat_ids"]):
                            beat = beat_map[beat_id]
                            scene = json.loads(json.dumps(template))
                            scene["beat_id"] = beat_id
                            caption = " ".join(
                                str(beat["text"]).split()[:6]
                            ).rstrip(".,;:!?")
                            scene["visual_caption"] = caption
                            motion = scene.setdefault("motion", {})
                            if member_index == 1:
                                current_type = motion.get("type", "push-in")
                                try:
                                    motion_index = motion_types.index(current_type) + 1
                                except ValueError:
                                    motion_index = group_index + 1
                                motion["type"] = motion_types[motion_index % len(motion_types)]
                                motion["transition"] = "cut"
                                motion["audio_cue"] = "none"
                            motion["emphasis"] = caption

                            # Layer timings authored for a paired planning beat must be
                            # clamped inside the shorter authoritative beat before render.
                            beat_duration = max(0.05, float(beat["duration"]))
                            for layer in scene.get("secondary_assets", []):
                                start_offset = max(
                                    0.0, min(
                                        float(layer.get("start_offset", 0.0)),
                                        max(0.0, beat_duration - 0.01),
                                    )
                                )
                                remaining = max(0.01, beat_duration - start_offset)
                                layer["start_offset"] = round(start_offset, 6)
                                layer["duration"] = round(
                                    min(
                                        max(0.01, float(layer.get("duration", remaining))),
                                        remaining,
                                    ),
                                    6,
                                )
                            planned_scenes.append(scene)

                    self._record_text(production_id, "storyboard-authoritative-v5", output)

                planned = {scene["beat_id"]: scene for scene in planned_scenes}
                expected = {beat["id"] for beat in beats}
                if len(planned) != len(planned_scenes) or set(planned) != expected:
                    raise RuntimeError("storyboard must contain every editorial beat exactly once")

                primary_keys = {scene["asset_key"] for scene in planned_scenes}
                if len(primary_keys) > primary_limit:
                    raise RuntimeError(
                        f"storyboard requested {len(primary_keys)} primary assets; limit is {primary_limit}"
                    )
                if not previous_scenes and len(primary_keys) < minimum_unique:
                    raise RuntimeError(
                        f"storyboard has only {len(primary_keys)} unique primary assets; minimum is {minimum_unique}"
                    )
                layered_ratio = sum(bool(scene.get("secondary_assets")) for scene in planned_scenes) / len(planned_scenes)
                if not previous_scenes and layered_ratio < minimum_layered_ratio:
                    raise RuntimeError(
                        f"storyboard layered-scene ratio {layered_ratio:.1%} is below {minimum_layered_ratio:.1%}"
                    )

                requested_asset_keys = set(primary_keys)
                requested_asset_keys.update(
                    layer["asset_key"]
                    for scene in planned_scenes
                    for layer in scene.get("secondary_assets", [])
                )
                if previous_scenes and not requested_asset_keys.issubset(asset_inventory):
                    unknown = sorted(requested_asset_keys - set(asset_inventory))
                    raise RuntimeError(f"corrective storyboard invented uncached assets: {unknown}")

                merged = []
                for beat in beats:
                    scene = planned[beat["id"]]
                    self._safe_id(scene["asset_key"])
                    for layer in scene.get("secondary_assets", []):
                        self._safe_id(layer["asset_key"])
                    merged.append({
                        "id": beat["id"],
                        "asset_key": scene["asset_key"],
                        "visual_role": scene["visual_role"],
                        "start": beat["start"],
                        "end": beat["end"],
                        "duration": beat["duration"],
                        "spoken_excerpt": beat["text"],
                        "visual_caption": scene["visual_caption"],
                        "visual_prompt": scene["visual_prompt"],
                        "motion": scene["motion"],
                        "secondary_assets": scene.get("secondary_assets", []),
                        "subject_bounds": scene.get("subject_bounds", []),
                    })
                storyboard_path.write_text(
                    json.dumps({
                        "timing_source": "elevenlabs-normalized-alignment",
                        "planning_mode": "cached-correction" if previous_scenes else "fresh-premium",
                        "scenes": merged,
                    }, indent=2) + "\n",
                    encoding="utf-8",
                )

            self.runner.run(production_id, "storyboard-authoritative-v5", storyboard_stage)
            storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
            qa_policy = json.loads(
                (self.root / "config/qa-policy.json").read_text(encoding="utf-8")
            )
            normalized_storyboard = self._normalize_editorial_intent(
                storyboard, qa_policy
            )
            if normalized_storyboard != storyboard:
                storyboard = normalized_storyboard
                storyboard_path.write_text(
                    json.dumps(storyboard, indent=2) + "\n", encoding="utf-8"
                )
            # Editorial structure must pass locally before the first paid image request.
            # This catches repetitive assets, weak layering, motion spam and missing SFX
            # while the only sunk cost is the already-checkpointed planning/narration work.
            editorial_failures, editorial_metrics = check_editorial(
                storyboard, spec["format"], qa_policy
            )
            (work / "storyboard-preflight.json").write_text(
                json.dumps({
                    "passed": not editorial_failures,
                    "failures": editorial_failures,
                    "metrics": editorial_metrics,
                }, indent=2) + "\n",
                encoding="utf-8",
            )
            if editorial_failures:
                raise RuntimeError(
                    "storyboard failed zero-image-spend editorial preflight: "
                    + "; ".join(editorial_failures)
                )
            self._budget(spec)

            support_provider = self.providers.images("support", live=True)
            hero_provider = self.providers.images("hero", live=True)
            asset_dir = work / "assets"
            reference_images = [Path(path) for path in spec.get("avatar_reference_images", [])]
            size = self.providers.config["assets"][f"{spec['format']}_size"]
            unique_assets = {}
            secondary_keys = set()
            hero_candidates = []
            for scene in storyboard["scenes"]:
                unique_assets.setdefault(scene["asset_key"], scene)
                if scene.get("visual_role") in {"REVEAL", "CONTRAST", "CAUSE_EFFECT"}:
                    hero_candidates.append(scene["asset_key"])
                for layer in scene.get("secondary_assets", []):
                    secondary_keys.add(layer["asset_key"])
                    unique_assets.setdefault(layer["asset_key"], layer)
            secondary_limit = 4 if spec["format"] == "short" else 12
            if len(secondary_keys) > secondary_limit:
                raise RuntimeError(
                    f"editorial plan requests {len(secondary_keys)} secondary assets; limit is {secondary_limit}"
                )
            hero_limit = int(self.providers.config["assets"]["hero_limits"][spec["format"]])
            hero_keys = set(dict.fromkeys(hero_candidates[:hero_limit]))
            # Preflight the complete image batch before generating the first image.
            image_batch = []
            for asset_key in unique_assets:
                target = asset_dir / f"{asset_key}.png"
                if target.exists():
                    # Checkpointed paid media is never charged a second time in preflight.
                    continue
                is_hero = asset_key in hero_keys and asset_key not in secondary_keys
                image_batch.append((
                    hero_image_cost_model if is_hero else support_image_cost_model,
                    Usage(images=1),
                ))
            # Reserve room for the one thumbnail as part of the same visual-spend plan.
            # The later thumbnail stage still performs its own exact reservation; this
            # batch check only guarantees we do not knowingly consume the asset budget
            # and discover at the end that the release thumbnail cannot be finished.
            thumbnail_checkpoint = work / "thumbnail.png"
            if not thumbnail_checkpoint.exists():
                image_batch.append((thumbnail_cost_model, Usage(images=1)))
            self.budget.reserve_batch(
                spec, image_batch, provider="openai", stage="planned-visual-and-thumbnail-batch"
            )
            for asset_key, scene in unique_assets.items():
                target = asset_dir / f"{asset_key}.png"
                is_hero = asset_key in hero_keys and asset_key not in secondary_keys
                asset_provider = hero_provider if is_hero else support_provider
                asset_cost_model = hero_image_cost_model if is_hero else support_image_cost_model

                def asset_stage(
                    scene=scene,
                    target=target,
                    asset_provider=asset_provider,
                    asset_cost_model=asset_cost_model,
                ):
                    self._require_absent(target, f"asset:{scene['asset_key']}")
                    self._reserve(
                        spec, asset_cost_model, Usage(images=1),
                        stage=f"asset:{scene['asset_key']}",
                    )
                    output = asset_provider.create_image(
                        scene["visual_prompt"], target, size, reference_images or None
                    )
                    self._record_image(
                        production_id, f"asset:{scene['asset_key']}", asset_cost_model, output
                    )

                self.runner.run(production_id, f"asset:{asset_key}", asset_stage)
                self._budget(spec)

            music = MusicRegistry(self.root / "config/music-registry.json").select(spec["music"]["mood"], spec["music"].get("track_id"))
            manifest_path = work / "render-manifest.json"
            manifest = {
                "id": production_id, "title": spec.get("title", spec["concept"].get("promise", production_id)),
                "format": spec["format"], "max_cost_usd": spec["max_cost_usd"], "narration": str(narration),
                "music": str(music.path), "audio": {"music_source": music.source_url, "music_license": music.license, "music_volume": 0.03, "duck_under_voice": True},
                "captions": {"spoken_srt": str(spoken_srt)},
                "scenes": [{
                    "id": scene["id"],
                    "media": str(asset_dir / f"{scene['asset_key']}.png"),
                    "start": scene["start"],
                    "end": scene["end"],
                    "duration": scene["duration"],
                    "caption": scene["visual_caption"],
                    "visual_role": scene["visual_role"],
                    "motion": scene["motion"],
                    "annotation": self._fit_annotation(
                        scene["motion"].get("annotation"), scene["duration"]
                    ),
                    "layers": [{
                        "media": str(asset_dir / f"{layer['asset_key']}.png"),
                        "role": layer["role"],
                        "position": layer["position"],
                        "scale": layer["scale"],
                        "entrance": layer["entrance"],
                        "start_offset": layer["start_offset"],
                        "duration": layer["duration"],
                    } for layer in scene.get("secondary_assets", [])],
                } for scene in storyboard["scenes"]],
                "publish": {"approved": True},
            }
            scene_total = sum(float(scene["duration"]) for scene in manifest["scenes"])
            if scene_total <= 0:
                raise RuntimeError("render manifest has no positive scene duration")
            manifest_tolerance = max(0.75, narration_seconds * 0.01)
            if abs(scene_total - narration_seconds) > manifest_tolerance:
                timeline_scale = narration_seconds / scene_total
                cursor = 0.0
                for scene in manifest["scenes"]:
                    duration = float(scene["duration"]) * timeline_scale
                    scene["start"] = round(cursor, 6)
                    cursor += duration
                    scene["end"] = round(cursor, 6)
                    scene["duration"] = round(duration, 6)
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            video_path = self.root / "build" / production_id / "video.mp4"
            self.runner.run(
                production_id, "render-full-duration-v11",
                lambda: render(load_project(manifest_path), self.root), attempts=1,
            )
            rendered_seconds = self._duration(video_path)
            duration_tolerance = max(0.75, narration_seconds * 0.01)
            if abs(rendered_seconds - narration_seconds) > duration_tolerance:
                raise RuntimeError(
                    f"render duration {rendered_seconds:.2f}s does not match narration "
                    f"{narration_seconds:.2f}s within {duration_tolerance:.2f}s"
                )

        metadata_path = work / "upload-metadata.json"
        policy = load_metadata_policy(self.root / "config/youtube-metadata-policy.json")
        def metadata_stage():
            self._require_absent(metadata_path, "metadata")
            self._reserve(spec, text_model, Usage(input_tokens=max(1, len(script) // 4), output_tokens=12000))
            model_meta = model_video_metadata(self.youtube, spec)
            output = text.generate_json(
                "Write the YouTube title, description and tags FROM THE VIEWER'S SIDE (owner 2026-11-22): we are "
                "the people who watch this niche too. Ask: scrolling YouTube, what title would make ME click? What "
                "words would I type into search to find this? Use only words a normal viewer knows and searches "
                "(product, company and people names, the plain benefit or shock); never an event code, internal "
                "name or jargon a viewer would not type (no 'SC26', no benchmark names, no 'Breakdown' on its own). "
                "main_name: the ONE name in this story most people search for, spelled as the script says it (a famous "
                "person first, else the company or product, else the topic's own searched word, e.g. 'ChatGPT', "
                "'Elon Musk', 'COBOL'); never the channel, never a creator the script does not name. "
                "person: when the story is about what one real person did, said or uses, his FULL real name (the script may "
                "say only 'Boris': write 'Boris Cherny'; use web search to be sure), else an empty string. "
                "The title then has his name AND main_name. NEVER a role in place of a name: 'creator', 'founder', "
                "'CEO', 'expert', 'this guy', 'a company' are generic and nobody searches them (owner 2026-12-26: "
                "'Claude Code's Creator Revealed How He Uses It' is wrong, 'Boris Cherny Built Claude Code. Here's How He Uses It' is right, the owner's favourite shape: who he is in a few "
                "words, then what the viewer gets). When few people know the name, the role may stand NEXT to it, never alone: "
                "'Claude Code's Creator, Boris Cherny, Reveals How He Uses It'; when the video teaches it, 'Here's How to Copy Him' may end it. "
                "title: under 65 characters, the promise or the surprise first, ALWAYS with main_name in its words "
                "(owner 2026-12-24: titles without a name people search get no views); no hashtags. "
                "NEVER a title that reads like a course (owner 2026-12-28): no 'for Beginners', 'Explained', 'Tutorial', 'Guide', 'Step by Step', "
                "'Basics'. A video that teaches takes the newest name people use for the thing plus a hook: 'Claude 2.0: The Only 12 Concepts "
                "You Need to Know in 2027', not 'Claude for Beginners: 12 Concepts Explained'. When a MODEL VIDEO is given, model its title closely (same shape and hook "
                "words) for our topic, but never word for word: with the same title we sit under their video in search. "
                "description: the FIRST sentence says plainly what the viewer gets, with the 2-3 main search words "
                "and main_name in it (it is what search and the feed show); then one or two short plain paragraphs (no hashtags, "
                "no keyword list, no timestamps, no links, no source citations). "
                "keywords: 12 to 15 search phrases viewers really type about this (use web search), most searched "
                "first, each 1 to 4 words. "
                "hashtags: 5 to 8 relevant hashtags without spaces. "
                "tags: 20 to 30 tags that are what viewers type (names, the topic in plain words, common questions "
                "like 'what is ...'); when the MODEL VIDEO has tags, reuse the ones that fit our video; never the "
                "channel name, never jargon nobody searches; each under 30 characters. "
                "Never write a timestamp: the times are added from the voice. "
                "chapters: for FORMAT=short an empty list. For FORMAT=long 5 to 9 rows, one per part of the video, in order, the first "
                "row at the script's very first words. Each row: the first 5 to 8 words of that part copied EXACTLY from the script, "
                "then ' | ', then its title. People find a video by these titles too, so each title is a phrase viewers type into "
                "search, another way to say what the video is about (the titles we did not use): it names the product, under 50 "
                "characters, true for that part, never 'Intro', 'Step 1', 'Conclusion', never the same phrase twice. "
                "Example: 'Step 3. This is the one you | Ollama context length for Claude Code'.",
                f"FORMAT={spec['format']}\n{model_meta}SCRIPT\n{script}", METADATA_SCHEMA,
                web_search=True,
            )
            from ..youtube_metadata import with_main_name
            from ..vector.chapters import spoken_marks, with_chapters as chapters_into, youtube_chapters as chapter_rows
            # the kit's silent chapter cards move a Stickman video's voice: its own chapters.json stays
            spoken = [] if spec["format"] != "long" or stickman_made else chapter_rows(
                spoken_marks(output.value.get("chapters") or [], timed_words), narration_seconds)
            metadata = apply_locked_upload_defaults(
                with_main_name(output.value | {"format": spec["format"], "chapters": []}, script), policy
            )
            # 2026-11-22 (owner): the writer above models the source video's title from the viewer's side; the
            # breakout's raw title is no longer pasted over it (it gave "SC26 Scientific Agent Breakdown").
            # 2026-10-13 SEO layout: summary, keywords, (chapters), hashtags; 20+ tags.
            from ..youtube_metadata import compose_description, fit_tags, seo_body
            metadata["seo_body"] = seo_body(str(metadata["description"]))
            metadata["description"] = compose_description(
                metadata["seo_body"], metadata.get("keywords") or [], metadata.get("hashtags") or [])
            metadata["tags"] = fit_tags(metadata.get("tags") or [], metadata.get("keywords") or [])
            own_tags = [str(t).strip().lstrip("#") for t in external_info(spec).get("hashtags") or [] if str(t).strip()] if external else []
            if own_tags:         # his hashtags lead, on the title and under the description
                rest = [h for h in metadata.get("hashtags") or [] if h.lstrip("#").lower() not in {t.lower() for t in own_tags}]
                metadata["hashtags"] = ["#" + t for t in own_tags] + rest
                metadata["description"] = compose_description(metadata["seo_body"], metadata.get("keywords") or [], metadata["hashtags"])
            chapters_path = work / "chapters.json"
            if spoken:
                metadata["chapters"] = spoken
                metadata["description"] = chapters_into(str(metadata["description"]), spoken)
            elif spec["format"] == "long" and chapters_path.exists():
                # Real chapter times from the recording replace anything guessed.
                from ..vector.chapters import ChapterMark, with_chapters, youtube_chapters
                marks = [ChapterMark(float(m["start"]), str(m["number"]), str(m["title"]))
                         for m in json.loads(chapters_path.read_text(encoding="utf-8"))]
                metadata["chapters"] = youtube_chapters(marks, narration_seconds)
                metadata["description"] = with_chapters(str(metadata["description"]), metadata["chapters"])
            if external and str(external_info(spec).get("title", "")).strip():
                metadata["title"] = str(external_info(spec)["title"]).strip()[:100]   # the owner's own title
            if external:
                # 2026-11-03: the owner's optional link leads the description.
                # 2026-12-26 (owner: "why that link?... our link to golidee gets prioritised"): only a GOLIDE page leads; any
                # other link in that box is what the video was made from, and is never put on it
                from .external import ours, with_link
                lead = str(external_info(spec).get("link", "")).strip()
                lead = lead if ours(lead) else ""
                metadata["description"] = with_link(str(metadata["description"]), lead)
                metadata["link"] = lead
            if music.attribution and music.attribution not in metadata["description"]:
                metadata["description"] = metadata["description"].rstrip() + f"\n\nMusic: {music.attribution}"
            # 2026-11-10 (owner): the offer: a free guide PDF for this video, and the community link.
            try:
                from ..engine.guide import offer_settings, render_pdf, sources, write_guide
                offer = offer_settings(self.root)
                guide_pdf = work / "guide.pdf"
                # owner 2026-12-01: the per-video guide PDF is dropped ("the value is our web"); it is only written
                # again if config/script-offer.json gets a guide_base_url back
                if not guide_pdf.exists() and offer.get("guide_base_url"):
                    research_json = json.loads((work / "research.json").read_text(encoding="utf-8"))
                    self._reserve(spec, text_model, Usage(input_tokens=6000, output_tokens=2500))
                    guide, guide_out = write_guide(self.providers.text(live=True), metadata["title"], script, research_json)
                    self._record_text(production_id, "guide", guide_out)
                    render_pdf(guide, metadata["title"], sources(research_json), guide_pdf, offer.get("community_url", ""))
                guide_url = ""
                from ..storage.r2 import r2_store_from_environment
                store = r2_store_from_environment()
                if store is not None and offer.get("guide_base_url") and guide_pdf.exists():
                    store.put_object(f"guides/{production_id}.pdf", guide_pdf.read_bytes(), "application/pdf")
                    guide_url = str(offer["guide_base_url"]) + f"{production_id}.pdf"
                extra = []
                if guide_url and guide_url not in metadata["description"]:
                    extra.append(f"Free guide to this video (steps and every source): {guide_url}")
                if offer.get("free_library_url") and offer["free_library_url"] not in metadata["description"]:
                    extra.append(f"The 3D blocks from our videos, free and playing live: {offer['free_library_url']}")
                # owner 2026-12-15: links straight to the promised thing: the golidee.com page of each tool it names
                from ..youtube_metadata import deep_links
                links = [] if external and external_info(spec).get("links") else deep_links(f"{metadata.get('title', '')}\n{script}", self.root)
                for label, url in reversed(links):
                    if url not in metadata["description"]:
                        extra.insert(0, f"{label} on GOLIDE: {url}")
                if links and not str(metadata.get("link") or "").strip():
                    metadata["link"] = links[0][1]           # posts carry it under the title (not Instagram)
                for prod in offer.get("products") or []:   # owner 2026-12-12: a product goes on the videos it belongs to
                    if prod.get("url") and prod["url"] not in metadata["description"] and \
                            all(w.lower() in str(metadata.get("title") or "").lower() for w in prod.get("title_has") or []):
                        extra.insert(0, f"{prod.get('line') or 'Get it here'}: {prod['url']}")
                if offer.get("community_url") and offer["community_url"] not in metadata["description"]:
                    extra.append(f"Join the GOLIDE community for updates and all these stories: {offer['community_url']}")
                extra.sort(key=lambda line: "://golidee.com" not in line)      # golidee.com first, then the rest
                credits = []
                people_log = work / "edit" / "people.json"        # 2026-12-25: whose real pictures it shows, and where they are from
                if people_log.exists():
                    for person in json.loads(people_log.read_text(encoding="utf-8")):
                        if person.get("kind") == "page" and person["url"] not in metadata["description"]:
                            credits.append(f"{person['person']} on YouTube: {person['url']}")
                if external and external_info(spec).get("links"):
                    from .external import link_lines
                    rows = link_lines(external_info(spec)["links"])          # his own links, each on its own line, first
                    extra = [*rows, *([""] if rows else []), *[e for e in extra if e.rsplit(" ", 1)[-1] not in {r.rsplit(" ", 1)[-1] for r in rows}]]
                if extra:
                    # owner 2026-11-22: the first lines are what search and the feed read, so they stay the
                    # viewer's sentence; the guide and community links come after the first paragraph
                    body = str(metadata["description"])
                    first, _, rest = body.partition("\n\n")
                    metadata["description"] = first + "\n\n" + "\n".join(extra) + ("\n\n" + rest if rest else "")
                if credits:                                  # whose pictures it shows: credited at the end, never above our own pages
                    metadata["description"] = metadata["description"].rstrip() + "\n\n" + "\n".join(credits)
                print(json.dumps({"status": "guide", "url": guide_url}))
            except Exception as exc:  # noqa: BLE001 - the video still ships without its guide
                print(json.dumps({"status": "guide_failed", "error": str(exc)[:300]}))
            try:   # 2026-11-10: published 3D models are credited (CC BY asks for it)
                for line in json.loads((work / "3d-credits.json").read_text(encoding="utf-8")):
                    if line not in metadata["description"]:
                        metadata["description"] = metadata["description"].rstrip() + f"\n\n{line}"
            except (OSError, ValueError):
                pass
            try:   # 2026-11-10: the real track under this video is credited
                from ..vector.music_bed import credit
                line = credit(json.loads((work / "music.json").read_text(encoding="utf-8")))
                if line and line not in metadata["description"]:
                    metadata["description"] = metadata["description"].rstrip() + f"\n\nMusic: {line}"
            except (OSError, ValueError):
                pass
            thanks = "" if external else model_credit(self.youtube, spec)
            if thanks and len(str(metadata["description"])) + len(thanks) + 2 <= 5000:
                metadata["description"] = metadata["description"].rstrip() + f"\n\n{thanks}"
            validate_upload_metadata(metadata, policy)
            metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
            self._record_text(production_id, "metadata", output)
        self.runner.run(production_id, "metadata", metadata_stage)
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if spec.get("model_title") and not metadata.get("title_checked"):
            # 2026-11-12 (owner): the title rides the breakout, but only with what the final script says. Every
            # name, number and claim in it is checked against what the viewer hears; a title the script cannot
            # back is rewritten from the script in the modelled title's form. Runs once, also for a video whose
            # metadata was written before this check.
            modelled = str((spec.get("source_breakout") or {}).get("title") or spec["model_title"])
            check = text.generate_json(TITLE_RULE, title_input(str(metadata["title"]), modelled, script),
                                       TITLE_CHECK_SCHEMA)
            self._record_text(production_id, "title-check", check)
            metadata["title"], wrong = checked_title(check.value, str(metadata["title"]))
            from ..youtube_metadata import with_main_name
            metadata["title"] = with_main_name(metadata, script)["title"]   # a rewritten title keeps the name (2026-12-24)
            metadata["title_checked"] = True
            metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
            if wrong:
                print(json.dumps({"status": "title_rewritten", "title": metadata["title"], "not_in_script": wrong}))
                print(f"::warning title=Title rewritten to match the script::{metadata['title']}")
        if not metadata.get("title_searched") and not (external and str(external_info(spec).get("title", "")).strip()):
            # 2026-12-27 (owner: "we are not that big so we need... searchable key words"): the last word on the title is a phrase
            # people really type into YouTube. The facts back it too: the voice of the Starship video never said "SpaceX" or "Flight 16".
            from ..youtube.searches import searched_title
            from ..youtube_metadata import with_main_name

            def ask_title(rules, packet, schema):
                got = text.generate_json(rules, packet, schema)
                self._record_text(production_id, "title-search", got)
                return got.value
            found = research if isinstance(research, dict) else {}
            facts = f"{found.get('core_fact') or ''}\n{found.get('summary') or ''}"
            metadata["title"] = searched_title(
                ask_title, str(metadata["title"]),
                [metadata.get("person") or "", metadata.get("main_name") or "", *(metadata.get("keywords") or [])], script, facts)
            metadata["title"] = with_main_name(metadata, script)["title"]
            metadata["title_searched"] = True
            metadata_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        self._budget(spec)

        raw_thumbnail = work / "thumbnail-source.png"
        thumbnail = work / "thumbnail.png"
        thumbnail_provider = self.providers.thumbnails(live=True)

        def stamp(target: Path) -> None:
            # 2026-11-05 (owner): back to our own thumbnail with big words; the modelled
            # layouts (2026-11-01) are reversed for thumbnails.
            try:
                from ..vector.thumbnail_v2 import big_words
                words_path = work / "thumbnail-words.json"
                if not words_path.exists():
                    plan_cover = (json.loads((work / "visual-plan.json").read_text(encoding="utf-8")).get("cover") or {}) \
                        if (work / "visual-plan.json").exists() else {}
                    picked = big_words(self.providers.text(live=True), metadata["title"], str(plan_cover.get("text", "")),
                                       str((spec.get("source_breakout") or {}).get("title") or ""))
                    if picked:
                        from ..vector.thumbnail_v2 import LAST_BRANDS
                        words_path.write_text(json.dumps({"words": picked[0][0], "punch": picked[0][1],
                                                          "brands": list(LAST_BRANDS)}) + "\n", encoding="utf-8")
            except Exception as exc:  # noqa: BLE001 - the opening line still works
                print(json.dumps({"status": "big_words_failed", "error": str(exc)[:200]}))
            self._stamp_thumbnail(work, target)

        def thumbnail_stage():
            if raw_thumbnail.exists() and not thumbnail.exists():
                # Paid for but not normalised (a crash between the two steps): finish it.
                normalize_thumbnail(raw_thumbnail, thumbnail)
                stamp(thumbnail)
                return
            self._require_absent(raw_thumbnail, "thumbnail")
            self._require_absent(thumbnail, "thumbnail")
            # 2026-11-17 (owner): a thumbnail made for this video and approved (a file in the repo) is used as it is
            given = self.root / str(spec.get("thumbnail_image") or "")
            if spec.get("thumbnail_image") and given.is_file():
                from PIL import Image
                thumbnail.parent.mkdir(parents=True, exist_ok=True)
                Image.open(given).convert("RGB").resize((1280, 720)).save(thumbnail)
                print(json.dumps({"status": "thumbnail_given", "file": str(spec["thumbnail_image"])}))
                return
            if str(spec["format"]) == "short":
                # 2026-10-27 owner: "the video first block itself is enough" for a short.
                # No paid image: the short's own opening card becomes its thumbnail.
                cover = video_path.with_name(video_path.stem + "-cover.jpg")
                if cover.exists():
                    from PIL import Image
                    card = Image.open(cover).convert("RGB")
                    card.thumbnail((1280, 720))
                    canvas = Image.new("RGB", (1280, 720), (11, 11, 14))
                    canvas.paste(card, ((1280 - card.width) // 2, (720 - card.height) // 2))
                    thumbnail.parent.mkdir(parents=True, exist_ok=True)
                    canvas.save(thumbnail)
                    print(json.dumps({"status": "short_thumbnail_from_cover"}))
                    return
            # owner 2026-12-23 (approved): every long video's thumbnail is written for its story in Remotion, icons and
            # logo tiles made in Blender; no stand-in takes over when it fails
            from ..vector import thumb_writer
            try:
                engine_cfg = json.loads((self.root / "config" / "edit-engine.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                engine_cfg = {}
            if thumb_writer.switched_on(engine_cfg, str(spec["format"])) and spec.get("thumb_writer") is not False:
                from ..edit.pipeline import outfit_today
                model = spec.get("source_breakout") or {}
                sources = work / "edit" / "sources"
                him: list[Path] = []
                if own_video:              # his own video: he is on his thumbnail, not Goli
                    from ..edit.footage import cut_out
                    him = cut_out(sorted((work / "footage" / "stills").glob("him-?.png")))
                style = thumb_writer.make(production_id, {
                    **({"presenter": True} if own_video else {}),
                    "title": metadata["title"], "kit": outfit_today(work / "edit"), **thumb_writer.last_ones(self.root, production_id),
                    "script": (work / "script.txt").read_text(encoding="utf-8") if (work / "script.txt").exists() else "",
                    "model_title": str(model.get("title") or ""), "model_url": str(model.get("url") or "")},
                    him or sorted(sources.glob("*-photo.png"))[:3] + sorted(sources.glob("*-top.png"))[:5], thumbnail)
                (work / "thumbnail-style.json").write_text(json.dumps({"thumbnail_style": style}) + "\n", encoding="utf-8")
                print(json.dumps({"status": "thumbnail_styled", "style": style}))
                return
            # 2026-11-10 (owner approved): the editing styles drawn in code with the story's real
            # logos as glossy 3D tiles; no image model. 2026-11-12: every story gets one (Goli plus
            # logos, the source's picture, or the big words); the paid photo stays only for a failure.
            try:
                words_path = work / "thumbnail-words.json"
                if not words_path.exists():
                    from ..vector.thumbnail_v2 import LAST_BRANDS, big_words
                    plan_cover = (json.loads((work / "visual-plan.json").read_text(encoding="utf-8")).get("cover") or {}) \
                        if (work / "visual-plan.json").exists() else {}
                    picked = big_words(self.providers.text(live=True), metadata["title"], str(plan_cover.get("text", "")),
                                       str((spec.get("source_breakout") or {}).get("title") or ""))
                    if picked:
                        words_path.write_text(json.dumps({"words": picked[0][0], "punch": picked[0][1],
                                                          "brands": list(LAST_BRANDS)}) + "\n", encoding="utf-8")
                chosen = json.loads(words_path.read_text(encoding="utf-8"))
                rows = self.database.rows("SELECT COUNT(DISTINCT production_id) AS n FROM stage_runs WHERE stage='thumbnail' AND status='completed'")
                n = int(rows[0]["n"]) if rows else 0
                # 2026-11-12 (owner): the thumbnail engine: many designs drawn from real things (logos, the
                # captured source pages, the source photo) with Goli as host; picked per video against the
                # thumbnail of the video ours is modelled on; never the design of the last videos; every
                # design passes the collision check before it is used.
                from ..edit.pipeline import outfit_today
                from ..vector.thumb_engine import make as engine_make, recent_designs
                sources = work / "edit" / "sources"
                if not list(sources.glob("*-top.png")) and (work / "research.json").exists():
                    sources = work / "thumb-sources"
                    try:
                        if not list(sources.glob("*-top.png")):
                            from ..engine.source_capture import capture
                            capture(json.loads((work / "research.json").read_text(encoding="utf-8")), sources)
                    except Exception as exc:  # noqa: BLE001 - designs without screenshots still work
                        print(json.dumps({"status": "thumbnail_capture_failed", "error": str(exc)[:200]}))
                shots = sorted(sources.glob("*-top.png"))
                # 2026-11-18 (owner): a Stickman + Goli video uses the Goli thumbnails, with the Stickman cartoon
                # small behind Goli the way the real pages are shown (two stills from the plain Stickman video)
                plain = self.root / "build" / production_id / "stickman-only.mp4"
                if str(spec.get("video_style") or "") == "stickman_goli" and plain.exists():
                    stills = []
                    try:
                        seconds = self._duration(plain)
                        for k, at in enumerate((0.32, 0.64)):
                            still = work / "thumb-sources" / f"stickman-{k + 1}-top.png"
                            still.parent.mkdir(parents=True, exist_ok=True)
                            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{seconds * at:.2f}", "-i", str(plain),
                                            "-frames:v", "1", str(still)], check=True, timeout=120)
                            stills.append(still)
                    except Exception as exc:  # noqa: BLE001 - the thumbnail is still made from the real pages
                        print(json.dumps({"status": "thumbnail_stickman_stills_failed", "error": str(exc)[:200]}))
                    shots = stills + shots
                photos = sorted(sources.glob("*-photo.png"))
                # 2026-11-17 (owner): a story about one person shows his real photo on the thumbnail
                person, person_photo = "", None
                try:
                    for entry in json.loads((sources / "sources.json").read_text(encoding="utf-8")):
                        name = str(entry.get("subject") or "")
                        if entry.get("picture_only") and entry.get("photo") and len(name.split()) >= 2 \
                                and name.lower() in str(metadata["title"]).lower():
                            person, person_photo = name, sources / entry["photo"]
                            break
                except (OSError, ValueError):
                    pass
                # 2026-11-19 (owner: "a vehicle video, why not a factory or a car in the background"): with no one
                # person in the title, the real pictures of the story's things go on the thumbnail's screens first
                if not person_photo and photos:
                    shots = list(photos[:2]) + list(shots)
                model = spec.get("source_breakout") or {}
                # owner 2026-12-03: the art director (3 designs thought for this title, a critic's pick and fix);
                # the old designs below take over when it cannot make a clean one
                art_on = spec.get("thumb_art")
                if art_on is None:
                    try:
                        art_on = bool((json.loads((self.root / "config" / "edit-engine.json").read_text(encoding="utf-8"))
                                       .get("thumb_art") or {}).get("enabled"))
                    except (OSError, ValueError):
                        art_on = False
                if art_on and str((recent_designs(self.root) or [""])[0]).startswith("art:"):
                    # owner 2026-12-17 ("I get the same thumbnail in a row"): after an art-director thumbnail the
                    # next video takes the rotating designs (never the last two), then art again
                    art_on = False
                if art_on:
                    try:
                        from ..vector import thumb_art
                        hook = " ".join(((work / "script.txt").read_text(encoding="utf-8") if (work / "script.txt").exists()
                                         else "").split()[:90])
                        art = thumb_art.art_story(metadata["title"], hook, str(chosen.get("words", "")),
                                                  [str(b) for b in chosen.get("brands") or []], shots,
                                                  photo=person_photo or (photos[0] if photos else None), person=person,
                                                  outfit=outfit_today(work / "edit"))
                        style = thumb_art.make(self.providers.text(live=True), art, thumbnail,
                                               model_url=str(model.get("url", "")), model_title=str(model.get("title", "")),
                                               keep=work / "thumb-art", log=lambda e: print(json.dumps(e)))
                        (work / "thumbnail-style.json").write_text(json.dumps({"thumbnail_style": style}) + "\n",
                                                                   encoding="utf-8")
                        print(json.dumps({"status": "thumbnail_styled", "style": style, "brands": chosen.get("brands")}))
                        return
                    except Exception as exc:  # noqa: BLE001 - the old designs take over
                        print(json.dumps({"status": "thumb_art_failed", "error": str(exc)[:300]}))
                style = engine_make(metadata["title"], str(chosen.get("words", "")), str(chosen.get("punch", "")),
                                    [str(b) for b in chosen.get("brands") or []], thumbnail, shots=shots,
                                    photo=person_photo or (photos[0] if photos else None), person=person,
                                    outfit=outfit_today(work / "edit"),
                                    recent=recent_designs(self.root), text=self.providers.text(live=True),
                                    model_url=str(model.get("url", "")), model_title=str(model.get("title", "")),
                                    seed=n, log=lambda e: print(json.dumps(e)))
                if style:
                    (work / "thumbnail-style.json").write_text(json.dumps({"thumbnail_style": style}) + "\n",
                                                               encoding="utf-8")
                    print(json.dumps({"status": "thumbnail_styled", "style": style, "brands": chosen.get("brands")}))
                    return
            except Exception as exc:  # noqa: BLE001 - the photo thumbnail is the fallback
                print(json.dumps({"status": "thumbnail_style_failed", "error": str(exc)[:300]}))
            self._reserve(
                spec, thumbnail_cost_model, Usage(images=1), stage="thumbnail"
            )
            from ..providers.openai_media import SAFE_RETRY, is_moderation_block

            from ..vector.thumbnail_style import thumbnail_colors, thumbnail_prompt
            from ..vector.thumbnail_v2 import fetch_reference, thumbnail_prompt_v2
            try:
                plan_json = json.loads((work / "visual-plan.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                plan_json = {}
            colors = thumbnail_colors(plan_json.get("cover") or {}, plan_json.get("scenes") or [])
            # 2026-10-18: the static-post look, glowing in two or three meaning colours.
            # 2026-10-25: the modelled video's thumbnail shows the real product; the image
            # model draws THAT product in our style instead of guessing a brand-new one.
            source_url = str((spec.get("source_breakout") or {}).get("url") or "")
            reference = fetch_reference(source_url, work / "thumbnail-reference.jpg")
            prompt = thumbnail_prompt_v2(metadata["title"], self._thumbnail_moment(work), colors, reference is not None)
            first_refs = [reference] if reference else None
            print(json.dumps({"status": "thumbnail_reference", "used": reference is not None, "source": source_url}))
            output = None
            for attempt, refs in ((prompt, first_refs),
                                  (thumbnail_prompt(metadata["title"], "one simple glowing symbol of the topic", colors)
                                   + SAFE_RETRY, None)):
                try:
                    output = thumbnail_provider.create_thumbnail(attempt, raw_thumbnail,
                                                                 self.providers.config["thumbnail"]["size"], refs)
                    break
                except Exception as exc:
                    if not is_moderation_block(exc):
                        raise
                    print("::warning title=Thumbnail refused by the safety filter::retrying with a calmer prompt")
            if output is None:
                # Both refused: the video's own designed cover becomes the thumbnail.
                cover = video_path.with_name(video_path.stem + "-cover.jpg")
                if not cover.exists():
                    raise RuntimeError("thumbnail refused by the safety filter and no cover to fall back on")
                normalize_thumbnail(cover, thumbnail)
                print("::warning title=Thumbnail from cover::the image model refused the thumbnail twice")
                return
            normalize_thumbnail(raw_thumbnail, thumbnail)
            stamp(thumbnail)
            self._record_image(production_id, "thumbnail", thumbnail_cost_model, output)
        self.runner.run(production_id, "thumbnail", thumbnail_stage)
        given = self.root / str(spec.get("thumbnail_image") or "")
        if spec.get("thumbnail_image") and given.is_file():
            # an approved thumbnail wins even when this video's thumbnail stage already ran on an earlier attempt
            from PIL import Image
            Image.open(given).convert("RGB").resize((1280, 720)).save(thumbnail)
            print(json.dumps({"status": "thumbnail_given", "file": str(spec["thumbnail_image"])}))
        self._budget(spec)

        visual_srt = self.root / "build" / production_id / "visual-labels.srt"
        if not visual_srt.exists():
            # 2026-11-17: a Stickman video has no on-screen label track of ours (its words are the kit's): an empty one
            visual_srt.parent.mkdir(parents=True, exist_ok=True)
            visual_srt.write_text("", encoding="utf-8")
        source_ledger = work / "source-ledger.json"
        source_ledger.write_text(
            json.dumps({
                "claims": research["claims"],
                "platform_demand": spec["platform_demand"],
                "music": MusicRegistry.source_ledger(music),
            }, indent=2) + "\n",
            encoding="utf-8",
        )
        params_path = work / "generation-parameters.json"
        params = dict(spec.get("generation_parameters", {}))
        for picked in (work / "thumbnail-style.json", work / "edit" / "bookends.json", work / "edit" / "look.json",
                       work / "edit" / "kit.json"):   # never repeated next time (kit: Goli's closet rotation)
            if picked.exists():
                params.update(json.loads(picked.read_text(encoding="utf-8")))
        params_path.write_text(json.dumps(params, indent=2) + "\n", encoding="utf-8")
        qa_path = work / "qa-report.json"
        def qa_stage():
            # "Add to dictionary": a word the dictionary does not know is accepted
            # (and remembered) when the speech-to-text of the owner's recording
            # spelled it the same way, or the research sources contain it.
            from ..quality.spelling import accept_with_evidence, load_dictionary, unknown_words
            policy = json.loads((self.root / "config/qa-policy.json").read_text(encoding="utf-8"))
            cover_text = str(((json.loads((work / "visual-plan.json").read_text(encoding="utf-8"))
                               if (work / "visual-plan.json").exists() else {}).get("cover") or {}).get("text", ""))
            texts = [script, metadata["title"], metadata["description"], cover_text]
            flagged = unknown_words(texts, policy, load_dictionary(self.root))
            if flagged:
                heard = " ".join(str(w.get("word", "")) for w in timed_words)
                evidence = {"your recording": heard, "the research sources": json.dumps(research)}
                approved = self.root / "production-queue" / f"{production_id}.script-plan.json"
                if approved.exists():
                    # A script the owner approved word for word is his spelling.
                    evidence["the owner-approved script"] = approved.read_text(encoding="utf-8")
                accepted = accept_with_evidence(self.root, flagged, evidence)
                if accepted:
                    print(json.dumps({"status": "dictionary_added", "words": accepted}))
            result = QualityRunner(self.root / "config/qa-policy.json").run(video_path, spec["format"], storyboard, [script, metadata["title"], metadata["description"]], qa_path, thumbnail, editorial=not vector_mode)
            if not result.passed:
                raise RuntimeError("automatic QA failed: " + "; ".join(result.failures))
            if result.warnings:
                print("::warning title=Spelling to look at::" + "; ".join(result.warnings))
            return result
        qa_result = self.runner.run(production_id, "qa", qa_stage, attempts=1)
        qa = qa_result or QualityRunner(self.root / "config/qa-policy.json").run(video_path, spec["format"], storyboard, [script, metadata["title"], metadata["description"]], None, thumbnail, editorial=not vector_mode)
        if not qa.passed:
            raise RuntimeError("automatic QA failed: " + "; ".join(qa.failures))

        release = spec["release"] | {"qa": {"passed": True}}
        if production_id in getattr(self, "_hold_private", set()):
            # owner plan 2026-11-22: the first 3D Shorts go up private until he approves the engine (no publish time,
            # no Reels); config/edit-engine.json shorts3d.hold_private
            release = {k: v for k, v in release.items() if k != "scheduled_at"} | {"hold_private": True}
        files = {
            "video": video_path, "thumbnail": thumbnail, "metadata": metadata_path,
            "spoken_captions": spoken_srt, "visual_captions": visual_srt,
            "source_ledger": source_ledger, "generation_parameters": params_path, "qa_report": qa_path,
        }
        packager = ReleasePackager(self.root / "release-packages")
        def release_stage():
            return packager.build(production_id, files, release, {"total_usd": self.costs.total(production_id), "ceiling_usd": spec["max_cost_usd"]})
        release_result = self.runner.run(production_id, "release", release_stage, attempts=1)
        archive = release_result or (self.root / "release-packages" / f"{production_id}.zip")
        self.database.execute("UPDATE productions SET status='release_ready', updated_at=datetime('now') WHERE production_id=?", (production_id,))
        return archive
