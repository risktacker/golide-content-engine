"""Posts drafted by Claude from our real material (owner: "Claude drafts", no OpenAI). One call writes a small batch for
one platform; nothing is invented: links only from the list given, facts only from the material."""
from __future__ import annotations

import json
import sys
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]

FORMATS = {
    "just_dropped": "the news in one line, why it matters to someone building with AI, then our page that lets them use it",
    "head_to_head": "the new thing against the tool people already use: 2-3 honest differences, then our comparison or tool page",
    "use_it_today": "3 short steps to try the new thing today, then our page or workflow that goes further",
}

KINDS = {
    "thread": "an X thread: a hook post (max 270 characters) and 2-3 replies (max 270 each) that teach one useful thing; "
              "the link goes in the LAST reply only (links in the first post cost more and reach less)",
    "short": "one post, max 280 characters, the useful point first, then the link",
    "long": "one post of 3-6 short paragraphs (max 1,200 characters): a real tip or how-to, then the link",
    "card": "a designed picture post (also played as a short Reel): headline (max 9 words; wrap the 1-3 words that "
            "matter most in **double stars**), 3-4 points (max 9 words each, each a real fact or step people can use), a "
            "short `kicker` label (1-3 words, e.g. Just dropped, Try it today, Security), the `design` that fits the "
            "content (see DESIGNS), `tools` = the ids of the MATERIAL tools in it (logos are shown), `stat` = one number "
            "ONLY if it is written in the HAPPENING item or the MATERIAL (else empty), a `hook` (one line that makes "
            "people stop: a surprise, a cost, a promise; max 110 characters) and 3-5 `hashtags` (words only, no #). The "
            "caption is assembled from those, so `text` = the hook again",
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


DESIGNS = {
    "punch": "huge uppercase headline on gold, the points as tags: news that lands in one line",
    "stat": "one big number on black with what it means: only when `stat` holds a real number",
    "steps": "numbered app cards: 3-4 steps to try something today",
    "versus": "two tools face to face with their logos: needs 2 tool ids",
    "terminal": "a terminal typing the commands: points are real commands or short inputs to type",
    "news": "a front page with the source named: reporting what happened",
    "checklist": "a notebook with ticks: habits or checks to do",
    "quote": "one sharp sentence with the key words marked, one line of context: an insight or warning",
    "spotlight": "one tool's logo under a light with 3 short chips: one tool or repo: needs 1 tool id",
}

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["posts"], "properties": {"posts": {
    "type": "array", "items": {"type": "object", "additionalProperties": False,
                               "required": ["news", "format", "text", "replies", "title", "link", "headline", "points",
                                            "design", "kicker", "stat", "tools", "hook", "hashtags"],
                               "properties": {"news": {"type": "string"}, "format": {"type": "string", "enum": list(FORMATS)},
                                              "text": {"type": "string"}, "replies": {"type": "array", "items": {"type": "string"}},
                                              "title": {"type": "string"}, "link": {"type": "string"},
                                              "headline": {"type": "string"}, "points": {"type": "array", "items": {"type": "string"}},
                                              "design": {"type": "string", "enum": [""] + list(DESIGNS)},
                                              "kicker": {"type": "string"}, "stat": {"type": "string"},
                                              "tools": {"type": "array", "items": {"type": "string"}},
                                              "hook": {"type": "string"},
                                              "hashtags": {"type": "array", "items": {"type": "string"}}}}}}}


def instructions(platform: str, kind: str, recent: list[str]) -> str:
    return (f"You write social posts for GOLIDE (golidee.com: AI tools, workflows and explainer videos) for {platform}. "
            f"Each post is {KINDS[kind]}. The goal: people learn something real and click through to the promised thing. "
            "EVERY post starts from one item of HAPPENING (news of the last 48 hours): name it, say what changed, then "
            "send people to the MATERIAL link that helps them act on it. Put the item's title in `news`. Pick a format "
            "per post: " + "; ".join(f"{k}: {v}" for k, v in FORMATS.items()) + ". If no HAPPENING item fits any page "
            "of ours, write fewer posts: never a post without a happening item, never a link that does not serve it. "
            "Rules: facts only from the MATERIAL; the link must be one of the MATERIAL's links, the one that delivers what "
            "the post promises (a tool's own page, the workflow, the video, the offer); at least 2 relevant hashtags in "
            "every post; plain words, no hype, no emojis walls, no 'game-changer'; every post different from the others and "
            "from RECENT. DESIGNS (card kind only; vary them, never the one in RECENT twice in a row): "
            + "; ".join(f"{k}: {v}" for k, v in DESIGNS.items()) + ". EVERY post (any kind) also gets its picture (owner 2026-12-17: the designs go with text posts too): "
            "headline (max 9 words, **double stars** around the key words), 3-4 points (max 9 words each), kicker, design, "
            "tools, stat as for a card, and `hashtags` with 3 relevant words (no #). hook only for the card kind (else empty). For threads put the replies in replies; "
            "otherwise replies = []. title = a short title (used by Whop and Pinterest).\n\nRECENT (do not repeat):\n"
            + "\n".join(recent[-30:]))


