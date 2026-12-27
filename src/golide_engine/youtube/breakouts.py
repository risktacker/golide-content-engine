"""YouTube decides the topic (owner direction 2026-10-21).

"Our go for videos is YouTube and that's the final decider and first decider and
base of our so-called trend. You don't go against the trend, you join it."

Every topic search starts here: tech videos from the last 48 hours that are
taking numbers right now, measured two ways:
* views per hour since upload (momentum), and
* breakout: views against the channel's own average per video, so a small
  channel beating its normal 50x counts as much as a giant channel's hit.
The planner then builds our candidates on these videos: the same topic, a title
modelled on the winning one with a few words changed, and our own script
structure and visuals. News is only used for the facts.

2026-10-22 (owner: "how do you model from a short? That is referencing, not
modelling"): a long video models a long video and a short models a short; a
source must clear the numbers bar; our title keeps the source title and changes
one to three words, checked here in code, not left to the model.
"""

from __future__ import annotations

import difflib
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# Long videos build views more slowly than shorts, so they get a longer fresh window
# (2026-10-22: a 7-minute breakdown 54 hours old must still count on Saturday).
FRESH_HOURS = {"long": 72, "short": 48}
WIDER_HOURS = 96          # when the fresh window is thin, look a little further back
MIN_RESULTS = 6
# Safety net only, when config/trend-sources.json is missing (2026-10-22: the sources
# are YouTube's own charts, the tech channels and a rotating industry watchlist).
SEED_QUERIES = (
    "AI", "Tesla", "Elon Musk", "iPhone Apple", "robot", "ChatGPT OpenAI", "Nvidia",
    "new technology", "gadget", "Google AI", "SpaceX", "hacker cybersecurity",
)
SOURCES_FILE = Path(__file__).resolve().parents[3] / "config" / "trend-sources.json"
SKIP_CATEGORIES = {"10", "17", "20"}   # music, sport, gaming: not our lane

# Same format only. YouTube's search filter: "medium" is 4 to 20 minutes, "short" under 4.
SEARCH_DURATION = {"long": "medium", "short": "short"}
LONG_MIN_SECONDS = 240
SHORT_MAX_SECONDS = 180

# The numbers bar: a source must be taking numbers right now (owner: "this is the game of numbers").
MIN_VIEWS_PER_HOUR = 2000
MIN_BREAKOUT = 5.0

# Our title is their title with one to three words changed.
MAX_TITLE_CHANGES = 3


def duration_seconds(iso: str) -> int:
    """YouTube's ISO 8601 duration (PT1H2M3S) in seconds; 0 when unreadable."""
    match = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", str(iso or ""))
    if not match:
        return 0
    d, h, m, s = (int(x or 0) for x in match.groups())
    return d * 86400 + h * 3600 + m * 60 + s


def fits_format(seconds: int, fmt: str) -> bool:
    if fmt == "short":
        return 0 < seconds <= SHORT_MAX_SECONDS
    return seconds >= LONG_MIN_SECONDS


def passes_bar(item: dict[str, Any]) -> bool:
    return (float(item.get("views_per_hour", 0)) >= MIN_VIEWS_PER_HOUR
            or float(item.get("breakout", 0)) >= MIN_BREAKOUT)


def _title_words(title: str) -> list[str]:
    text = re.sub(r"#\w+", " ", str(title))          # hashtags are dropped for free
    return re.findall(r"[a-z0-9']+", text.lower().replace("’", "'"))


def title_changes(source: str, ours: str) -> int:
    """Words changed between the source title and ours (replaced, added or removed)."""
    a, b = _title_words(source), _title_words(ours)
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in ops if tag != "equal")


def title_tweak_problem(source: str, ours: str) -> str:
    """Empty when ours is the source title with one to MAX_TITLE_CHANGES words changed."""
    if not str(ours).strip():
        return "no title"
    if len(str(ours)) > 100:
        return "longer than 100 characters"
    changed = title_changes(source, ours)
    if changed == 0:
        return "identical to the source title; change one to three words"
    if changed > MAX_TITLE_CHANGES:
        return f"changes {changed} words of the source title; keep it and change one to {MAX_TITLE_CHANGES}"
    return ""


