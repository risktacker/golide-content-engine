"""External videos (owner direction 2026-11-03).

"An option just for external video creation: upload my own audio, with a placeholder for the
script that was used so it can be cross-checked. It creates the video from that instead of the
engine's own script. Any day, any time, nothing to do with the schedule."

The engine skips topic discovery, research and script writing, and builds the video from the
owner's script and recording exactly as for any other video. An optional link goes into the
YouTube description and the Facebook and LinkedIn captions.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

PURPOSE = "external-video"
MAX_LINE_WORDS = 14


def is_external(spec: dict[str, Any]) -> bool:
    return spec.get("purpose") == PURPOSE


def external_info(spec: dict[str, Any]) -> dict[str, Any]:
    return dict(spec.get("external") or {})


# ---------------------------------------------------------------------------
# The owner's script, as he recorded it, split into screen lines (no word changes)
# ---------------------------------------------------------------------------

def _chunks(sentence: str) -> list[str]:
    """Split one sentence into breath-sized lines of at most MAX_LINE_WORDS words,
    preferring the commas, never changing a word."""
    words = sentence.split()
    if len(words) <= MAX_LINE_WORDS:
        return [sentence]
    pieces = [p.strip() for p in re.split(r"(?<=[,;:])\s+", sentence) if p.strip()]
    lines: list[str] = []
    current: list[str] = []
    for piece in pieces:
        piece_words = piece.split()
        if current and len(current) + len(piece_words) > MAX_LINE_WORDS:
            lines.append(" ".join(current))
            current = []
        current.extend(piece_words)
        while len(current) > MAX_LINE_WORDS:
            # A long stretch with no comma: split it evenly.
            parts = -(-len(current) // MAX_LINE_WORDS)
            size = -(-len(current) // parts)
            lines.append(" ".join(current[:size]))
            current = current[size:]
    if current:
        lines.append(" ".join(current))
    return lines


def owner_script_plan(script: str, title: str) -> dict[str, Any]:
    """The scene plan the rest of the engine expects, built from the owner's own words."""
    text = " ".join(str(script or "").split())
    if len(text.split()) < 8:
        raise ValueError("the script is too short (fewer than 8 words)")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    texts = [line for sentence in sentences for line in _chunks(sentence)]
    lines = []
    for index, line in enumerate(texts):
        section = "claim" if index == 0 else "cta" if index == len(texts) - 1 else "proof"
        lines.append({
            "chapter": 0, "section": section, "text": line, "emphasis": "",
            "visual": "icon_hero", "subjects": [], "label": "", "follow": False,
        })
    return {"title": title, "chapters": [], "lines": lines}


SCRIPT_RESEARCH = (
    "The script below is finished and approved by its owner: it is never changed, corrected or judged for style. Research it so "
    "that a storyboard can show the real things it talks about. Find the person or company it is about, the product, and every "
    "fact, number, place and tool it names. For each, give a claim in the script's own meaning with the direct URL of the page "
    "that shows it best: first the official page (the product's own site, its App Store page, the person's own channel or "
    "profile), then a news article about this very story that carries real photos of the person and the product. At least 6 "
    "different pages when they exist, each one about this story: never a site's general front page, never a page about another "
    "person or product with the same name. core_fact is the script's main fact with its best source and date; verified is true "
    "only when you read it there. Every claim requires a direct source URL that you opened.")


def merge_research(own: dict[str, Any], found: dict[str, Any]) -> dict[str, Any]:
    """The owner's own links first, then what research found; one page once."""
    claims = [c for c in own["claims"] if c.get("source_url")]
    have = {str(c["source_url"]).rstrip("/") for c in claims}
    return {**found, "claims": claims + [c for c in found.get("claims") or [] if str(c.get("source_url") or "").rstrip("/") not in have]}


