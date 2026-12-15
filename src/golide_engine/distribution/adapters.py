"""Posting to the platforms that have a plain API key (no Studio login). Each takes a Post and returns the url/id.
X, Instagram, Facebook and LinkedIn go through the Studio logins (providers/social_factory.py) instead."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class Post:
    platform: str
    text: str                                   # the post (first post of a thread)
    replies: list[str] = field(default_factory=list)   # the rest of a thread
    title: str = ""
    link: str = ""
    image_url: str | None = None               # a card made in code (signed R2 url)


def _req(url: str, data: dict | bytes | None = None, headers: dict | None = None, method: str | None = None,
         form: bool = False) -> dict:
    body = None
    h = dict(headers or {})
    if isinstance(data, dict):
        if form:
            body = urllib.parse.urlencode(data, doseq=True).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            body = json.dumps(data).encode()
            h.setdefault("Content-Type", "application/json")
    elif isinstance(data, bytes):
        body = data
    r = urllib.request.Request(url, data=body, headers=h, method=method or ("POST" if body is not None else "GET"))
    with urllib.request.urlopen(r, timeout=60) as resp:
        raw = resp.read()
    return json.loads(raw or b"{}")


class MissingKeys(Exception):
    """A platform's keys are not set yet."""


NEEDS = {"bluesky": ("BLUESKY_HANDLE", "BLUESKY_APP_PASSWORD"), "threads": ("THREADS_ACCESS_TOKEN", "THREADS_USER_ID"),
         "telegram": ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"), "discord": ("DISCORD_WEBHOOK_URL",),
         "mastodon": ("MASTODON_BASE_URL", "MASTODON_ACCESS_TOKEN"), "whop": ("WHOP_API_KEY", "WHOP_FORUM_EXPERIENCE_ID"),
         "tiktok": ("UPLOAD_POST_API_KEY", "UPLOAD_POST_USER"), "pinterest": ("PINTEREST_ACCESS_TOKEN", "PINTEREST_BOARD_ID")}


def missing(platform: str) -> list[str]:
    return [n for n in NEEDS.get(platform, ()) if not os.getenv(n, "").strip()]


def need(*names: str) -> dict[str, str]:
    got = {n: os.getenv(n, "").strip() for n in names}
    lack = [n for n, v in got.items() if not v]
    if lack:
        raise MissingKeys("missing " + ", ".join(lack))
    return got


# ---- Bluesky (AT Protocol, app password) ----------------------------------------------------------------------------
def bluesky(p: Post) -> str:
    k = need("BLUESKY_HANDLE", "BLUESKY_APP_PASSWORD")
    s = _req("https://bsky.social/xrpc/com.atproto.server.createSession",
             {"identifier": k["BLUESKY_HANDLE"], "password": k["BLUESKY_APP_PASSWORD"]})
    auth = {"Authorization": f"Bearer {s['accessJwt']}"}
    root = parent = None
    first = None
    for text in [p.text, *p.replies]:
        record = {"$type": "app.bsky.feed.post", "text": text[:300],
                  "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "facets": _facets(text)}
        if p.link and text is p.text and p.link in text:
            record["embed"] = {"$type": "app.bsky.embed.external",
                               "external": {"uri": p.link, "title": p.title or p.link, "description": ""}}
        if parent:
            record["reply"] = {"root": root, "parent": parent}
        out = _req("https://bsky.social/xrpc/com.atproto.repo.createRecord",
                   {"repo": s["did"], "collection": "app.bsky.feed.post", "record": record}, auth)
        ref = {"uri": out["uri"], "cid": out["cid"]}
        root = root or ref
        parent = ref
        first = first or out["uri"]
    return first


def _facets(text: str) -> list[dict]:
    """Links and hashtags made clickable (byte offsets, as Bluesky needs)."""
    import re
    out, b = [], text.encode()
    for m in re.finditer(rb"https?://[^\s]+", b):
        out.append({"index": {"byteStart": m.start(), "byteEnd": m.end()},
                    "features": [{"$type": "app.bsky.richtext.facet#link", "uri": m.group().decode()}]})
    for m in re.finditer(rb"(?<![\w#])#([A-Za-z][\w]{1,60})", b):
        out.append({"index": {"byteStart": m.start(), "byteEnd": m.end()},
                    "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": m.group(1).decode()}]})
    return out