def _age_hours(published: str, now: datetime) -> float:
    at = datetime.fromisoformat(published.replace("Z", "+00:00"))
    return max(1.0, (now - at).total_seconds() / 3600)


NEWS_WORDS = re.compile(r"\b(news|tv|television|times|post|journal|herald|tribune|reuters|bloomberg|cnbc)\b", re.I)


def is_news_channel(channel: str, sources: dict | None = None) -> bool:
    """Owner 2026-11-10: the channel is for explaining, so creators lead and news channels follow."""
    named = {c.lower() for c in (sources or load_sources()).get("news_channels", [])}
    return str(channel).strip().lower() in named or bool(NEWS_WORDS.search(str(channel)))


def score(vph: float, breakout: float) -> float:
    """0 to 100. Owner direction 2026-10-28: speed leads. Views per hour is the proof that people
    want the topic now (up to 85 points); beating its own channel's normal only breaks ties (up to
    15). Before, a 25x breakout at 32K/hour beat a video doing 118K/hour."""
    return round(min(85.0, math.log10(1 + vph) * 17) + min(15.0, math.log10(1 + breakout) * 7), 1)


NON_ENGLISH_WORDS = {
    "le", "la", "les", "des", "est", "une", "du", "pour", "avec", "sur", "dans", "leur", "déjà", "très", "pas",
    "el", "los", "las", "una", "por", "para", "con", "que", "del", "es", "muy", "der", "die", "das", "und", "ist",
    "nicht", "mit", "auf", "ein", "eine", "il", "di", "che", "della", "um", "uma", "não", "com", "ao", "nos",
    "và", "của", "có", "không", "này", "là", "những",
}


def is_english(title: str, snippet: dict | None = None) -> bool:
    """Owner direction 2026-10-28: the channel is English, so only English videos are modelled
    (a French source gave us a French title). Uses YouTube's language tags when present, then
    the title: non-Latin scripts, accented letters, or common non-English words fail."""
    snippet = snippet or {}
    for key in ("defaultAudioLanguage", "defaultLanguage"):
        lang = str(snippet.get(key) or "").lower()
        if lang and not lang.startswith("en"):
            return False
    text = re.sub(r"#\w+", " ", str(title))
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return True
    if sum(1 for ch in letters if ord(ch) > 127) > max(1, len(letters) * 0.03):
        return False
    words = re.findall(r"[a-zà-ÿ']+", text.lower())
    hits = sum(1 for w in words if w in NON_ENGLISH_WORDS)
    return hits < 2 and not (len(words) <= 5 and hits >= 1 and not any(w in {"the", "and", "is", "of", "to"} for w in words))