def external_research(spec: dict[str, Any]) -> dict[str, Any]:
    """What is known before any research: the owner's own links."""
    # 2026-12-25: his links are the real pages of the story (captured and shown where they are said); without them the only
    # page was the App Store's front page, on screen seven times
    info = external_info(spec)
    pages = [(str(info.get("link", "")), "Owner"), (str(info.get("reference_link", "")), "The real thing the video is about")]
    pages += [(str(x.get("url", "")), str(x.get("label", ""))) for x in info.get("links") or []]
    seen, claims = set(), []
    for url, label in pages:
        if url and url not in seen:
            seen.add(url)
            claims.append({"claim": label if label != "Owner" else "The owner's own script.", "source_title": label,
                           "source_url": url, "published_or_updated": ""})
    for x in info.get("pages") or []:        # real pages to show, never in the description (owner 2026-12-25: "everything leads to Golide")
        if str(x.get("url") or "") and x["url"] not in seen:
            seen.add(x["url"])
            claims.append({"claim": str(x.get("claim") or x.get("title") or ""), "source_title": str(x.get("title") or ""),
                           "source_url": x["url"], "published_or_updated": ""})
    return {"summary": "Video built from the owner's own script and recording.",
            "claims": claims or [{"claim": "The owner's own script.", "source_title": "Owner", "source_url": "",
                                  "published_or_updated": ""}]}


# ---------------------------------------------------------------------------
# The optional link
# ---------------------------------------------------------------------------

def link_lines(links: list[dict[str, str]]) -> list[str]:
    """2026-12-25 (owner: "separated direct specific links"): what it is, then its address, one line each."""
    return [f"{str(x.get('label') or 'Link').strip()}: {str(x['url']).strip()}" for x in links or [] if str(x.get("url") or "").startswith("https://")]


def ours(link: str) -> bool:
    """A page of GOLIDE itself. Owner 2026-12-26: only these may lead a description or a caption."""
    return bool(re.match(r"https?://(?:[\w-]+\.)*golidee\.com(?:[/?#]|$)|https?://(?:www\.)?whop\.com/easy-with-golide(?:[/?#]|$)",
                         str(link or "").strip(), re.I))


def with_link(text: str, link: str, lead: str = "Link") -> str:
    """The link at the top of a description or caption (once)."""
    text = str(text or "").strip()
    link = str(link or "").strip()
    if not link or link in text:
        return text
    return f"{lead}: {link}\n\n{text}" if text else f"{lead}: {link}"


# ---------------------------------------------------------------------------
# The owner's optional reference: a picture of the real thing, or a link to it
# ---------------------------------------------------------------------------

def reference_note(spec: dict[str, Any]) -> str:
    """For the storyboard: the owner says what the real thing is (look it up, draw it as it is)."""
    url = str(external_info(spec).get("reference_link", "")).strip()
    if not url:
        return ""
    return (f"\nREFERENCE FROM THE OWNER: {url}\nThis is the real thing the video is about. Use web search "
            "to see exactly what it is and what it looks like, and draw it as it really is.\n")


def fetch_media(ref: str, dest: Path) -> Path:
    import shutil
    import urllib.request

    dest.parent.mkdir(parents=True, exist_ok=True)
    if ref.startswith("r2://"):
        from ..storage.r2 import r2_store_from_environment
        store = r2_store_from_environment()
        if store is None:
            raise RuntimeError("R2 is required to fetch Studio media")
        with urllib.request.urlopen(store.resolve(ref, expires_seconds=3600), timeout=90) as response:
            dest.write_bytes(response.read())
    elif ref.startswith("https://"):
        with urllib.request.urlopen(ref, timeout=90) as response:
            dest.write_bytes(response.read())
    else:
        shutil.copyfile(Path(ref).expanduser(), dest)
    return dest


def reference_plate(source: Path, target: Path) -> Path:
    """The owner's real picture as the product picture (the pen traces its outline, then it fills in)."""
    from PIL import Image

    image = Image.open(source).convert("RGBA")
    image.thumbnail((1024, 1024))
    pad = max(8, image.width // 40)
    plate = Image.new("RGBA", (image.width + pad * 2, image.height + pad * 2), (0, 0, 0, 0))
    plate.paste(image, (pad, pad), image)
    target.parent.mkdir(parents=True, exist_ok=True)
    plate.save(target)
    target.with_suffix(".plate.json").write_text(json.dumps({"kind": "product", "source": "owner"}) + "\n",
                                                 encoding="utf-8")
    return target
