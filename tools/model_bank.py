"""December bank (owner 2026-12-04): the model channels' most-watched recent videos with their transcripts, free
(yt-dlp with our cookies), for scripts written by hand in chat. Writes bank/list.json and bank/<id>.txt."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

LONG = ["@Crayon_Capital", "@outskillai", "@nateherk", "@matt-j-penny"]
SHORT = ["@afterhourtheories", "@outskillai", "@nateherk", "@mreflow", "@aiadvantage", "@futurepedia_io", "@matt-j-penny"]
OUT = Path("bank")
OUT.mkdir(exist_ok=True)
COOK = []
if os.environ.get("YT_COOKIES"):
    Path("cookies.txt").write_text(os.environ["YT_COOKIES"])
    COOK = ["--cookies", "cookies.txt"]


def listing(handle: str, tab: str, n: int) -> list[dict]:
    r = subprocess.run(["yt-dlp", *COOK, "--flat-playlist", "-J", "--playlist-end", str(n),
                        f"https://www.youtube.com/{handle}/{tab}"], capture_output=True, text=True, timeout=300)
    try:
        data = json.loads(r.stdout)
    except ValueError:
        print("list failed", handle, tab, r.stderr[-300:])
        return []
    return [{"id": e.get("id"), "title": e.get("title"), "views": e.get("view_count") or 0,
             "duration": e.get("duration"), "channel": handle, "kind": "long" if tab == "videos" else "short"}
            for e in data.get("entries") or [] if e.get("id")]


def transcript(vid: str) -> str:
    """Studio's own Worker reads the captions (free); yt-dlp only when that fails."""
    try:
        from golide_engine.studio_bridge import StudioBridge
        t = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com")).transcript(vid)
        if t:
            return re.sub(r"\s+", " ", t).strip()
    except Exception as exc:  # noqa: BLE001
        print("studio transcript failed", vid, exc)
    return _ytdlp(vid)


def _ytdlp(vid: str) -> str:
    r = subprocess.run(["yt-dlp", *COOK, "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "en.*,en",
                        "--sub-format", "json3", "-o", f"bank/{vid}.%(ext)s", f"https://www.youtube.com/watch?v={vid}"],
                       capture_output=True, text=True, timeout=300)
    if r.returncode:
        print("subs failed", vid, r.stderr[-400:])
    for f in sorted(OUT.glob(f"{vid}*.json3")):
        try:
            ev = json.loads(f.read_text()).get("events") or []
        except ValueError:
            continue
        words = "".join(s.get("utf8", "") for e in ev for s in e.get("segs") or [])
        f.unlink()
        return re.sub(r"\s+", " ", words).strip()
    return ""


def main() -> None:
    if sys.argv[1] == "ids":                     # transcripts for the chosen videos only
        items = []
        for vid in sys.argv[2].split(","):
            t = transcript(vid.strip())
            print(vid, len(t.split()))
            if t:
                (OUT / f"{vid.strip()}.txt").write_text(f"https://youtu.be/{vid.strip()}\n\n{t}\n")
        return
    n_long, n_short = int(sys.argv[1]), int(sys.argv[2])
    items = []
    for h in LONG:
        items += sorted(listing(h, "videos", 40), key=lambda x: -x["views"])[:n_long]
    for h in SHORT:
        items += sorted(listing(h, "shorts", 40), key=lambda x: -x["views"])[:n_short]
    for it in items:
        t = transcript(it["id"])
        it["words"] = len(t.split())
        if t:
            (OUT / f"{it['id']}.txt").write_text(f"{it['title']}\nhttps://youtu.be/{it['id']}\n\n{t}\n")
        print(it["channel"], it["kind"], it["views"], it["words"], it["title"])
    (OUT / "list.json").write_text(json.dumps(items, indent=1))


if __name__ == "__main__":
    main()
