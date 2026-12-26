"""The real person (owner 2026-12-25, on a video about a famous creator with only a drawing of him: "he is famous and known and his
channel is public, why is he missing and his page missing with the real thing? We need real stuff there too").

A video about a real person shows him: his own public channel's page, his picture from it, and stills of his own best-known videos,
as commentary, with the source named on screen. YouTube's own API finds the channel (free); a person without one keeps the Wikipedia
picture (`source_capture.subject_pictures`). The storyboard gets them as pages of its own, and `place` makes sure they are used where
he is named, whatever it chose.
"""
from __future__ import annotations

import io
import json
import re
import urllib.request
from pathlib import Path
from typing import Any, Callable

FANS = 10_000          # a channel with his name and fewer subscribers may be anybody
STILLS = 2
WHO = ("Which REAL, publicly known people is this video about or named in it? Only people the title or the script names by their own "
       "name (never a company, a product, a character, an animal). For each: `name` as written, and `main` true only for the one the "
       "video is mainly about. An empty list when there is none.")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["people"], "properties": {"people": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["name", "main"],
                               "properties": {"name": {"type": "string"}, "main": {"type": "boolean"}}}}}}
SAME = ("A video's script names a person. Below is a public page or channel found by that name. Is it the SAME person as in the script? "
        "`same` is true only when the page itself fits who the script says he or she is (work, company, story). Another person with "
        "the same name, or a page that does not say enough: false.")
SAME_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["same", "why"],
               "properties": {"same": {"type": "boolean"}, "why": {"type": "string"}}}
# a line of these is about the person even when it only says "he"
ABOUT = re.compile(r"\b(follow|follows|followers|subscribers?|channel|fans|famous|known|videos?|creator|youtuber)\b", re.I)
KEEP = {"prompt", "command", "keys", "stat", "quote", "logos", "walkthrough", "steps", "chapter", "follow", "photo", "source"}