# ---- Threads (Meta) -------------------------------------------------------------------------------------------------
def threads(p: Post) -> str:
    k = need("THREADS_ACCESS_TOKEN", "THREADS_USER_ID")
    base = f"https://graph.threads.net/v1.0/{k['THREADS_USER_ID']}"
    first = parent = None
    import time
    for text in [p.text, *p.replies]:
        params = {"media_type": "TEXT", "text": text[:500], "access_token": k["THREADS_ACCESS_TOKEN"]}
        if parent:
            params["reply_to_id"] = parent
        c = _req(f"{base}/threads", params, form=True)
        time.sleep(5)
        out = _req(f"{base}/threads_publish", {"creation_id": c["id"], "access_token": k["THREADS_ACCESS_TOKEN"]}, form=True)
        parent = out["id"]
        first = first or out["id"]
    return first


# ---- Telegram channel ------------------------------------------------------------------------------------------------
def telegram(p: Post) -> str:
    k = need("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    text = "\n\n".join([p.text, *p.replies])
    if p.image_url:
        out = _req(f"https://api.telegram.org/bot{k['TELEGRAM_BOT_TOKEN']}/sendPhoto",
                   {"chat_id": k["TELEGRAM_CHAT_ID"], "photo": p.image_url, "caption": text[:1024]})
    else:
        out = _req(f"https://api.telegram.org/bot{k['TELEGRAM_BOT_TOKEN']}/sendMessage",
                   {"chat_id": k["TELEGRAM_CHAT_ID"], "text": text[:4096]})
    return str(out.get("result", {}).get("message_id", ""))


# ---- Discord (webhook) ------------------------------------------------------------------------------------------------
def discord(p: Post) -> str:
    k = need("DISCORD_WEBHOOK_URL")
    payload = {"content": "\n\n".join([p.text, *p.replies])[:2000]}
    if p.image_url:
        payload["embeds"] = [{"image": {"url": p.image_url}}]
    out = _req(k["DISCORD_WEBHOOK_URL"] + "?wait=true", payload)
    return str(out.get("id", ""))


# ---- Mastodon --------------------------------------------------------------------------------------------------------
def mastodon(p: Post) -> str:
    k = need("MASTODON_BASE_URL", "MASTODON_ACCESS_TOKEN")
    auth = {"Authorization": f"Bearer {k['MASTODON_ACCESS_TOKEN']}"}
    first = parent = None
    for text in [p.text, *p.replies]:
        data = {"status": text[:500]}
        if parent:
            data["in_reply_to_id"] = parent
        out = _req(k["MASTODON_BASE_URL"].rstrip("/") + "/api/v1/statuses", data, auth)
        parent = out["id"]
        first = first or out.get("url") or out["id"]
    return first


# ---- Whop forum ------------------------------------------------------------------------------------------------------
def whop(p: Post) -> str:
    k = need("WHOP_API_KEY", "WHOP_FORUM_EXPERIENCE_ID")
    out = _req("https://api.whop.com/api/v1/forum_posts",
               {"experience_id": k["WHOP_FORUM_EXPERIENCE_ID"], "title": p.title or None,
                "content": "\n\n".join([p.text, *p.replies])},
               {"Authorization": f"Bearer {k['WHOP_API_KEY']}"})
    return str(out.get("id", ""))


# ---- TikTok (through Upload-Post, an audited TikTok app) ------------------------------------------------------------
def tiktok(p: Post) -> str:
    k = need("UPLOAD_POST_API_KEY", "UPLOAD_POST_USER")
    if not p.image_url:
        raise ValueError("a TikTok post needs its card")
    out = _req("https://api.upload-post.com/api/upload_photos",
               {"user": k["UPLOAD_POST_USER"], "platform[]": ["tiktok"], "photos[]": [p.image_url],
                "title": (p.title or p.text)[:90], "description": p.text[:2000]},
               {"Authorization": f"Apikey {k['UPLOAD_POST_API_KEY']}"}, form=True)
    return str(out.get("request_id") or out.get("id") or "")


# ---- Pinterest -------------------------------------------------------------------------------------------------------
def pinterest(p: Post) -> str:
    k = need("PINTEREST_ACCESS_TOKEN", "PINTEREST_BOARD_ID")
    if not p.image_url:
        raise ValueError("a Pin needs its card")
    out = _req("https://api.pinterest.com/v5/pins",
               {"board_id": k["PINTEREST_BOARD_ID"], "title": (p.title or p.text)[:100], "description": p.text[:500],
                "link": p.link or None, "media_source": {"source_type": "image_url", "url": p.image_url}},
               {"Authorization": f"Bearer {k['PINTEREST_ACCESS_TOKEN']}"})
    return str(out.get("id", ""))


KEYED = {"bluesky": bluesky, "threads": threads, "telegram": telegram, "discord": discord, "mastodon": mastodon,
         "whop": whop, "tiktok": tiktok, "pinterest": pinterest}
