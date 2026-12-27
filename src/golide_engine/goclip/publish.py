"""GoClip posting (owner 2026-12-08): clips he marked go to the accounts he picked.

Instagram and LinkedIn go through the engine's own publishers; YouTube is a plain public Shorts upload on the chosen
channel. Credentials come from Studio per account (Studio's own accounts or the extra GoClip ones)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def _youtube(cred: dict, video: Path, title: str, description: str, tags: list[str] | None = None) -> str:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(token=cred["access_token"], refresh_token=cred.get("refresh_token"),
                        token_uri=cred.get("token_uri"), client_id=cred.get("client_id"),
                        client_secret=cred.get("client_secret"), scopes=cred.get("scopes") or None)
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    snippet = {"title": (title or "Clip")[:100], "description": description[:4900], "categoryId": "22"}
    if tags:
        snippet["tags"] = tags[:15]
    body = {"snippet": snippet,
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}
    request = yt.videos().insert(part="snippet,status", body=body,
                                 media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
    response = None
    while response is None:
        _status, response = request.next_chunk()
    from ..youtube import playlists             # owner 2026-12-27: every clip in "GoClip shorts" (a channel without it: skipped)
    playlists.add(yt, "clip", response["id"])
    return f"https://youtube.com/shorts/{response['id']}"


def _youtube_client(cred: dict, service: str = "youtube", version: str = "v3"):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(token=cred["access_token"], refresh_token=cred.get("refresh_token"),
                        token_uri=cred.get("token_uri"), client_id=cred.get("client_id"),
                        client_secret=cred.get("client_secret"), scopes=cred.get("scopes") or None)
    return build(service, version, credentials=creds, cache_discovery=False)


def credit_published(call) -> int:
    """Brings YouTube clips already published up to their post text: creator credit and the campaign's rules
    (owner 2026-12-09). Keeps each video's title and
    category; replaces the description with the credited post text and puts the creator first in the tags."""
    failed = 0
    for post in call("GET", "/api/engine/goclip/credit/list").get("posts", []):
        video_id = post["url"].rstrip("/").split("/")[-1].split("?")[0]
        try:
            yt = _youtube_client(call("GET", f"/api/engine/goclip/credentials?account={post['account_id']}"))
            items = yt.videos().list(part="snippet", id=video_id).execute().get("items", [])
            if not items:
                raise RuntimeError("video not found on the channel")
            snippet = items[0]["snippet"]
            if (snippet.get("description") or "").strip() == post["description"][:4900].strip():
                print(json.dumps({"goclip_credit": video_id, "status": "already up to date"}), flush=True)
                continue
            body = {"id": video_id, "snippet": {"title": snippet["title"], "categoryId": snippet.get("categoryId", "22"),
                                                "description": post["description"][:4900],
                                                "tags": (post.get("tags") or snippet.get("tags") or [])[:15]}}
            yt.videos().update(part="snippet", body=body).execute()
            print(json.dumps({"goclip_credit": video_id, "status": "updated"}), flush=True)
        except Exception as error:  # noqa: BLE001 - one video never stops the others
            failed += 1
            print(json.dumps({"goclip_credit": video_id, "status": "failed", "error": str(error)[:300]}), flush=True)
    return failed


def add_names(call, rows: list[dict], client=_youtube_client) -> int:
    """Published videos get the name people search (owner 2026-12-24): the title given for each (empty = keep), the name in the
    description and its hashtags, and first in the tags. Nothing else is taken away; the old text is printed before a change."""
    failed, clients = 0, {}
    low = lambda v: "".join(ch for ch in str(v) if ch.isalnum()).casefold()
    for row in rows:
        try:
            if row["account"] not in clients:
                clients[row["account"]] = client(call("GET", f"/api/engine/goclip/credentials?account={row['account']}"))
            yt = clients[row["account"]]
            items = yt.videos().list(part="snippet", id=row["id"]).execute().get("items", [])
            if not items:
                raise RuntimeError("video not found")
            old = items[0]["snippet"]
            new = {k: old[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in old}
            name, text = row["names"][0], str(row.get("description") or old.get("description") or "").strip()
            new["title"] = (row.get("title") or old["title"])[:100]
            words = " ".join(w for w in text.split() if not w.startswith("#"))
            if low(name) not in low(words):
                text = f"{name}: {text}" if text and not text.startswith("#") else f"{name}\n\n{text}".strip()
            tag = "#" + "".join(ch for ch in name if ch.isalnum())
            if tag.casefold() not in text.casefold():
                text = f"{text} {tag}" if text.split()[-1].startswith("#") else f"{text}\n\n{tag}"
            new["description"] = text[:4990]
            tags = list(row["names"]) + [t for t in row.get("tags") or old.get("tags") or [] if low(t) not in {low(n) for n in row["names"]}]
            while sum(len(t) + 3 for t in tags) > 480:
                tags.pop()
            new["tags"] = tags
            if all(new.get(k) == old.get(k) for k in ("title", "description")) and {low(t) for t in tags} == {low(t) for t in old.get("tags") or []}:
                print(json.dumps({"names": row["id"], "status": "already right"}), flush=True)
                continue
            print(json.dumps({"names": row["id"], "old": {k: old.get(k) for k in ("title", "description", "tags")}}), flush=True)
            yt.videos().update(part="snippet", body={"id": row["id"], "snippet": new}).execute()
            print(json.dumps({"names": row["id"], "status": "updated", "title": new["title"]}), flush=True)
        except Exception as error:  # noqa: BLE001 - one video never stops the others
            failed += 1
            print(json.dumps({"names": row["id"], "status": "failed", "error": str(error)[:300]}), flush=True)
    return failed


def read_stats(call, client=_youtube_client, get=None) -> list[dict]:
    """Views, likes, comments and the share watched of posted clips (owner 2026-12-23: GoClip learns from its results).

    Any linked YouTube account can read a public video's views; the share watched comes only from the account that owns
    the video. Instagram's current permission gives likes and comments, not views. One account's trouble never stops the rest."""
    import datetime as dt
    data = call("GET", "/api/engine/goclip/results")
    rows, found = data.get("results", []), {}
    videos = {r["content_id"]: r["id"] for r in rows if r["platform"] == "youtube" and r.get("content_id")}
    clients = []
    for account in [a for a in data.get("accounts", []) if a["platform"] == "youtube"] if videos else []:
        try:
            cred = call("GET", f"/api/engine/goclip/credentials?account={account['id']}")
            clients.append((cred, client(cred)))
        except Exception as error:  # noqa: BLE001
            print(json.dumps({"goclip_stats": account["id"], "error": str(error)[:200]}), flush=True)
    owner, posted = {}, {}
    for _cred, yt in clients:
        try:
            ids = [v for v in videos if videos[v] not in found]
            for at in range(0, len(ids), 50):
                for item in yt.videos().list(part="snippet,statistics", id=",".join(ids[at:at + 50])).execute().get("items", []):
                    s = item.get("statistics", {})
                    found[videos[item["id"]]] = {"id": videos[item["id"]], "views": s.get("viewCount"), "likes": s.get("likeCount"),
                                                 "comments": s.get("commentCount")}
                    owner[item["id"]] = item["snippet"]["channelId"]
                    posted[item["id"]] = item["snippet"]["publishedAt"][:10]
        except Exception as error:  # noqa: BLE001
            print(json.dumps({"goclip_stats": "views", "error": str(error)[:200]}), flush=True)
    today = dt.date.today().isoformat()
    for cred, _yt in clients:
        mine = [v for v, channel in owner.items() if channel == cred.get("channel_id")]
        if not mine:
            continue
        try:
            answer = client(cred, "youtubeAnalytics", "v2").reports().query(
                ids="channel==MINE", startDate=min(posted[v] for v in mine), endDate=today, metrics="averageViewPercentage",
                dimensions="video", filters="video==" + ",".join(mine[:200]), maxResults=200, sort="-averageViewPercentage").execute()
            for video, pct in answer.get("rows") or []:
                found[videos[video]]["kept_pct"] = round(float(pct), 1)
        except Exception as error:  # noqa: BLE001
            print(json.dumps({"goclip_stats": "share watched", "error": str(error)[:200]}), flush=True)
    creds: dict[str, dict] = {}
    for r in rows:
        if r["platform"] != "instagram" or not r.get("content_id") or not r.get("account_id"):
            continue
        try:
            cred = creds.setdefault(r["account_id"], {}) or call("GET", f"/api/engine/goclip/credentials?account={r['account_id']}")
            creds[r["account_id"]] = cred
            got = (get or _instagram_counts)(cred, r["content_id"])
            found[r["id"]] = {"id": r["id"], "likes": got.get("like_count"), "comments": got.get("comments_count")}
        except Exception as error:  # noqa: BLE001
            print(json.dumps({"goclip_stats": r["id"], "error": type(error).__name__}), flush=True)
    out = list(found.values())
    if out:
        call("POST", "/api/engine/goclip/results", {"results": out})
    print(json.dumps({"goclip_stats": "done", "asked": len(rows), "read": len(out)}), flush=True)
    return out


def _instagram_counts(cred: dict, content_id: str) -> dict:
    import urllib.request
    url = f"https://{cred['graph_host']}/{cred['api_version']}/{content_id}?fields=like_count,comments_count"
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {cred['access_token']}"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.loads(answer.read())


def run(work: Path, mode: str = "post") -> None:
    from ..providers.base import PublishRequest
    from ..providers.social_factory import provider_from_studio_credentials
    from ..storage.r2 import r2_store_from_environment
    from ..studio_bridge import StudioBridge

    bridge = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))
    store = r2_store_from_environment()
    if store is None:
        raise RuntimeError("R2 secrets are missing")
    os.environ["GOLIDE_ENABLE_SOCIAL_PUBLISH"] = "1"  # only posts the owner pressed "Post" on reach this
    work.mkdir(parents=True, exist_ok=True)

    def call(method: str, path: str, payload: dict | None = None) -> dict:
        status, body = bridge._request(method, path, payload)
        data = json.loads(body.decode("utf-8") or "{}") if body else {}
        if status >= 400:
            raise RuntimeError(f"Studio {path} answered {status}: {data.get('error', '')}")
        return data

    if mode == "stats":
        read_stats(call)
        return
    if mode == "trials":                  # read only: what Instagram made of the last Reels (trial or on the profile)
        provider = provider_from_studio_credentials("instagram", bridge.social_credentials("instagram"))
        rows = provider.graph.get(f"{provider.instagram_user_id}/media", limit=40,
                                  fields="id,media_product_type,media_type,is_shared_to_feed,timestamp,permalink,caption")
        for r in rows.get("data") or []:
            print(json.dumps({**r, "caption": str(r.get("caption") or "")[:60]}, ensure_ascii=False))
        return
    if mode == "names":
        if add_names(call, json.loads(Path("config/title-updates.json").read_text(encoding="utf-8"))["videos"]):
            sys.exit(1)
        return
    if mode == "credit":
        if credit_published(call):
            sys.exit(1)
        return

    failed = 0
    while True:
        post = call("POST", "/api/engine/goclip/publish/next", {}).get("post")
        if not post:
            break
        pid = post["id"]
        try:
            cred = call("GET", f"/api/engine/goclip/credentials?account={post['account_id']}")
            platform = post["platform"]
            caption = (post.get("caption") or post.get("title") or "").strip()
            if platform == "youtube":
                video = work / f"{pid}.mp4"
                subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(video),
                                store._presign("GET", post["video_key"], 3600)], check=True)
                try:
                    meta = json.loads(post.get("meta") or "{}")
                except ValueError:
                    meta = {}
                url = _youtube(cred, video, meta.get("title") or post.get("title") or caption.split("\n")[0], caption,
                               meta.get("tags") or [])
                video.unlink(missing_ok=True)
                result = {"status": "posted", "url": url}
            else:
                provider = provider_from_studio_credentials(platform, cred)
                media = store._presign("GET", post["video_key"], 3 * 3600)
                trial = "MANUAL" if platform == "instagram" else None      # always (owner 2026-12-26)
                done = provider.publish(PublishRequest(post_id=pid, variant_id=pid, platform=platform,
                                                       body=caption, title=post.get("title") or "", media_ref=media,
                                                       trial=trial))
                result = {"status": "posted", "url": done.url or "", "content_id": done.content_id}
        except Exception as error:  # noqa: BLE001 - one failed account never stops the others
            failed += 1
            result = {"status": "failed", "error": str(error)[:400]}
        print(json.dumps({"goclip_post": pid, **result}), flush=True)
        call("POST", "/api/engine/goclip/publish/report", {"id": pid, **result})
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    run(Path(sys.argv[1] if len(sys.argv) > 1 else "goclip-post"), sys.argv[2] if len(sys.argv) > 2 else "post")
