"""Every new long video is announced everywhere (owner 2026-12-23: "it's only uploaded, we don't announce it anywhere...
now we have something to be proud of, we can't be hiding"): its thumbnail, what it is about, and the link to YouTube.

It looks at the channel itself, so a video is announced however it became public (the schedule, or by hand). Each platform
gets its own form: Facebook and Threads the thumbnail uploaded as a real picture, never a link card (owner 2026-12-30: "embedded links...
it doesn't go far"; Threads has the link in the first reply), Bluesky a link card, Telegram the picture with a button, Whop the picture in the forum; Instagram the picture on the profile (its captions carry no links). This is on top
of the video itself (Instagram trial reel, Facebook video), never instead of it. LinkedIn is not in the list: he chooses
what goes there. Once per platform per video (R2 announce/state.json); a platform that fails is tried 3 times."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from .adapters import MissingKeys, Post

MUSIC = "10"                                   # YouTube's Music category: the music videos are never touched
LONG_SECONDS = 181                             # a Short can be 3 minutes
TRIES = 3

LIMIT = {"instagram": 900, "facebook": 700, "bluesky": 230, "threads": 420, "telegram": 700, "whop": 1200, "tiktok": 900}
VOICE = {
    "instagram": "the caption under the thumbnail: the most surprising thing in the video first, 2-4 short lines on what they will see, then: "
                 "watch the full video on YouTube, link in bio. No URL",
    "facebook": "2-3 short paragraphs: say our new video is out, what happens in it, why it matters to them, then: the full video is on this page and on our YouTube (GOLIDE). No URL",
    "bluesky": "1-2 sentences, max 230 characters: our new video is out and the one thing that makes it worth opening",
    "threads": "2-3 short lines: our new video is out, the surprise in it, a real question people can answer",
    "telegram": "written to people who already follow us: the new video is up, then 3 short lines on what is in it",
    "whop": "written to our members in the forum: we just uploaded, what the video covers, what they will be able to do after it, ask what they think",
    "tiktok": "the caption for the thumbnail: the surprise first, then that the full video is on our YouTube (GOLIDE). No URL",
}


def seconds(duration: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration or "")
    d, h, mi, s = (int(x or 0) for x in m.groups()) if m else (0, 0, 0, 0)
    return d * 86400 + h * 3600 + mi * 60 + s


def new_videos(youtube, now: datetime, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Public long videos of the last days on our channel, oldest first."""
    mine = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    uploads = mine["contentDetails"]["relatedPlaylists"]["uploads"]
    rows = youtube.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=25).execute().get("items", [])
    ids = [r["contentDetails"]["videoId"] for r in rows]
    if not ids:
        return []
    since = max(now - timedelta(hours=int(cfg.get("within_hours", 72))),
                datetime.fromisoformat(cfg.get("since", "2026-12-22T12:00:00+00:00")))
    out = []
    for v in youtube.videos().list(part="snippet,status,contentDetails", id=",".join(ids)).execute().get("items", []):
        sn = v["snippet"]
        at = datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
        if (v["status"].get("privacyStatus") == "public" and at >= since and sn.get("categoryId") != MUSIC
                and seconds(v["contentDetails"].get("duration", "")) >= LONG_SECONDS
                and not sn["title"].upper().startswith("TRIAL")):
            out.append({"id": v["id"], "title": sn["title"], "description": sn.get("description", ""), "at": sn["publishedAt"]})
    return sorted(out, key=lambda v: v["at"])


def thumbnail(video_id: str) -> bytes:
    for name in ("maxresdefault", "sddefault", "hqdefault"):
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{video_id}/{name}.jpg", timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError:
            continue
    raise RuntimeError("the video has no thumbnail yet")


def _figures(text: str) -> set[str]:
    return {f.rstrip(".,") for f in re.findall(r"\d[\d.,]*", text)}


def about(video: dict[str, Any]) -> str:
    """The description without its links, chapters and hashtags."""
    text = re.split(r"\n\s*Chapters\b", video["description"])[0]
    return "\n".join(l for l in text.splitlines() if "http" not in l and not l.startswith("#")).strip()


def write(text_provider, video: dict[str, Any], platforms: list[str]) -> dict[str, dict[str, Any]]:
    """One small call for all platforms: a different text for each, facts only from the video's own title and description."""
    one = {"type": "object", "additionalProperties": False, "required": ["text", "hashtags"],
           "properties": {"text": {"type": "string"}, "hashtags": {"type": "array", "items": {"type": "string"}}}}
    schema = {"type": "object", "additionalProperties": False, "required": platforms, "properties": {p: one for p in platforms}}
    rules = ("You announce GOLIDE's new YouTube video on our own pages. People should know at once that a new video is up, what it is "
             "about and why to open it. Facts and numbers only from the TITLE and ABOUT. Write as 'we' or 'our new video'; never say that "
             "someone here personally tested, tried or built something. Plain, warm words, no hype words, no walls of emojis (1 at most), "
             "no long dashes, no URL in the text (it is added), no hashtags in the text (give 2-3 in hashtags, words only). Each platform gets "
             "its own opening and its own shape: never the same first line twice.\n"
             + "\n".join(f"- {p}: {VOICE[p]} (max {LIMIT[p]} characters)" for p in platforms))
    source, said = f"TITLE: {video['title']}\n\nABOUT:\n{about(video)}", _figures(video["title"] + " " + video["description"])
    note = ""
    for _ in range(3):
        got = text_provider.generate_json(rules, source + note, schema, max_output_tokens=4000, reasoning_effort="low").value or {}
        wrong = [p for p in platforms if not str((got.get(p) or {}).get("text") or "").strip()]
        wrong += [f"{p} (figures nobody said: {', '.join(sorted(x))})" for p in platforms
                  if (x := _figures(str((got.get(p) or {}).get("text") or "")) - said)]
        wrong += [f"{p} (longer than {LIMIT[p]} characters)" for p in platforms if len(str((got.get(p) or {}).get("text") or "")) > LIMIT[p]]
        if not wrong:
            return got
        note = "\n\nYour last answer was refused for: " + "; ".join(wrong) + ". Write all of them again."
    raise RuntimeError("the announcement could not be written: " + "; ".join(wrong))


