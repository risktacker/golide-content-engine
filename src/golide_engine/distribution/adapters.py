"""Posting to the platforms that have a plain API key (no Studio login). Each takes a Post and returns the url/id.
X, Instagram, Facebook and LinkedIn go through the Studio logins (providers/social_factory.py) instead."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.error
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
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:   # the platform's own reason, not just "400 Bad Request" (tokens never echoed)
        detail = e.read()[:400].decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {e.code}: {detail}") from None
    return json.loads(raw or b"{}")


class MissingKeys(Exception):
    """A platform's keys are not set yet."""


NEEDS = {"bluesky": ("BLUESKY_HANDLE", "BLUESKY_APP_PASSWORD"), "threads": ("THREADS_ACCESS_TOKEN", "THREADS_USER_ID"),
         "telegram": ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"), "discord": ("DISCORD_WEBHOOK_URL",),
         "mastodon": ("MASTODON_BASE_URL", "MASTODON_ACCESS_TOKEN"), "whop": ("WHOP_API_KEY", "WHOP_FORUM_EXPERIENCE_ID"),
         "tiktok": ("BUFFER_API_KEY",), "pinterest": ("PINTEREST_ACCESS_TOKEN", "PINTEREST_BOARD_ID")}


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
        if text is p.text and p.image_url and ".mp4" not in p.image_url.split("?")[0]:
            # the post's design as the picture (owner 2026-12-17); the link stays a link in the text (facets)
            with urllib.request.urlopen(p.image_url, timeout=60) as r:
                png = r.read()
            blob = _req("https://bsky.social/xrpc/com.atproto.repo.uploadBlob", png,
                        {**auth, "Content-Type": "image/png"})["blob"]
            record["embed"] = {"$type": "app.bsky.embed.images",
                               "images": [{"image": blob, "alt": p.title or text[:100],
                                           "aspectRatio": {"width": 1080, "height": 1350}}]}
        elif p.link and text is p.text and p.link in text:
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
    """Threads' two steps: make a container, wait until Threads has processed it (FINISHED), then publish. Publishing
    too early is Threads' common "400 Bad Request" (2026-12-16). Text is cut to 500 characters at a word, at most 5
    links (Threads' limits). The first post is the result; a reply that fails does not undo it or post it twice."""
    import re
    import time
    k = need("THREADS_ACCESS_TOKEN", "THREADS_USER_ID")
    tok = k["THREADS_ACCESS_TOKEN"]
    base = f"https://graph.threads.net/v1.0/{k['THREADS_USER_ID']}"

    def fit(text: str) -> str:
        links = re.findall(r"https?://\S+", text)
        for extra in links[5:]:
            text = text.replace(extra, "")
        text = re.sub(r"[ \t]+\n", "\n", text).strip()
        return text if len(text) <= 500 else text[:497].rsplit(" ", 1)[0] + "..."

    def one(text: str, parent: str | None, image: str | None = None) -> str:
        params = {"media_type": "IMAGE" if image else "TEXT", "text": fit(text), "access_token": tok}
        if image:
            params["image_url"] = image
        if parent:
            params["reply_to_id"] = parent
        c = _req(f"{base}/threads", params, form=True)
        for _ in range(12):                      # up to a minute for Threads to process the container
            time.sleep(5)
            st = _req(f"https://graph.threads.net/v1.0/{c['id']}?fields=status,error_message&access_token={tok}")
            if st.get("status") == "FINISHED":
                break
            if st.get("status") in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Threads container {st.get('status')}: {st.get('error_message', '')}")
        return _req(f"{base}/threads_publish", {"creation_id": c["id"], "access_token": tok}, form=True)["id"]

    pic = p.image_url if p.image_url and ".mp4" not in p.image_url.split("?")[0] else None
    first = one(p.text, None, pic)
    parent = first
    for text in p.replies:
        try:
            parent = one(text, parent)
        except Exception as e:  # noqa: BLE001 - the post is out; a missing reply is reported, never re-posted
            print(json.dumps({"platform": "threads", "reply_failed": str(e)[:300]}))
            break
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