def load_sources(path: Path | None = None) -> dict[str, Any]:
    try:
        return json.loads((path or SOURCES_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"chart_regions": ["US"], "chart_category": "28", "channels": [],
                "watchlist": list(SEED_QUERIES), "searches_per_run": len(SEED_QUERIES), "hot_terms_per_run": 0}


def rotation(items: list[str], count: int, day: int, offset: int = 0) -> list[str]:
    """A different slice of the watchlist each run, so every name is searched every few days."""
    if not items or count <= 0:
        return []
    start = (day * count + offset) % len(items)
    return [items[(start + i) % len(items)] for i in range(min(count, len(items)))]


TITLE_STOP = {
    "the", "this", "that", "these", "new", "how", "why", "what", "when", "who", "you", "your", "just", "full",
    "review", "best", "official", "first", "look", "here", "its", "it's", "all", "and", "for", "with", "now",
    "finally", "really", "every", "everything", "nobody", "everyone", "why", "is", "are", "was", "will", "can",
    "my", "i", "we", "our", "they", "breakdown", "explained", "update", "news", "video", "watch", "today",
    "introducing", "announcing", "vs", "top", "big", "huge", "insane", "crazy", "shorts", "short", "ai",
}


def hot_terms(items: list[tuple[str, str]], count: int) -> list[str]:
    """Names in the titles of several different channels right now ("Claude Duet",
    "Galaxy S26"): what the industry is talking about today, found without a list."""
    if count <= 0:
        return []
    seen: dict[str, set[str]] = {}
    for title, channel in items:
        words = re.findall(r"[A-Za-z0-9][A-Za-z0-9+.'-]*", re.sub(r"#\w+", " ", title))
        caps = [w.strip(".'") for w in words]
        run: list[str] = []
        terms: set[str] = set()
        for word in caps + [""]:
            keep = word and (word[0].isupper() or any(ch.isdigit() for ch in word)) and word.lower() not in TITLE_STOP
            if keep and len(word) >= 2:
                run.append(word)
                continue
            for size in (2, 1):
                for i in range(len(run) - size + 1):
                    term = " ".join(run[i:i + size])
                    if len(term) >= 3 and not term.isdigit():
                        terms.add(term)
            run = []
        for term in terms:
            seen.setdefault(term, set()).add(channel)
    ranked = sorted((t for t, ch in seen.items() if len(ch) >= 2), key=lambda t: (-len(seen[t]), -len(t.split()), t))
    picked: list[str] = []
    for term in ranked:
        if any(term.lower() in p.lower() or p.lower() in term.lower() for p in picked):
            continue
        picked.append(term)
        if len(picked) == count:
            break
    return picked


def _call(label: str, fn):
    try:
        return fn().execute(num_retries=2)   # a 503 of a moment is asked again
    except Exception as exc:  # noqa: BLE001 - one failed source never stops the search
        print(json.dumps({"status": "breakout_source_failed", "source": label, "error": str(exc)[:160]}))
        return {}


def _chart_videos(youtube: Any, sources: dict) -> list[dict]:
    """YouTube's own Science & Technology trending charts (1 quota unit per region)."""
    out: list[dict] = []
    for region in sources.get("chart_regions", []):
        response = _call(f"chart:{region}", lambda r=region: youtube.videos().list(
            part="snippet,statistics,contentDetails", chart="mostPopular",
            videoCategoryId=str(sources.get("chart_category", "28")), regionCode=r, maxResults=50))
        out += [dict(v, found_by=f"chart {region}") for v in response.get("items", [])]
    return out


def _channel_upload_ids(youtube: Any, handles: list[str], after: datetime, per_channel: int = 10) -> dict[str, str]:
    """Latest uploads of the tech channels that cover everything (2 quota units each)."""
    found: dict[str, str] = {}
    for handle in handles:
        channel = _call(f"channel:{handle}", lambda h=handle: youtube.channels().list(
            part="contentDetails", forHandle=h.lstrip("@")))
        items = channel.get("items") or []
        if not items:
            print(json.dumps({"status": "channel_handle_unknown", "handle": handle}))
            continue
        uploads = ((items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
        if not uploads:
            continue
        latest = _call(f"uploads:{handle}", lambda u=uploads: youtube.playlistItems().list(
            part="contentDetails", playlistId=u, maxResults=per_channel))
        for item in latest.get("items", []):
            details = item.get("contentDetails") or {}
            published = details.get("videoPublishedAt", "")
            try:
                fresh = datetime.fromisoformat(published.replace("Z", "+00:00")) >= after
            except ValueError:
                fresh = False
            if fresh and details.get("videoId"):
                found.setdefault(details["videoId"], f"channel {handle}")
    return found


def _search_ids(youtube: Any, queries: list[str], fmt: str, after: datetime, per_query: int) -> dict[str, str]:
    """YouTube search, the expensive source (100 quota units each), so it is used sparingly."""
    stamp = after.isoformat().replace("+00:00", "Z")
    found: dict[str, str] = {}
    for query in queries:
        response = _call(f"search:{query}", lambda q=query: youtube.search().list(
            part="id", q=q, type="video", order="viewCount", publishedAfter=stamp,
            videoDuration=SEARCH_DURATION.get(fmt, "medium"), maxResults=per_query,
            regionCode="US", relevanceLanguage="en", safeSearch="moderate"))
        for item in response.get("items", []):
            vid = item.get("id", {}).get("videoId")
            if vid:
                found.setdefault(vid, f"search {query}")
    return found


def _fetch(youtube: Any, found: dict[str, str]) -> list[dict]:
    ids = list(found)
    videos: list[dict] = []
    for start in range(0, len(ids), 50):
        batch = _call("videos", lambda chunk=ids[start:start + 50]: youtube.videos().list(
            part="snippet,statistics,contentDetails", id=",".join(chunk), maxResults=50))
        videos += [dict(v, found_by=found.get(v.get("id", ""), "")) for v in batch.get("items", [])]
    return videos


def _measure(youtube: Any, videos: list[dict], fmt: str, now: datetime) -> list[dict[str, Any]]:
    news_sources = load_sources()
    channel_ids = sorted({v["snippet"]["channelId"] for v in videos if v.get("snippet", {}).get("channelId")})
    channels: dict[str, dict] = {}
    for start in range(0, len(channel_ids), 50):
        batch = _call("channels", lambda chunk=channel_ids[start:start + 50]: youtube.channels().list(
            part="statistics,snippet", id=",".join(chunk), maxResults=50))
        channels.update({c["id"]: c for c in batch.get("items", [])})
    out, seen = [], set()
    for v in videos:
        if v.get("id") in seen:
            continue
        seen.add(v.get("id"))
        snippet, stats = v.get("snippet", {}), v.get("statistics", {})
        if str(snippet.get("categoryId", "")) in SKIP_CATEGORIES:
            continue
        if not is_english(snippet.get("title", ""), snippet):
            continue  # 2026-10-28: an English channel models English videos only
        seconds = duration_seconds((v.get("contentDetails") or {}).get("duration", ""))
        if not fits_format(seconds, fmt):
            continue
        views = int(stats.get("viewCount", 0) or 0)
        cstats = channels.get(snippet.get("channelId", ""), {}).get("statistics", {})
        per_video = int(cstats.get("viewCount", 0) or 0) / max(1, int(cstats.get("videoCount", 0) or 1))
        age = _age_hours(snippet.get("publishedAt", now.isoformat()), now)
        vph, breakout = views / age, views / max(1.0, per_video)
        out.append({
            "title": snippet.get("title", ""),
            "channel": snippet.get("channelTitle", ""),
            "subscribers": int(cstats.get("subscriberCount", 0) or 0),
            "views": views,
            "views_per_hour": round(vph, 1),
            "breakout": round(breakout, 1),
            "hours_old": round(age, 1),
            "duration_seconds": seconds,
            "format": fmt,
            "found_by": v.get("found_by", ""),
            "description": str(snippet.get("description", ""))[:300],
            "url": f"https://www.youtube.com/watch?v={v.get('id', '')}",
            "news": is_news_channel(snippet.get("channelTitle", ""), news_sources),
            "score": score(vph, breakout) * (0.5 if is_news_channel(snippet.get("channelTitle", ""), news_sources) else 1.0),
        })
    return out


def focus_channels(sources: dict, now: datetime, fmt: str = "long") -> dict[str, str]:
    """Owner 2026-11-22: the month's model channels and the style each one suggests; empty when off or past `until`.
    Long videos and Shorts have their own lists (Shorts: Ricks Clips, Afterhour Theory, Marshall)."""
    focus = sources.get("focus") or {}
    until = str(focus.get("until") or "")
    try:
        if until and now.date() > datetime.fromisoformat(until).date():
            return {}
    except ValueError:
        pass
    lane = focus.get("short_channels") if fmt == "short" else focus.get("channels")
    return {str(k): str(v) for k, v in (lane or {}).items()}


def _handle_or_search(youtube: Any, name: str) -> str:
    """A handle (@x) is used as is; a plain channel name is looked up once (search, 100 quota units)."""
    if name.startswith("@"):
        return name
    if re.fullmatch(r"UC[A-Za-z0-9_-]{22}", name):            # a channel id: its handle, without a search
        got = _call(f"channel:{name}", lambda: youtube.channels().list(part="snippet", id=name))
        handle = (((got.get("items") or [{}])[0].get("snippet") or {}).get("customUrl") or "")
        return handle if handle.startswith("@") else ("@" + handle if handle else "")
    found = _call(f"find:{name}", lambda: youtube.search().list(part="snippet", q=name, type="channel", maxResults=1))
    items = found.get("items") or []
    cid = ((items[0].get("snippet") or {}).get("channelId") or (items[0].get("id") or {}).get("channelId")) if items else ""
    if not cid:
        print(json.dumps({"status": "channel_name_unknown", "name": name}))
        return ""
    got = _call(f"channel:{cid}", lambda: youtube.channels().list(part="snippet", id=cid))
    handle = (((got.get("items") or [{}])[0].get("snippet") or {}).get("customUrl") or "")
    return handle if handle.startswith("@") else ("@" + handle if handle else "")


def focus_breakouts(youtube: Any, fmt: str, now: datetime, lane: dict[str, str], days: int,
                    limit: int = 25) -> list[dict[str, Any]]:
    """The month's model channels only (owner 2026-11-22): their videos of the last `days` in our format, best
    numbers first, each tagged with the style its channel suggests. No numbers bar: they post weekly."""
    handles = {}
    for name, style in lane.items():
        handle = _handle_or_search(youtube, name)
        if handle:
            handles[handle] = style
    after = now - timedelta(days=days)
    videos = _fetch(youtube, _channel_upload_ids(youtube, list(handles), after, per_channel=50 if fmt == "short" else 25))
    measured = _measure(youtube, videos, fmt, now)
    for b in measured:
        tag = str(b.get("found_by", ""))
        b["style"] = next((st for h, st in handles.items() if tag.lower().endswith(h.lower())), "goli")
    # 2026-12-24: a story does not go stale in two days: Shorts go by the views a story has earned, long videos by pace
    measured.sort(key=(lambda b: -b["views"]) if fmt == "short" else (lambda b: -b["score"]))
    print(json.dumps({"status": "focus_breakouts", "format": fmt, "channels": list(handles), "videos": len(measured)}))
    return measured[:limit]


def find_breakouts(youtube: Any, fmt: str = "long", now: datetime | None = None, hours: int | None = None,
                   queries: tuple | None = None, per_query: int = 15, limit: int = 25,
                   sources: dict | None = None) -> list[dict[str, Any]]:
    """Videos in our format taking the most numbers right now, best first; only those
    clearing the numbers bar. Sources (2026-10-22, the whole industry, not 12 phrases):
    YouTube's trending charts, the uploads of the big tech channels, searches for the
    names several channels are talking about today, and a rotating industry watchlist.
    Passing ``queries`` searches only those (used by tests and manual checks)."""
    now = now or datetime.now(timezone.utc)
    if queries is None:
        sources = sources or load_sources()
        lane = focus_channels(sources, now, fmt)
        if lane:
            return focus_breakouts(youtube, fmt, now, lane, int((sources.get("focus") or {}).get("days", 45)),
                                   max(limit, 40) if fmt == "short" else limit)
    fresh_hours = hours or FRESH_HOURS.get(fmt, 48)
    wide = now - timedelta(hours=max(WIDER_HOURS, fresh_hours))
    videos: list[dict] = []
    if queries is None:
        sources = sources or load_sources()
        videos = _chart_videos(youtube, sources)
        videos += _fetch(youtube, _channel_upload_ids(youtube, list(sources.get("channels", [])), wide))
        talked = [(v.get("snippet", {}).get("title", ""), v.get("snippet", {}).get("channelId", ""))
                  for v in videos]
        hot = hot_terms(talked, int(sources.get("hot_terms_per_run", 4)))
        day = now.date().toordinal()
        searches = hot + [q for q in rotation(list(sources.get("watchlist", [])),
                                              int(sources.get("searches_per_run", 8)), day,
                                              0 if fmt == "long" else 3)
                          if q.lower() not in {h.lower() for h in hot}]
        print(json.dumps({"status": "breakout_sources", "format": fmt, "chart_and_channel_videos": len(videos),
                          "hot_terms": hot, "searches": searches}))
    else:
        searches = list(queries)
    have = {v.get("id") for v in videos}
    videos += _fetch(youtube, {k: v for k, v in _search_ids(youtube, searches, fmt, wide, per_query).items()
                               if k not in have})
    measured = [b for b in _measure(youtube, videos, fmt, now) if passes_bar(b)]
    fresh = [b for b in measured if b["hours_old"] <= fresh_hours]
    out = fresh if len(fresh) >= MIN_RESULTS else measured
    out.sort(key=lambda b: -b["score"])
    return out[:limit]


BREAKOUT_RULES = """\
YOUTUBE DECIDES THE TOPIC (owner direction 2026-10-21: "you don't go against the
trend, you join it"). BREAKOUTS lists videos in OUR format (long models long, short
models short) from the last few days that are taking numbers right now, best first:
views per hour, and "breakout" = views against that channel's own average (50
means 50 times its normal). Every one has already cleared the numbers bar.
- Every candidate MUST be built on one breakout: set "source_breakout" to its
  number in the list (0 = the first). Prefer the top of the list.
- MODEL it, do not just reference it: the topic, the angle and the order of the
  story are theirs (read their title and description). The words, the facts and the
  visuals are ours, told more clearly.
- "model_title": THEIR EXACT TITLE with one to three words changed, nothing more.
  Keep their structure, hook, keywords and capitals. Never identical, never
  rewritten. Example: "The NEW Tesla Roadster: My Honest Reaction" becomes
  "The NEW Tesla Roadster: My Honest Breakdown". Drop hashtags.
- EXCEPT a breakout marked "news": true (a news channel). Never copy a news title
  (owner 2026-11-10: creator titles, not news titles). Write the title a top tech
  creator would put on that story: direct to the viewer or in the first person, a
  promise of what they will understand or be able to do, a curiosity gap, the same
  keywords. Examples of the shape: "I Studied 10,000 AI Websites... Here's What I
  Learned", "How One Developer Rebuilt Adobe For Free", "The $6.3B Crypto Heist,
  Explained Step By Step". Under 70 characters.
- THIS CHANNEL EXPLAINS, IT IS NOT NEWS (owner 2026-11-10). Prefer breakouts from
  creators that teach (how something is made, how it happened, how to do it, the
  steps, the fix) over news reports. Whatever the source, our angle is always the
  explanation: the brief says what the viewer will understand or be able to do.
- A topic GOLIDE already covered is fine when it is taking numbers again: give it a
  new narrative.
- Skip a breakout that is music, sport, gaming, gossip, party politics or plain
  company paperwork with nothing to show or explain.
- Use web search only to get the real facts and one credible source for the topic.
"""

# owner 2026-12-02 ("YouTube recap... how are you going to make a video about YouTube recap? You're going to show
# what?"): a video the engine models must have something to explain and show (a tool, a method, a build, how
# something works, what happened in tech). A platform's own promo, a sponsored plug, a year-in-review reel, a vlog,
# a reaction, a giveaway or a channel update has nothing to show beyond itself, so it is never picked.
NOT_MAKEABLE = re.compile(
    r"#\w*partner\b|#ad\b|#sponsored\b|\bpaid partnership\b|"
    r"\b(youtube|spotify|apple music|tiktok|instagram|snapchat)\s+(recap|wrapped|rewind|year in review)\b|"
    r"\b(vlog|reacts? to|reacting to|reaction|giveaway|q&a|livestream|live stream|channel update|subscriber special)\b", re.I)


def makeable(b: dict) -> bool:
    """A breakout the engine can turn into a video with real proof on screen (judged on its title)."""
    return not NOT_MAKEABLE.search(str(b.get("title") or ""))
