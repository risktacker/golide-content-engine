from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


class YouTubeMetadataError(ValueError):
    pass


_TIMESTAMP = re.compile(r"^(?:(\d+):)?([0-5]?\d):([0-5]\d)\s+\S")


def load_metadata_policy(path: str | Path) -> dict[str, Any]:
    policy = json.loads(Path(path).read_text(encoding="utf-8"))
    if policy.get("titles", {}).get("short", {}).get("hashtags_in_title") is not False:
        raise YouTubeMetadataError("Short titles must not default to hashtags")
    if policy.get("upload_defaults", {}).get("video_language") != "en":
        raise YouTubeMetadataError("The current production language must remain English")
    return policy


def _seconds(timestamp: str) -> int:
    pieces = [int(piece) for piece in timestamp.split(":" )]
    if len(pieces) == 2:
        return pieces[0] * 60 + pieces[1]
    return pieces[0] * 3600 + pieces[1] * 60 + pieces[2]


def validate_chapters(lines: list[str]) -> None:
    stamps: list[int] = []
    for line in lines:
        match = _TIMESTAMP.match(line.strip())
        if not match:
            raise YouTubeMetadataError(f"Invalid chapter: {line}")
        stamp = line.strip().split(maxsplit=1)[0]
        stamps.append(_seconds(stamp))
    if len(stamps) < 3:
        raise YouTubeMetadataError("At least three chapters are required")
    if stamps[0] != 0:
        raise YouTubeMetadataError("The first chapter must start at 00:00")
    if stamps != sorted(set(stamps)):
        raise YouTubeMetadataError("Chapters must be unique and ascending")
    if any(b - a < 10 for a, b in zip(stamps, stamps[1:])):
        raise YouTubeMetadataError("Each chapter must last at least 10 seconds")


def validate_upload_metadata(metadata: dict[str, Any], policy: dict[str, Any]) -> None:
    fmt = metadata.get("format")
    if fmt not in {"short", "long"}:
        raise YouTubeMetadataError("format must be short or long")
    title = str(metadata.get("title", "")).strip()
    description = str(metadata.get("description", "")).strip()
    if not title or len(title) > 100:
        raise YouTubeMetadataError("title is required and cannot exceed 100 characters")
    if "#" in title:
        # owner 2026-12-15: hashtags in titles are wanted. The owner's own hashtags are kept for the upload title
        # (title_with_hashtags puts them back) and taken out of the title that covers and thumbnails read.
        import re as _re
        own = _re.findall(r"#(?!\d+\b)\w+", title)        # "#1" is a rank, not a hashtag (2026-12-25)
        metadata["title_tags"] = list(dict.fromkeys(list(metadata.get("title_tags") or []) + own))
        title = " ".join(_re.sub(r"#(?!\d+\b)\w+", " ", title).split())
        metadata["title"] = title
        if not title:
            raise YouTubeMetadataError("title has no words besides hashtags")
    if len(description) > 5000:
        raise YouTubeMetadataError("description cannot exceed 5,000 characters")
    tags = [str(tag).strip() for tag in metadata.get("tags", []) if str(tag).strip()]
    if sum(len(tag) + (2 if " " in tag else 0) for tag in tags) + max(0, len(tags) - 1) > 500:
        raise YouTubeMetadataError("tags exceed YouTube's 500-character total")
    if len(tags) != len({tag.casefold() for tag in tags}):
        raise YouTubeMetadataError("tags must be unique")
    if metadata.get("video_language") != policy["upload_defaults"]["video_language"]:
        raise YouTubeMetadataError("video language does not match channel policy")
    if metadata.get("recording_location") and not metadata.get("location_is_material"):
        raise YouTubeMetadataError("do not use recording location as demographic targeting")
    altered = metadata.get("altered_content")
    if altered not in {True, False}:
        raise YouTubeMetadataError("altered_content must be explicitly reviewed")
    chapters = metadata.get("chapters", [])
    if fmt == "long":
        if chapters:  # chapters come from the real recording; none is allowed, wrong ones are not
            validate_chapters(chapters)
    elif chapters:
        raise YouTubeMetadataError("Shorts do not use manual chapters")