# ---- TikTok (through Buffer's free plan, owner 2026-12-23) -----------------------------------------------------------
BUFFER = "https://api.buffer.com"


def _buffer(query: str, variables: dict, auth: dict) -> dict:
    out = _req(BUFFER, {"query": query, "variables": variables}, {**auth, "User-Agent": "golide-content-engine"})
    if out.get("errors"):
        raise RuntimeError("Buffer: " + "; ".join(str(e.get("message", e)) for e in out["errors"])[:300])
    return out["data"]


def _buffer_tiktok(auth: dict) -> tuple[str, str]:
    """(organization, channel) of the TikTok account connected in Buffer."""
    for org in _buffer("query { account { organizations { id } } }", {}, auth)["account"]["organizations"]:
        got = _buffer("query C($i: ChannelsInput!) { channels(input: $i) { id service } }", {"i": {"organizationId": org["id"]}}, auth)
        for c in got["channels"]:
            if str(c["service"]).lower() == "tiktok":
                return org["id"], c["id"]
    raise MissingKeys("no TikTok channel is connected in Buffer")


def _buffer_asset(url: str, video: bool, org: str, auth: dict) -> str:
    """The file on Buffer's own storage (posts take no outside links). A picture is sent as bytes; a video is fetched by
    Buffer from our signed address (up to 1 GB) and waited for."""
    import base64
    import time
    head = {**auth, "User-Agent": "golide-content-engine"}
    if not video:
        data = _picture(url)
        b64 = lambda t: base64.b64encode(t.encode()).decode()  # noqa: E731
        got = _req("https://uploads.buffer.com/uploads", data,
                   {**head, "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
                    "Upload-Length": str(len(data)), "Upload-Metadata": f"filename {b64('golide.jpg')},organizationId {b64(org)}"})
    else:
        got = _req("https://uploads.buffer.com/uploads/url", {"url": url, "metadata": {"filename": "golide.mp4", "organizationId": org}},
                   {**head, "Prefer": "wait=45"})
    for wait in (5, 10, 20, 40, 60, 60, 60, 60):
        if got.get("status", "ready") != "processing":
            break
        time.sleep(wait)
        edges = _buffer("query A($i: AssetsInput!) { assets(input: $i) { edges { node { id status } } } }",
                        {"i": {"organizationId": org, "ids": [got["id"]]}}, auth)["assets"]["edges"]
        got = edges[0]["node"] if edges else got
    if got.get("status", "ready") != "ready":
        raise RuntimeError(f"Buffer could not take the file ({got.get('status')})")
    return got["id"]


def tiktok_post(key: str, text: str, title: str, media_url: str, *, video: bool, draft: bool = False) -> tuple[str, str]:
    """One TikTok post through Buffer: (Buffer's post id, the TikTok link or ""). draft=True leaves it in Buffer's drafts,
    unpublished. Buffer answers before TikTok does, so the post is asked about for up to 3 minutes; TikTok's own reason
    comes back when it refuses."""
    import time
    auth = {"Authorization": f"Bearer {key}"}
    org, channel = _buffer_tiktok(auth)
    asset = _buffer_asset(media_url, video, org, auth)
    want = {"channelId": channel, "text": text[:2000], "schedulingType": "automatic", "mode": "shareNow", "saveToDraft": draft,
            "assets": [{"video" if video else "image": {"id": asset}}]}
    if not video:
        want["metadata"] = {"tiktok": {"title": (title or text)[:90]}}      # TikTok titles photo posts only
    done = _buffer("mutation P($i: CreatePostInput!) { createPost(input: $i) { __typename ... on PostActionSuccess { post { id } } "
                   "... on MutationError { message } } }", {"i": want}, auth)["createPost"]
    if not done.get("post"):
        raise RuntimeError("Buffer: " + str(done.get("message") or done.get("__typename")))
    ref, link = done["post"]["id"], ""
    for _ in range(0 if draft else 12):
        time.sleep(15)
        try:
            row = _buffer("query S($i: PostInput!) { post(input: $i) { status externalLink error { message } } }", {"i": {"id": ref}}, auth)["post"]
        except Exception:  # noqa: BLE001 - the post is made; a failed look must never post it twice
            break
        if row["status"] == "error":
            raise RuntimeError("TikTok refused it: " + str((row.get("error") or {}).get("message", ""))[:250])
        if row["status"] == "sent":
            link = row.get("externalLink") or ""
            break
    return ref, link


