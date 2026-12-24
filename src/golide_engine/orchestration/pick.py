"""The morning pick (owner 2026-11-22): every slot still waiting for his link shows the engine's choice of video to
model, early enough for him to copy the link, fetch its transcript from a free site and paste it back. He pastes:
the transcript is condensed to our length. He doesn't: at the slot's time the engine makes that same video the
normal way (no OpenAI here, only the YouTube data quota)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

KEEP = ("url", "title", "channel", "views", "views_per_hour", "breakout", "hours_old", "duration_seconds",
        "description", "found_by", "news", "score", "style")


def choose(breakouts: list[dict[str, Any]], taken: set[str]) -> dict[str, Any] | None:
    from ..youtube.breakouts import makeable
    from .history import video_key
    for b in breakouts:
        key = video_key(b.get("url", ""))
        if key and key not in taken and makeable(b):
            return {k: b.get(k) for k in KEEP if k in b}
    return None


def our_titles(youtube: Any, limit: int = 50) -> list[str]:
    """What the channel already told (its latest uploads), so a story never comes back under another title."""
    try:
        own = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0]
        rows = youtube.playlistItems().list(part="snippet", playlistId=own["contentDetails"]["relatedPlaylists"]["uploads"],
                                            maxResults=limit).execute()["items"]
        return [r["snippet"]["title"] for r in rows]
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "own_titles_unavailable", "error": str(exc)[:160]}))
        return []


def cheap_ask():
    """The small text model for one question (under a cent); None when no key is here."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    from ..providers.anthropic_text import AnthropicTextProvider
    model = AnthropicTextProvider("claude-haiku-5-5")
    return lambda rules, packet, schema, tokens, label: dict(
        model.generate_json(rules, packet, schema, max_output_tokens=tokens + 4000, reasoning_effort="low").value)


def run(bridge: Any, youtube: Any, now: datetime | None = None, ask=None) -> list[dict[str, Any]]:
    from ..youtube.breakouts import find_breakouts
    from .history import used_source_videos, video_key
    now = now or datetime.now(timezone.utc)
    slots = bridge.link_slots()
    taken = {video_key((s.get("suggested_model") or {}).get("url", "")) for s in slots} - {""}
    found: dict[str, list[dict]] = {}
    done = []
    for slot in sorted(slots, key=lambda s: str(s.get("scheduled_at") or "")):
        if (slot.get("suggested_model") or {}).get("url"):
            continue
        fmt = "long" if slot.get("format") == "long" else "short"
        if fmt not in found:
            found[fmt] = find_breakouts(youtube, fmt, now=now)
            if fmt == "short" and ask is not None and found[fmt]:      # owner 2026-12-24: Shorts are stories
                from ..engine.storyteller import choose_story
                gone = taken | used_source_videos("")
                fresh = [b for b in found[fmt] if video_key(b.get("url", "")) not in gone]
                try:
                    found[fmt] = choose_story(ask, fresh, our_titles(youtube)) or fresh
                except Exception as exc:  # noqa: BLE001 - the views decide
                    print(json.dumps({"status": "story_pick_failed", "error": str(exc)[:160]}))
        rejected = {video_key(u) for u in slot.get("rejected_models") or []}
        pick = choose(found[fmt], taken | rejected | used_source_videos(str(slot.get("job_id"))))
        if not pick:
            print(json.dumps({"status": "pick_none", "job": slot.get("job_id"), "format": fmt}))
            continue
        taken.add(video_key(pick["url"]))
        ok = bridge.suggest(str(slot["job_id"]), pick)
        done.append({"job": slot["job_id"], "url": pick["url"], "title": pick.get("title"), "ok": ok})
    print(json.dumps({"status": "morning_pick", "picked": done}))
    return done


def main() -> None:
    from ..studio_bridge import StudioBridge
    from ..youtube.auth import services
    youtube, _ = services()
    run(StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com")), youtube, ask=cheap_ask())


if __name__ == "__main__":
    main()
