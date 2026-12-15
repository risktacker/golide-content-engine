"""What is happening right now (owner 2026-12-15: "happening kind of posts"): free public sources, the last 48 hours,
AI and developer-tool news only. Every loop post starts from one of these items."""
from __future__ import annotations

import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

UA = {"User-Agent": "golide-loop/1.0 (+https://golidee.com)"}
RSS = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "Hugging Face": "https://huggingface.co/blog/feed.xml",
    "Product Hunt": "https://www.producthunt.com/feed",
    "The Verge AI": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
}
AI = re.compile(r"\b(ai|llm|gpt|claude|anthropic|openai|gemini|llama|mistral|agent|agents|copilot|cursor|model|"
                r"prompt|automation|n8n|zapier|notion|midjourney|runway|elevenlabs|perplexity|chatbot|rag|mcp)\b", re.I)


def _get(url: str, timeout: int = 20) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def hacker_news(since: datetime) -> list[dict]:
    q = f"https://hn.algolia.com/api/v1/search?tags=front_page&numericFilters=created_at_i>{int(since.timestamp())}&hitsPerPage=50"
    hits = json.loads(_get(q)).get("hits") or []
    return [{"source": "Hacker News", "title": h["title"], "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
             "score": int(h.get("points") or 0)} for h in hits if h.get("title")]


def github_trending() -> list[dict]:
    html = _get("https://github.com/trending?since=daily").decode("utf-8", "ignore")
    out = []
    for m in re.finditer(r'<h2 class="h3 lh-condensed">\s*<a[^>]*href="/([^"]+)"', html):
        repo = m.group(1).strip()
        tail = html[m.end(): m.end() + 1500]
        d = re.search(r'<p class="col-9[^"]*">\s*(.*?)\s*</p>', tail, re.S)
        desc = re.sub(r"<[^>]+>", "", d.group(1)).strip() if d else ""
        out.append({"source": "GitHub trending", "title": f"{repo}: {desc}"[:200], "url": f"https://github.com/{repo}", "score": 0})
    return out


def rss(name: str, url: str, since: datetime) -> list[dict]:
    root = ET.fromstring(_get(url))
    out = []
    for item in root.iter():
        tag = item.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        get = {c.tag.split("}")[-1]: c for c in item}
        title = (get.get("title").text or "").strip() if get.get("title") is not None else ""
        link = get.get("link")
        href = (link.get("href") or link.text or "").strip() if link is not None else ""
        when = None
        for k in ("pubDate", "published", "updated"):
            if get.get(k) is not None and get[k].text:
                try:
                    when = parsedate_to_datetime(get[k].text) if k == "pubDate" else datetime.fromisoformat(get[k].text.replace("Z", "+00:00"))
                except (TypeError, ValueError):
                    pass
                break
        if title and href and (when is None or when >= since):
            out.append({"source": name, "title": title, "url": href, "score": 0})
    return out


def happening(hours: int = 48, most: int = 25) -> list[dict]:
    """AI and tool news of the last `hours`, freshest sources first; a source that fails is skipped."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    items: list[dict] = []
    for fn in (lambda: hacker_news(since), github_trending, *[(lambda n=n, u=u: rss(n, u, since)) for n, u in RSS.items()]):
        try:
            items += fn()
        except Exception:  # noqa: BLE001 - one source down never stops the loop
            continue
        time.sleep(0.2)
    seen, out = set(), []
    for it in sorted(items, key=lambda i: -i["score"]):
        key = re.sub(r"\W+", " ", it["title"].lower())[:60]
        if key in seen or not (AI.search(it["title"]) or it["source"] in ("OpenAI", "Google AI", "Hugging Face")):
            continue
        seen.add(key)
        out.append(it)
    return out[:most]