def tiktok(p: Post, draft: bool = False) -> str:
    k = need("BUFFER_API_KEY")
    if not p.image_url:
        raise ValueError("a TikTok post needs its picture")
    return tiktok_post(k["BUFFER_API_KEY"], p.text, p.title, p.image_url, video=".mp4" in p.image_url.split("?")[0], draft=draft)[0]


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


# ---- a new video, announced (owner 2026-12-23, distribution/announce.py) ----------------------------------------------
def _picture(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def bluesky_card(p: Post) -> str:
    """The link card: the thumbnail, the title, and one tap opens the video."""
    k = need("BLUESKY_HANDLE", "BLUESKY_APP_PASSWORD")
    s = _req("https://bsky.social/xrpc/com.atproto.server.createSession",
             {"identifier": k["BLUESKY_HANDLE"], "password": k["BLUESKY_APP_PASSWORD"]})
    auth = {"Authorization": f"Bearer {s['accessJwt']}"}
    blob = _req("https://bsky.social/xrpc/com.atproto.repo.uploadBlob", _picture(p.image_url), {**auth, "Content-Type": "image/jpeg"})["blob"]
    text = p.text[:300]
    record = {"$type": "app.bsky.feed.post", "text": text, "facets": _facets(text),
              "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
              "embed": {"$type": "app.bsky.embed.external",
                        "external": {"uri": p.link, "title": p.title, "description": "New video on YouTube", "thumb": blob}}}
    return _req("https://bsky.social/xrpc/com.atproto.repo.createRecord",
                {"repo": s["did"], "collection": "app.bsky.feed.post", "record": record}, auth)["uri"]


def threads_card(p: Post) -> str:
    """A text post with the video as its link attachment: Threads shows the thumbnail card itself."""
    import time
    k = need("THREADS_ACCESS_TOKEN", "THREADS_USER_ID")
    base, tok = f"https://graph.threads.net/v1.0/{k['THREADS_USER_ID']}", k["THREADS_ACCESS_TOKEN"]
    c = _req(f"{base}/threads", {"media_type": "TEXT", "text": p.text[:500], "link_attachment": p.link, "access_token": tok}, form=True)
    for _ in range(12):
        time.sleep(5)
        st = _req(f"https://graph.threads.net/v1.0/{c['id']}?fields=status,error_message&access_token={tok}")
        if st.get("status") == "FINISHED":
            break
        if st.get("status") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Threads container {st.get('status')}: {st.get('error_message', '')}")
    return _req(f"{base}/threads_publish", {"creation_id": c["id"], "access_token": tok}, form=True)["id"]


def telegram_button(p: Post) -> str:
    k = need("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    out = _req(f"https://api.telegram.org/bot{k['TELEGRAM_BOT_TOKEN']}/sendPhoto",
               {"chat_id": k["TELEGRAM_CHAT_ID"], "photo": p.image_url, "caption": p.text[:1024],
                "reply_markup": {"inline_keyboard": [[{"text": "Watch the video", "url": p.link}]]}})
    return str(out.get("result", {}).get("message_id", ""))


def whop_picture(p: Post) -> str:
    """The forum post with the thumbnail written into its text: Whop answers "Attachments are not supported for Account
    API keys" (2026-12-23), so the picture is YouTube's own lasting address in the post's Markdown, linked to the video."""
    k = need("WHOP_API_KEY", "WHOP_FORUM_EXPERIENCE_ID")
    picture = f"[![{p.title}](https://i.ytimg.com/vi/{p.link[-11:]}/maxresdefault.jpg)]({p.link})"
    out = _req("https://api.whop.com/api/v1/forum_posts",
               {"experience_id": k["WHOP_FORUM_EXPERIENCE_ID"], "title": p.title, "content": f"{picture}\n\n{p.text}\n\n{p.link}"},
               {"Authorization": f"Bearer {k['WHOP_API_KEY']}"})
    return str(out.get("id", ""))