def tagged(link: str, platform: str, fmt: str) -> str:
    """Every link carries where it was posted and in which format, so visits to golidee.com tell what pulls."""
    if "golidee.com" not in link:
        return link
    sep = "&" if "?" in link else "?"
    return f"{link}{sep}utm_source={platform}&utm_medium=social&utm_campaign=loop&utm_content={fmt}"


def our_link(link: str, links: set[str]) -> str:
    """The MATERIAL link the post meant: the same page with a slash, a query or http is still our page. '' = not ours."""
    clean = lambda u: u.strip().split("#")[0].replace("http://", "https://").rstrip("/")
    if link in links:
        return link
    want = clean(link)
    plain = want if "youtube.com" in want or "youtu.be" in want else want.split("?")[0].rstrip("/")
    return next((k for k in links if plain and clean(k) == plain), "")


def with_link_and_tags(p: dict[str, Any], given: str) -> str:
    """A text post always ends up with its link and 2+ hashtags. A missing hashtag is added, never a reason to throw a
    paid draft away (2026-12-22: that rule kept LinkedIn, Telegram and Whop silent for days)."""
    text = p["text"].replace(given, p["link"]) if given else p["text"]
    whole = "\n".join([text, *(p.get("replies") or [])])
    if p["link"] not in whole:
        text = f"{text}\n\n{p['link']}"
    have = {t.lower() for t in re.findall(r"#(\w+)", whole)}
    if len(have) < 2:
        words = ["".join(ch for ch in t if ch.isalnum()) for t in (p.get("hashtags") or [])] + ["AI", "GOLIDE"]
        add = [w for w in dict.fromkeys(words) if w and w.lower() not in have][: max(2 - len(have), 0) + 1]
        text = f"{text}\n\n" + " ".join("#" + w for w in add)
    return text


def caption(p: dict[str, Any], platform: str) -> str:
    """A card's caption laid out to read (owner 2026-12-17: no links lumped in one paragraph): the hook, one line per
    point, one line with the exact page, the hashtags on their own line. On Instagram and TikTok a caption link cannot
    be tapped, so the page is written short and clean and the bio link is named."""
    hook = (p.get("hook") or p.get("headline") or "").replace("**", "").strip()
    pts = [x.strip() for x in p.get("points") or [] if x.strip()][:4]
    mark = (lambda i: f"{i + 1}.") if p.get("design") in ("steps", "terminal", "checklist") else (lambda i: "→")
    lines = "\n".join(f"{mark(i)} {x}" for i, x in enumerate(pts))
    page = p.get("link", "").split("?")[0].replace("https://", "").replace("http://", "")
    where = (f"Full steps: {page} (link in bio)" if platform in ("instagram", "tiktok") else f"Full steps: {p.get('link', '')}")
    tags = " ".join("#" + "".join(ch for ch in t if ch.isalnum()) for t in (p.get("hashtags") or [])[:5] if t.strip())
    if tags.count("#") < 2:
        tags = (tags + " #AI #GOLIDE").strip()
    return "\n\n".join(x for x in (hook, lines, where, tags) if x)


def draft(text_provider, platform: str, kind: str, recent: list[str], n: int = 6, news: list[dict] | None = None,
          weights: dict[str, float] | None = None) -> list[dict[str, Any]]:
    if news is None:
        from .news import happening
        news = happening()
    if not news:
        return []                          # nothing happening: no post (owner: no posts that pull nothing)
    heard = "\n".join(f"- {i['title']} ({i['source']}) {i['url']}" for i in news)
    lean = ""
    if weights:
        lean = "\nLean toward these formats (they bring visits): " + ", ".join(
            f"{k} {v:.0%}" for k, v in sorted(weights.items(), key=lambda kv: -kv[1]))
    out = text_provider.generate_json(instructions(platform, kind, recent),
                                      f"HAPPENING\n{heard}\n\nMATERIAL\n{material()}{lean}\n\nWrite up to {n} posts.",
                                      SCHEMA, max_output_tokens=6000, reasoning_effort="low")
    posts = out.value.get("posts") or []
    links = set(l.split(" | ")[1] for l in material().splitlines() if " | " in l)
    keep, dropped = [], []
    for p in posts:
        given = p.get("link") or ""
        p["link"] = our_link(given, links)
        if not (p.get("text") and p.get("news") and p["link"]):
            dropped.append(f"no text, news or link of ours ({given[:80]})")
            continue
        if kind == "card":
            p["text"] = caption(p, platform)
        else:
            p["text"] = with_link_and_tags(p, given)
        tag = tagged(p["link"], platform, p.get("format", "just_dropped"))
        p["text"] = p["text"].replace(p["link"], tag)
        p["replies"] = [r.replace(p["link"], tag) for r in p.get("replies") or []]
        p["link"] = tag
        keep.append(p)
    print(json.dumps({"drafted": platform, "written": len(posts), "kept": len(keep), "dropped": dropped}), file=sys.stderr)
    return keep