# ---------------------------------------------------------------------------
# SEO layout (owner direction 2026-10-13; keyword line dropped from YouTube
# descriptions 2026-10-21, the keywords live in the tags):
#   summary paragraphs
#   chapters (long videos, added from the real recording)
#   hashtags
# YouTube also gets more than 20 tags.
# ---------------------------------------------------------------------------

def _clean_hashtags(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        word = "".join(ch for ch in str(item) if ch.isalnum())
        if word and ("#" + word).casefold() not in {h.casefold() for h in out}:
            out.append("#" + word)
    return out[:8]  # YouTube ignores every hashtag when there are more than 15


def _clean_keywords(items: list[str], limit: int = 20) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        word = " ".join(str(item).replace(",", " ").replace("#", "").split())
        if word and word.casefold() not in seen:
            seen.add(word.casefold())
            out.append(word)
    return out[:limit]


def seo_body(description: str) -> str:
    """The summary paragraphs only: no hashtag lines, no keyword or chapter lines,
    and no web-search citations or links (2026-10-16: "([site](url?utm_source=openai))"
    leaked into a description once the metadata writer could search the web)."""
    import re
    from .engine.social_copy import strip_citations
    rows = [r for r in description.splitlines() if not r.strip().startswith("#")]
    text = strip_citations("\n".join(rows))
    text = re.sub(r"\(\s*\[?[\w.-]+\.[a-z]{2,}\]?\s*\)", "", text)   # leftover "(site.com)"
    text = re.sub(r"\s*https?://\S+", "", text)
    text = re.sub(r"[ \t]+([.,;:!?])", r"\1", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def compose_description(body: str, keywords: list[str], hashtags: list[str]) -> str:
    """Summary, then hashtags. The keywords go into the tags only (2026-10-21): a
    comma-separated keyword list in a description is keyword stuffing under YouTube's
    spam policy and can get a video demoted."""
    del keywords  # kept in the signature: the tags still use them
    parts = [seo_body(body)]
    tags = _clean_hashtags(hashtags)
    if tags:
        parts.append(" ".join(tags))
    return "\n\n".join(p for p in parts if p)


def youtube_tag_cost(tag: str) -> int:
    """YouTube counts a tag with a space as if it were quoted (+2 characters)."""
    return len(tag) + (2 if " " in tag else 0)


def clean_tag(tag: str) -> str:
    """Only characters YouTube accepts in a tag (2026-10-14: an upload failed with invalidTags)."""
    text = "".join(ch for ch in str(tag) if ch.isalnum() or ch in " -&.'")
    return " ".join(text.replace("'", "").split())[:30].strip()


def fit_tags(tags: list[str], keywords: list[str], limit_chars: int = 460, minimum: int = 21) -> list[str]:
    """More than 20 unique tags, safely inside YouTube's 500-character budget,
    counted the way YouTube counts them (quotes around multi-word tags, commas)."""
    pool = _clean_keywords(list(tags) + list(keywords) + ["AI news", "tech news", "artificial intelligence",
                                                          "AI explained", "automation", "technology", "AI tools",
                                                          "AI trends", "future of AI", "tech explained",
                                                          "machine learning", "AI update", "AI technology",
                                                          "new technology", "AI for beginners"], limit=60)
    out: list[str] = []
    seen: set[str] = set()
    for raw in pool:
        tag = clean_tag(raw)
        if len(tag) < 2 or tag.casefold() in seen:
            continue
        cost = sum(youtube_tag_cost(t) for t in out) + max(0, len(out) - 1)
        if cost + youtube_tag_cost(tag) + (1 if out else 0) <= limit_chars:
            out.append(tag)
            seen.add(tag.casefold())
    return out


def main_name(metadata: dict, script: str) -> str:
    """The name that pulls people in, only when the script really says it (never a name the video is not about)."""
    import re
    name = " ".join(str(metadata.get("main_name") or "").replace("#", "").split())[:40]
    return name if len(name) > 1 and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", script, re.I) else ""


def person_name(metadata: dict, script: str) -> str:
    """The person the story is about, by full name; the script may say only a part of it ("Boris")."""
    name = " ".join(str(metadata.get("person") or "").replace("#", "").split())[:40]
    parts = [w for w in re.findall(r"[^\W\d_]+", name) if len(w) > 2]
    return name if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", script, re.I) for w in parts) else ""


def with_person(metadata: dict, script: str) -> dict:
    """Owner 2026-12-26 ("the words are generic, 'creator' all that"): a story about a person carries his real name in the
    title, the hashtags and the tags; "Claude Code's Creator" pulls nobody."""
    name, out = person_name(metadata, script), dict(metadata)
    if not name:
        return out
    squash = lambda v: "".join(ch for ch in str(v) if ch.isalnum()).casefold()
    title = " ".join(str(out.get("title") or "").split())
    if squash(name) not in squash(title):
        room = 100 - len(name) - 2
        out["title"] = f"{name}: {title if len(title) <= room else title[:room].rsplit(' ', 1)[0].rstrip(',.;:-')}"
    tag = _clean_hashtags([name])
    out["title_tags"] = list(dict.fromkeys(list(out.get("title_tags") or []) + tag))
    out["hashtags"] = list(dict.fromkeys(list(out.get("hashtags") or []) + [t for t in tag if squash(t) not in {squash(h) for h in out.get("hashtags") or []}]))
    if squash(name) not in {squash(t) for t in out.get("tags") or []}:
        out["tags"] = [name] + list(out.get("tags") or [])
    return out


def with_main_name(metadata: dict, script: str) -> dict:
    """Owner 2026-12-24 ("every short with no pulling keyword name is not doing us good including long form... it's both
    title and hashtag, this in description and keywords tags"): the story's most searched name stands in the title's
    words, first in the hashtags (so it is in the title's hashtags too), in the description's first line and in the tags."""
    out = with_person(metadata, script)
    name = main_name(out, script)
    if not name:
        return out
    squash = lambda v: "".join(ch for ch in str(v) if ch.isalnum()).casefold()
    title = " ".join(str(out.get("title") or "").split())
    if squash(name) not in squash(title):
        room = 100 - len(name) - 2
        out["title"] = f"{name}: {title if len(title) <= room else title[:room].rsplit(' ', 1)[0].rstrip(',.;:-')}"
    tag = _clean_hashtags([name])
    out["title_tags"] = list(dict.fromkeys(tag + list(out.get("title_tags") or [])))
    out["hashtags"] = tag + [h for h in out.get("hashtags") or [] if squash(h) != squash(name)]
    first, *rest = str(out.get("description") or "").strip().split("\n")
    if squash(name) not in squash(first):
        out["description"] = "\n".join([f"{name}: {first}".rstrip(": "), *rest])
    out["tags"] = [name] + [t for t in out.get("tags") or [] if squash(t) != squash(name)]
    out["keywords"] = [name] + [k for k in out.get("keywords") or [] if squash(k) != squash(name)]
    return out


def title_hashtags(metadata: dict, fmt: str | None = None) -> list[str]:
    """The hashtags a title carries: the video's own (its hashtags, then its keywords as one word each)."""
    fmt = fmt or str(metadata.get("format") or "")
    found = _clean_hashtags(list(metadata.get("title_tags") or []) + list(metadata.get("hashtags") or []) +
                            ["".join(w[:1].upper() + w[1:] for w in str(k).split()) for k in metadata.get("keywords") or []])
    found = [h for h in found if 3 <= len(h) <= 24 and not h[1:].isdigit()]
    if fmt == "short" and "#shorts" not in {h.casefold() for h in found}:
        found.insert(0, "#Shorts")
    for extra in ("#GOLIDE", "#AI"):                  # never fewer than 2
        if len(found) < 2 and extra.casefold() not in {h.casefold() for h in found}:
            found.append(extra)
    return found


def title_with_hashtags(title: str, metadata: dict, fmt: str | None = None, limit: int = 100) -> str:
    """Owner 2026-12-15: every title on every platform carries at least 2 hashtags (3 when they fit). The title's
    own words stay as written; the hashtags follow it, within the platform's 100 characters (the words are shortened
    at a word only when two hashtags would not fit). A title that already has 2 is left as it is."""
    title = " ".join(str(title or "").split())
    if len(re.findall(r"#(?!\d+\b)\w", title)) >= 2:
        return title[:limit]
    have = {w.casefold() for w in title.split() if re.match(r"#(?!\d+\b)\w", w)}
    tags = [h for h in title_hashtags(metadata, fmt) if h.casefold() not in have]
    need = max(0, 2 - len(have))
    if not tags or need == 0:
        return title[:limit]
    picked = tags[:need]
    for extra in tags[need:need + 1]:                 # a third when it still fits
        if len(title) + len(" ".join(picked + [extra])) + 1 <= limit:
            picked.append(extra)
    tail = " " + " ".join(picked)
    if len(title) + len(tail) > limit:
        title = title[:limit - len(tail)].rsplit(" ", 1)[0].rstrip(",.;:-")
    return (title + tail)[:limit]


def direct_caption(title: str, metadata: dict[str, Any]) -> str:
    """TikTok and Instagram (owner 2027-01-01: "that long description... next time we need a direct one"): the title, one sentence of what
    the viewer gets, 5 hashtags once. No keyword list, no second telling of the story."""
    clean = re.sub(r"\s*#[A-Za-z]\w*", "", title).strip()          # "#1" is a word of the title, not a hashtag
    first = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", re.sub(r"\b(Jr|Sr|Mr|Mrs|Dr|vs)\.", r"\1\0", str(metadata.get("seo_body") or "").strip().split("\n")[0]))[0].replace("\0", ".")
    if len(first) > 200:
        first = first[:200].rsplit(" ", 1)[0].rstrip(",;:") + "."
    tags, seen = [], set()
    for t in metadata.get("hashtags") or []:
        t = "#" + str(t).lstrip("#")
        if t.lower() not in seen:
            seen.add(t.lower()); tags.append(t)
    return "\n\n".join(x for x in (clean, first if first.lower() != clean.lower() else "", " ".join(tags[:5])) if x)


def social_caption(title: str, metadata: dict, limit: int, include_link: bool = True) -> str:
    """Title, summary, keywords, chapters and hashtags, trimming only the summary to fit."""
    title = title_with_hashtags(title, metadata)        # owner 2026-12-15: 2+ hashtags in every title
    keys = ", ".join(_clean_keywords(metadata.get("keywords") or []))
    tags = " ".join(_clean_hashtags(metadata.get("hashtags") or []))
    chapters = "\n".join(metadata.get("chapters") or [])
    body = seo_body(str(metadata.get("seo_body") or metadata.get("description", "")))
    if not keys and not tags:  # older metadata: keep the full description as it was
        return (title.strip() + "\n\n" + str(metadata.get("description", "")).strip())[:limit]
    # 2026-11-03: an external video's link goes with it (Instagram leaves it out:
    # links in its captions cannot be tapped).
    link = str(metadata.get("link") or "").strip() if include_link else ""
    # 2026-12-30 (owner: "why are you using links"): the first lines are the story; the link closes the post, one short line
    last = f"More: {link}" if link else ""
    tail = "\n\n".join(p for p in (keys, ("Chapters\n" + chapters) if chapters else "", tags, last) if p)
    room = max(0, limit - len(title) - len(tail) - 8)
    if len(body) > room:
        body = body[:room].rsplit(" ", 1)[0].rstrip(",.;:") + "..."
    return "\n\n".join(p for p in (title.strip(), body, tail) if p)[:limit]


def deep_links(text: str, root: Path | None = None, most: int = 3) -> list[tuple[str, str]]:
    """Owner 2026-12-15: a link straight to the promised thing. The golidee.com page of every tool the video names
    (and a workflow whose title words it says), most-named first: [(label, url)]."""
    import re
    root = root or Path(__file__).resolve().parents[2]
    try:
        site = json.loads((root / "config" / "site-links.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    low = str(text or "").lower()
    hits = []
    for t in site.get("tools") or []:
        n = len(re.findall(rf"(?<![a-z0-9]){re.escape(t['name'].lower())}(?![a-z0-9])", low))
        if n:
            hits.append((n, t["name"], f"{site['base']}/ai-tools/{t['id']}"))
    hits.sort(key=lambda h: -h[0])
    out = [(name, url) for _, name, url in hits[:most]]
    for w in site.get("workflows") or []:
        words = [x for x in re.findall(r"[a-z]+", w["title"].lower()) if len(x) > 3]
        if words and sum(x in low for x in words) >= max(2, len(words) - 1):
            out.append((w["title"], f"{site['base']}/workflows/{w['slug']}"))
            break
    return out
