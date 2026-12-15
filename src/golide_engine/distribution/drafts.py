"""Posts drafted by Claude from our real material (owner: "Claude drafts", no OpenAI). One call writes a small batch for
one platform; nothing is invented: links only from the list given, facts only from the material."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]

KINDS = {
    "thread": "an X thread: a hook post (max 270 characters) and 2-3 replies (max 270 each) that teach one useful thing; "
              "the link goes in the LAST reply only (links in the first post cost more and reach less)",
    "short": "one post, max 280 characters, the useful point first, then the link",
    "long": "one post of 3-6 short paragraphs (max 1,200 characters): a real tip or how-to, then the link",
    "card": "a picture card: headline (max 8 words), 3-4 points (max 9 words each), plus a caption (max 600 characters) "
            "with the link",
}


def material(root: Path = ROOT, most: int = 12) -> str:
    """What we can talk about: latest videos, the site's tools and workflows, our offers."""
    out = []
    recs = sorted((root / "data" / "production-records").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in recs[:most]:
        try:
            r = json.loads(p.read_text())
        except ValueError:
            continue
        m = r.get("metadata") or {}
        vid = r.get("youtube_video_id")
        if m.get("title") and vid:
            out.append(f"VIDEO: {m['title']} | https://youtu.be/{vid} | {str(m.get('seo_body') or m.get('description') or '')[:400]}")
    try:
        site = json.loads((root / "config" / "site-links.json").read_text())
        out += [f"TOOL PAGE: {t['name']} | {site['base']}/ai-tools/{t['id']}" for t in site["tools"]]
        out += [f"WORKFLOW: {w['title']} | {site['base']}/workflows/{w['slug']}" for w in site["workflows"]]
    except (OSError, ValueError, KeyError):
        pass
    try:
        offer = json.loads((root / "config" / "script-offer.json").read_text())
        for prod in offer.get("products") or []:
            if prod.get("url"):
                out.append(f"OFFER: {prod.get('line') or prod.get('name') or 'Our product'} | {prod['url']}")
        if offer.get("free_library_url"):
            out.append(f"FREE: our 3D blocks, free and playing live | {offer['free_library_url']}")
    except (OSError, ValueError):
        pass
    return "\n".join(out)


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["posts"], "properties": {"posts": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
                               "required": ["text", "replies", "title", "link", "headline", "points"],
                               "properties": {"text": {"type": "string"}, "replies": {"type": "array", "items": {"type": "string"}},
                                              "title": {"type": "string"}, "link": {"type": "string"},
                                              "headline": {"type": "string"}, "points": {"type": "array", "items": {"type": "string"}}}}}}}


def instructions(platform: str, kind: str, recent: list[str]) -> str:
    return (f"You write social posts for GOLIDE (golidee.com: AI tools, workflows and explainer videos) for {platform}. "
            f"Each post is {KINDS[kind]}. The goal: people learn something real and click through to the promised thing. "
            "Rules: facts only from the MATERIAL; the link must be one of the MATERIAL's links, the one that delivers what "
            "the post promises (a tool's own page, the workflow, the video, the offer); at least 2 relevant hashtags in "
            "every post; plain words, no hype, no emojis walls, no 'game-changer'; every post different from the others and "
            "from RECENT. For non-card kinds leave headline empty and points []. For threads put the replies in replies; "
            "otherwise replies = []. title = a short title (used by Whop and Pinterest).\n\nRECENT (do not repeat):\n"
            + "\n".join(recent[-30:]))


def draft(text_provider, platform: str, kind: str, recent: list[str], n: int = 6) -> list[dict[str, Any]]:
    out = text_provider.generate_json(instructions(platform, kind, recent),
                                      f"MATERIAL\n{material()}\n\nWrite {n} posts.", SCHEMA, max_output_tokens=6000,
                                      reasoning_effort="low")
    posts = out.value.get("posts") or []
    links = set(l.split(" | ")[1] for l in material().splitlines() if " | " in l)
    return [p for p in posts if p.get("text") and (not p.get("link") or p["link"] in links) and p["text"].count("#") +
            sum(r.count("#") for r in p.get("replies") or []) >= 2]
