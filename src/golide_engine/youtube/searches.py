"""What people really type into YouTube (owner 2026-12-27: "we are not that big so we need more... with searchable key words").

YouTube's own search box completes a phrase with the searches people make most, best first. It is free, needs no key and costs no quota.
`python -m golide_engine.youtube.searches VIDEO_ID "seed" "seed"` also reads the channel: where its views come from, which searches find it,
and what each recent video got."""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request

BOX = "https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&hl=en&gl=US&q="


def typed(seed: str, timeout: float = 8) -> list[str]:
    """The searches YouTube completes this phrase with, in its own order. Empty when it does not answer."""
    seed = " ".join(str(seed or "").split())[:80]
    if not seed:
        return []
    try:
        ask = urllib.request.Request(BOX + urllib.parse.quote(seed), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(ask, timeout=timeout) as got:  # noqa: S310 - fixed https address
            rows = json.loads(got.read().decode("utf-8", "replace"))[1]
        return [" ".join(str(r).split()) for r in rows if str(r).strip()]
    except Exception as exc:  # noqa: BLE001 - a title is still written without it
        print(json.dumps({"status": "search_box_unavailable", "seed": seed, "error": str(exc)[:120]}))
        return []


def channel_report(video_id: str = "", days: int = 28) -> None:
    from datetime import date, timedelta

    from .auth import services
    youtube, analytics = services()
    end, start = date.today(), date.today() - timedelta(days=days)

    def ask(**kw):
        try:
            return analytics.reports().query(ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(), **kw).execute().get("rows") or []
        except Exception as exc:  # noqa: BLE001
            return [["error", str(exc)[:200]]]
    base = "views,averageViewPercentage"
    print("SOURCES LONG", json.dumps(ask(metrics=base, dimensions="insightTrafficSourceType", filters="creatorContentType==videoOnDemand", sort="-views")))
    print("SOURCES SHORT", json.dumps(ask(metrics=base, dimensions="insightTrafficSourceType", filters="creatorContentType==shorts", sort="-views")))
    print("SEARCHES", json.dumps(ask(metrics="views", dimensions="insightTrafficSourceDetail", filters="insightTrafficSourceType==YT_SEARCH", sort="-views", maxResults=25)))
    if video_id:
        print("THIS VIDEO", json.dumps(ask(metrics=base, dimensions="insightTrafficSourceType", filters=f"video=={video_id}", sort="-views")))
    own = youtube.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [r["contentDetails"]["videoId"] for r in youtube.playlistItems().list(part="contentDetails", playlistId=own, maxResults=50).execute()["items"]]
    watched = {r[0]: r[1:] for r in ask(metrics="views,averageViewPercentage,averageViewDuration", dimensions="video", sort="-views", maxResults=200) if len(r) > 2}
    for v in youtube.videos().list(part="snippet,statistics,contentDetails,status", id=",".join(ids)).execute()["items"]:
        print("VIDEO", v["id"], v["snippet"]["publishedAt"][:10], v["status"]["privacyStatus"], v["contentDetails"]["duration"],
              v["statistics"].get("viewCount"), watched.get(v["id"]), "|", v["snippet"]["title"])


def main() -> None:
    video, *seeds = sys.argv[1:] or [""]
    channel_report(video)
    for seed in seeds:
        print("TYPED", seed, "->", json.dumps(typed(seed)))


if __name__ == "__main__":
    main()