def post_for(platform: str, video: dict[str, Any], copy: dict[str, Any], picture: str) -> Post:
    link = f"https://youtu.be/{video['id']}"
    words = ["".join(c for c in t if c.isalnum()) for t in copy.get("hashtags") or []]
    tags = " ".join("#" + w for w in dict.fromkeys(words) if w)
    text = re.sub(r"https?://\S+", "", copy["text"]).strip()
    if platform in ("bluesky", "threads"):
        words_ = tags.split()[: 1 if platform == "threads" else 2]          # Threads takes one topic a post
        text = f"{text}\n\n{' '.join(words_)}".strip()
    elif platform == "whop":
        text = f"{text}\n\n**[Watch it on YouTube]({link})**"
    else:
        text = f"{text}\n\n{tags}"
    return Post(platform=platform, text=text.strip(), title=video["title"], link=link, image_url=picture,
                replies=[f"Watch the full video: {link}"] if platform == "threads" else [])


def run(store, youtube, writer, picture_url: Callable[[dict], str], send: dict[str, Callable[[Post], str]],
        cfg: dict[str, Any], ready: Callable[[str], str | None] = lambda name: None, now: datetime | None = None) -> list[dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    state = store.get("announce/state.json", {})
    report = []
    for video in new_videos(youtube, now, cfg):
        mine = state.setdefault(video["id"], {"title": video["title"], "posts": {}})
        due = [p for p in cfg["platforms"] if not (mine["posts"].get(p) or {}).get("ref")
               and (mine["posts"].get(p) or {}).get("tries", 0) < TRIES]
        waiting = {p: ready(p) for p in due}
        report += [{"video": video["id"], "platform": p, "status": "waiting_for_keys", "why": w} for p, w in waiting.items() if w]
        due = [p for p in due if not waiting[p]]
        if not due:
            continue
        lack = [p for p in due if p not in (mine.get("copy") or {})]
        if lack:                               # kept, so a retry never pays for the words again
            mine["copy"] = {**(mine.get("copy") or {}), **write(writer, video, lack)}
            store.put("announce/state.json", state)
        picture = picture_url(video)
        for p in due:
            row = mine["posts"].setdefault(p, {"tries": 0})
            try:
                ref = send[p](post_for(p, video, mine["copy"][p], picture))
                if not ref:
                    raise RuntimeError("the platform gave no post id")
                row.update(ref=ref, at=now.isoformat(), error="")
                report.append({"video": video["id"], "platform": p, "status": "announced", "ref": ref})
            except MissingKeys as e:
                report.append({"video": video["id"], "platform": p, "status": "waiting_for_keys", "why": str(e)})
            except Exception as e:  # noqa: BLE001 - one platform never stops the others
                row.update(tries=row["tries"] + 1, error=str(e)[:300])
                report.append({"video": video["id"], "platform": p, "status": "failed", "why": str(e)[:300]})
            store.put("announce/state.json", state)          # after every post: nothing is ever posted twice
    return report


# ---- how each platform shows it ---------------------------------------------------------------------------------------

def senders(drafts: list[str] | tuple = ()) -> dict[str, Callable[[Post], str]]:
    from . import adapters
    from ..providers.base import PublishRequest
    from ..providers.social_factory import provider_from_studio_credentials
    from ..studio_bridge import StudioBridge
    import os
    bridge = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))

    def studio(name: str, **how) -> Callable[[Post], str]:
        def go(p: Post) -> str:
            provider = provider_from_studio_credentials(name, bridge.social_credentials(name))
            return provider.publish(PublishRequest(post_id=f"announce-{name}", variant_id=f"announce-{name}-{p.link[-11:]}",
                                                   platform=name, body=p.text, title="",
                                                   media_ref=p.image_url if how.get("picture") else None,
                                                   link=p.link if how.get("link") else None)).content_id
        return go
    return {"instagram": studio("instagram", picture=True), "facebook": studio("facebook", picture=True),
            "bluesky": adapters.bluesky_card, "threads": adapters.threads, "telegram": adapters.telegram_button,
            "whop": adapters.whop_picture,
            "tiktok": lambda p: adapters.tiktok(p, draft="tiktok" in drafts)}