def _key(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", str(text).lower()) if len(w) > 2]


def _stem(words: list[str]) -> set[str]:
    return {w.rstrip("s") for w in words if len(w) > 3}


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 GOLIDE"}), timeout=30) as r:
        return r.read()


def channel_of(youtube: Any, name: str) -> dict[str, Any] | None:
    """His own channel: every word of his name in its title, the most followed of those, and really followed."""
    got = youtube.search().list(part="snippet", q=name, type="channel", maxResults=10).execute().get("items") or []
    ids = [x["snippet"]["channelId"] for x in got if set(_key(name)) <= set(_key(x["snippet"]["title"]))]
    if not ids:
        return None
    full = youtube.channels().list(part="snippet,statistics", id=",".join(ids)).execute().get("items") or []
    full = [c for c in full if int((c.get("statistics") or {}).get("subscriberCount") or 0) >= FANS]
    return max(full, key=lambda c: int(c["statistics"]["subscriberCount"]), default=None)


def _save(data: bytes, path: Path) -> bool:
    from PIL import Image
    with Image.open(io.BytesIO(data)) as im:
        if min(im.size) < 300:
            return False
        im.convert("RGB").save(path)
    return True


def _still(video: str, path: Path, get: Callable[[str], bytes]) -> bool:
    for size in ("maxresdefault", "sddefault"):
        try:
            if _save(get(f"https://i.ytimg.com/vi/{video}/{size}.jpg"), path):
                return True
        except Exception:  # noqa: BLE001 - not every video has every size
            continue
    return False


def _wikipedia(name: str, n: int, main: bool, folder: Path) -> list[dict[str, Any]]:
    from .source_capture import subject_pictures
    got = next((p for p in subject_pictures([name], folder, 900 + n) if p.get("ok") and p.get("photo")), None)
    slug = re.sub(r"[^a-z0-9]", "", str((got or {}).get("url") or "").rsplit("/", 1)[-1].lower())
    if not got or not all(w in slug for w in _key(name)):          # the first page found may be somebody else's
        return []
    return [{**got, "person": name, "main": main, "kind": "face"}]


def _news(name: str, main: bool, pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The picture of a news page whose own title names him (search order: official, Wikipedia, then the news)."""
    for p in pages:
        if p.get("ok") and p.get("photo") and not p.get("picture_only") and set(_key(name)) <= set(_key(f"{p.get('lead') or ''} {p.get('title') or ''} {p.get('headline') or ''}")):
            return [{**{k: p[k] for k in ("url", "title", "photo")}, "photos": [p["photo"]], "claims": [], "ok": True, "picture_only": True,
                     "subject": name, "person": name, "main": main, "kind": "face"}]
    return []


def strangers(sources: list[dict[str, Any]], asked: list[dict[str, Any]], found: list[dict[str, Any]]) -> int:
    """A picture the page capture found by his bare name is only kept when he was confirmed: otherwise it is a namesake's."""
    sure = {str(f["person"]).lower() for f in found if "wikipedia.org" in str(f.get("url"))}
    gone = 0
    for s in sources:
        if s.get("ok") and s.get("picture_only") and any(_key(s.get("subject") or "") == _key(a["name"]) and str(a["name"]).lower() not in sure for a in asked):
            s.update(ok=False, error="a person with the same name, not confirmed")
            gone += 1
    return gone


def find(people: list[dict[str, Any]], youtube: Any, folder: Path, get: Callable[[str], bytes] = _get,
         same: Callable[[str, str], bool] | None = None, pages: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The pictures and the channel page of each person: entries as the storyboard's other pages. The page itself is captured
    after this by the engine's own capture (`capture`: his channel's address)."""
    folder.mkdir(parents=True, exist_ok=True)
    out: list[dict[str, Any]] = []
    for n, person in enumerate(people[:3], 1):
        name = str(person["name"]).strip()
        channel = channel_of(youtube, name)
        if channel and same and not same(name, f"YouTube channel \"{channel['snippet'].get('title')}\": {str(channel['snippet'].get('description') or '')[:900]}"):
            channel = None
        if not channel:
            wiki = _wikipedia(name, n, bool(person.get("main")), folder)      # a founder, a president: no channel of his own
            if wiki and same:
                slug = wiki[0]["url"].rsplit("/", 1)[-1]
                try:
                    about = str(json.loads(get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}")).get("extract") or "")
                except Exception:  # noqa: BLE001 - a page that cannot be read confirms nobody
                    about = ""
                if not about or not same(name, f"Wikipedia, {slug}: {about[:900]}"):
                    wiki = []
            out += wiki or _news(name, bool(person.get("main")), pages or [])
            print(json.dumps({"status": "person_without_channel", "name": name, "picture": bool(out and out[-1]["person"] == name)}))
            continue
        who = channel["snippet"]
        url = "https://www.youtube.com/" + (who.get("customUrl") or "channel/" + channel["id"])
        base = {"person": name, "main": bool(person.get("main")), "subject": name, "url": url, "claims": [], "ok": True, "picture_only": True}
        thumbs = who.get("thumbnails") or {}
        face = (thumbs.get("high") or thumbs.get("medium") or {}).get("url")
        if face and _save(get(re.sub(r"=s\d+-", "=s1080-", face)), folder / f"person{n}-face.png"):
            out.append({**base, "kind": "face", "title": f"{name} (picture)", "photo": f"person{n}-face.png", "photos": [f"person{n}-face.png"]})
        top = youtube.search().list(part="snippet", channelId=channel["id"], type="video", order="viewCount", maxResults=8).execute().get("items") or []
        kept = 0
        for v in top:
            file = f"person{n}-still{kept + 1}.png"
            if kept < (STILLS if person.get("main") else 0) and _still(v["id"]["videoId"], folder / file, get):
                kept += 1
                out.append({**base, "kind": "still", "title": v["snippet"]["title"], "photo": file, "photos": [file],
                            "watch": f"https://www.youtube.com/watch?v={v['id']['videoId']}"})
        rest = [{"id": v["id"]["videoId"], "title": v["snippet"]["title"]} for v in top[kept:]]        # more of his videos, for the scenes (pictures.py)
        if out and out[-1]["person"] == name:
            out[-1]["videos"] = rest
        out.append({**base, "kind": "page", "title": f"{name} on YouTube", "picture_only": False, "ok": False, "product": name})
        print(json.dumps({"status": "person_found", "name": name, "channel": url, "stills": kept}))
    return out


def capture_pages(entries: list[dict[str, Any]], folder: Path) -> None:
    """His channel's page, filmed like every other real page. One that will not open is left out: his pictures stay."""
    import tempfile
    from .source_capture import capture
    for e in entries:
        if e["kind"] != "page":
            continue
        with tempfile.TemporaryDirectory() as t:
            made = capture({"claims": []}, Path(t), leads=[{"url": e["url"], "title": e["title"], "claims": [], "product": e["person"]}])
            page = next((p for p in made if p.get("ok") and p.get("top")), None)
            if not page:
                print(json.dumps({"status": "person_page_not_captured", "url": e["url"], "why": str(made)[:300]}))
                continue
            tag = Path(next(x["photo"] for x in entries if x.get("photo") and x["person"] == e["person"])).stem.split("-")[0] \
                if any(x.get("photo") and x["person"] == e["person"] for x in entries) else "person"
            for key in ("top", "full"):
                (folder / f"{tag}-{key}page.png").write_bytes((Path(t) / page[key]).read_bytes())
            e.update({k: page[k] for k in ("full_height", "scale", "highlights", "headline", "blocks", "controls") if k in page},
                     ok=True, top=f"{tag}-toppage.png", full=f"{tag}-fullpage.png", photo=None, photos=[])


def _said(lines: list[Any], row: dict[str, Any]) -> str:
    return " ".join(str(lines[i].text) for i in range(max(0, int(row.get("first_line", 0))), min(len(lines), int(row.get("last_line", -1)) + 1)))


def place(raw: dict[str, Any], lines: list[Any], sources: list[dict[str, Any]], notes: list[str]) -> int:
    """Every person's real pictures on the lines that are about him: his videos where a line says what they show, his face where his
    name is first said, his page on the next line about him. A row that teaches (a prompt, a command, a number) keeps its block."""
    rows, done = raw.get("scenes") or [], 0

    def give(i: int, src: int, kind: str) -> None:
        nonlocal done
        rows[i].update(type=kind, source=src, phrase=None, shots=[], items=[], callout=None, callout_sub=None, _person=True)
        done += 1
        notes.append(f"row {i}: {sources[src]['person']}, the real one ({sources[src]['kind']})")

    for name in dict.fromkeys(str(s["person"]) for s in sources if s.get("person") and s.get("ok")):
        mine = {i: s for i, s in enumerate(sources) if s.get("person") == name and s.get("ok")}
        for r in rows:                                        # a round of repairs wrote the rows again: start clean
            if r.get("_person") and r.get("source") in mine:
                r["_person"] = "old"
        free = lambda i: rows[i].get("_person") != True and (rows[i].get("_person") == "old" or rows[i].get("type") not in KEEP)  # noqa: E712
        key, main = set(_key(name)), any(s.get("main") for s in mine.values())
        named = next((i for i, r in enumerate(rows) if key <= set(_key(_said(lines, r)))), None)
        if named is None:
            named = next((i for i, r in enumerate(rows) if key & set(_key(_said(lines, r)))), None)
        if named is None:
            continue
        face = next((i for i, s in mine.items() if s["kind"] == "face"), None)
        page = next((i for i, s in mine.items() if s["kind"] == "page"), None)
        if face is not None and free(named):
            give(named, face, "photo")
        if page is not None:
            after = [i for i in range(named, min(len(rows), named + 6)) if free(i) and ABOUT.search(_said(lines, rows[i]))]
            if after:
                give(after[0], page, "source")
        if main:
            for src, s in mine.items():
                if s["kind"] != "still":
                    continue
                words = _stem([w for w in _key(s["title"]) if w not in key])
                hit = next((i for i, r in enumerate(rows) if free(i) and words & _stem(_key(_said(lines, r)))
                            and not (i and rows[i - 1].get("_person") is True and rows[i - 1].get("type") == "photo")), None)
                if hit is not None:
                    give(hit, src, "photo")
    return done
