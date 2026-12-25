from __future__ import annotations

import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


def _iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _clock(value: str) -> time:
    hour, minute = (int(part) for part in value.split(":", 1))
    return time(hour, minute)


def _scores(format: str) -> dict[str, int]:
    if format == "short":
        return {
            "scroll_stop": 9,
            "visual_payoff": 9,
            "curiosity_gap": 9,
            "retention_design": 9,
            "broad_relevance": 8,
            "evidence_strength": 8,
            "novelty": 8,
            "replay_or_loop": 8,
            "revenue_fit": 6,
        }
    return {
        "click_promise": 9,
        "thumbnail_title_fit": 9,
        "narrative_engine": 9,
        "visual_depth": 9,
        "evidence_strength": 8,
        "retention_design": 9,
        "broad_relevance": 8,
        "novelty": 8,
        "revenue_fit": 7,
    }


def build_spec(rule: dict[str, Any], day, timezone_name: str, channel_id: str) -> dict[str, Any]:
    zone = ZoneInfo(timezone_name)
    generate_at = datetime.combine(day, _clock(rule["generate_time"]), zone)
    if rule.get("link_wait", True):
        # 2026-11-17 (owner): a slot that waits for his link opens at the start of its own day (00:00 Lusaka; a
        # 00:05 run puts the card in Studio), never the day before ("supposed to be shown tomorrow not today");
        # nothing runs or is spent until he pastes or the slot's time passes
        generate_at = datetime.combine(day, time(0, 0), zone)
    publish_at = datetime.combine(day, _clock(rule["publish_time"]), zone)
    format = rule["format"]
    production_id = f"golide-{format}-{day.isoformat()}"
    return {
        "id": production_id,
        "studio_managed": True,
        "format": format,
        "title": f"GOLIDE {format.title()} · {day.isoformat()}",
        "brief": (
            "Choose the AI or tech story people are talking about this week (a launch, a viral demo, "
            "a big company move or what a well-known tech leader said or did) and explain what it "
            "means for ordinary people in plain words, so a curious non-technical viewer follows it "
            "and wants to comment. Evidence-backed only. Keep Shorts and long-form "
            "product-independent; never turn scheduled video into a GOLIDE product advertisement "
            "and never copy an existing video."
        ),
        "demand_query": "AI tech news everyone is talking about this week",
        "demand_validation_required": True,
        "budget_class": "scheduled",
        "purpose": "channel-automation",
        "generate_at": _iso_utc(generate_at),
        "max_cost_usd": 6.0,
        "production_authorized": True,
        "output_destination": "render-and-upload",
        "owner_voice_required": True,   # 2026-11-06: waits for the owner's choice: his recording or the AI voice
        # 2026-11-14 (owner): the slot waits for the video he pastes; none by the slot's time, the engine picks
        "link_wait": bool(rule.get("link_wait", True)),
        "concept": {
            "family": "technology-software-business",
            "promise": "A high-interest current niche topic explained with authoritative evidence and a useful GOLIDE angle",
            "scores": _scores(format),
        },
        "generation_parameters": {
            "brand_preset": "golide-editorial",
            "voice": "owner-choice",
            "pacing": "fast",
            "visual_density": 4,
            "motion_intensity": 4,
            "annotation_density": 3,
            "avatar_frequency": 2,
            "sound_design": 3,
            "image_change_bias": 4,
            "editorial_manifest": "beat-motion-audio-v1",
            "platform_demand_gate": "youtube-wide-proxy-v1",
            "schedule_rule": rule["id"],
        },
        "music": {"mood": "curious-tension"},
        "avatar_reference_images": [],
        "release": {
            "approved": True,
            "channel_id": channel_id,
            "scheduled_at": _iso_utc(publish_at),
        },
    }


def _has_kept(queue: Path, format: str, day, zone) -> bool:
    for path in queue.glob("golide-external-*.json"):
        spec = json.loads(path.read_text(encoding="utf-8"))
        release = spec.get("release") or {}
        if ".skipped." not in path.name and spec.get("format") == format and release.get("keep") and \
                datetime.fromisoformat(release["scheduled_at"].replace("Z", "+00:00")).astimezone(zone).date() == day:
            return True
    return False


def materialize_due(
    queue_directory: str | Path,
    config_path: str | Path,
    now: datetime | None = None,
    off_formats: set[str] | None = None,
) -> list[Path]:
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    zone = ZoneInfo(config["timezone"])
    now = now or datetime.now(timezone.utc)
    local_now = now.astimezone(zone)
    queue = Path(queue_directory)
    queue.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    days = [local_now.date()]      # 2026-11-17 (owner): a slot appears on its own day only
    for rule, day in [(r, d) for d in days for r in config["rules"]]:
        if day.isoformat() < rule["start_date"]:
            continue
        if day.strftime("%A").lower() not in rule["weekdays"]:
            continue
        if rule["format"] in (off_formats or set()):      # 2026-11-17: switched off in Studio
            continue
        spec = build_spec(rule, day, config["timezone"], config["channel_id"])
        generate_at = datetime.fromisoformat(spec["generate_at"].replace("Z", "+00:00"))
        publish_at = datetime.fromisoformat(spec["release"]["scheduled_at"].replace("Z", "+00:00"))
        if now < generate_at or now >= publish_at:
            continue
        if list(queue.glob(f"{spec['id']}*.json")):
            continue
        if _has_kept(queue, rule["format"], day, zone):      # 2026-12-25: a video made earlier has this slot
            continue
        path = queue / f"{spec['id']}.json"
        path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        created.append(path)
    return created
