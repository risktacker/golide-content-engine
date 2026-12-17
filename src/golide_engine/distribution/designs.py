"""The post designs (owner 2026-12-17: "7-10 different designs of posts... engaging in look and have life... it's
marketing at the same time"). Nine layouts in assets/posts/designs.html; the drafter picks one per post, this module
checks it fits the content and that it is not the design of the last two posts, then draws the still or the Reel
(remotion/scripts/post_render.mjs)."""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
ORDER = ["steps", "punch", "news", "versus", "terminal", "checklist", "stat", "spotlight", "quote"]
MUSIC = sorted((ROOT / "assets" / "music").glob("*.mp3"))


def _tools() -> dict[str, dict[str, str]]:
    try:
        site = json.loads((ROOT / "config" / "site-links.json").read_text(encoding="utf-8"))
        return {t["id"]: t for t in site.get("tools", [])}
    except (OSError, ValueError):
        return {}


def stat_ok(stat: str, sources: str) -> bool:
    """A big number is shown only when it is written in the news or our material (never invented)."""
    digits = re.sub(r"[^0-9.]", "", stat or "")
    return bool(digits) and digits.strip(".") in re.sub(r"[^0-9.]", " ", sources).split() or (bool(stat) and stat in sources)


def fits(design: str, item: dict[str, Any], sources: str) -> bool:
    tools = [t for t in item.get("tools") or [] if t in _tools()]
    pts = [p for p in item.get("points") or [] if p.strip()]
    return {
        "stat": stat_ok(item.get("stat", ""), sources),
        "versus": len(tools) >= 2,
        "spotlight": len(tools) >= 1,
        "steps": len(pts) >= 2, "checklist": len(pts) >= 2, "terminal": len(pts) >= 2,
        "news": bool(item.get("news")),
    }.get(design, bool(item.get("headline")))


def choose(item: dict[str, Any], recent: list[str], sources: str = "") -> str:
    """Designs rotate (owner 2026-12-17: "no same design in a row... after the normal run of all"): a design comes back
    only after every other design has had its turn on that platform. The drafter's pick wins among the ones still due
    this round; then the ones due this round that fit, the longest-waiting first; never the last one again."""
    want = item.get("design") or ""
    due = [d for d in ORDER if d not in recent[-(len(ORDER) - 1):]]   # each waits for the other eight
    if want in due and fits(want, item, sources):
        return want
    waited = sorted(ORDER, key=lambda d: max((i for i, r in enumerate(recent) if r == d), default=-1))
    for pool in (due, waited):
        for d in (x for x in waited if x in pool):
            if fits(d, item, sources) and recent[-1:] != [d]:
                return d
    return next(d for d in ("punch", "quote") if recent[-1:] != [d])


def post_data(item: dict[str, Any], design: str, sources: str = "") -> dict[str, Any]:
    tools = _tools()
    shown = []
    for tid in item.get("tools") or []:
        t = tools.get(tid)
        if t:
            host = urlparse(t.get("url", "")).hostname or ""
            shown.append({"name": t["name"], "logo": f"https://www.google.com/s2/favicons?domain={host}&sz=128" if host else ""})
    page = (item.get("link") or "").split("?")[0].replace("https://", "").replace("http://", "").rstrip("/")
    source = ""
    m = re.search(r"\(([^)]+)\)\s*$", item.get("news") or "")
    if m:
        source = m.group(1)
    return {"design": design, "kicker": item.get("kicker") or "", "headline": item.get("headline") or item.get("title") or "",
            "points": [p for p in item.get("points") or [] if p.strip()][:4], "tools": shown,
            "stat": item.get("stat") if design == "stat" else "", "cta": page or "golidee.com", "source": source,
            "date": datetime.now(timezone.utc).strftime("%d %b %Y").upper()}


def render(data: dict[str, Any], out: Path, reel: bool = False, seconds: float = 7.0, seed: int = 0,
           chrome: str | None = None) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    spec = out.with_suffix(".json")
    spec.write_text(json.dumps(data), encoding="utf-8")
    size = ("1080", "1920") if reel else ("1080", "1350")
    args = ["node", str(ROOT / "remotion" / "scripts" / "post_render.mjs"), str(spec), str(out), *size]
    if reel:
        args += [str(seconds), str(MUSIC[seed % len(MUSIC)]) if MUSIC else ""]
    env = None
    if chrome:
        import os
        env = {**os.environ, "CHROME": chrome}
    subprocess.run(args, check=True, timeout=600, env=env, cwd=str(ROOT / "remotion"))
    return out
