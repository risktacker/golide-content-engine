"""Real pictures first (owner 2026-12-26, on the wasp video: "it really looked good and had most of what we needed, now imagine more
of real things"; "every product and every company and people have been seen on the net more than 8 times, so why can't 8 be reached").

Before a scene is written the engine collects the story's real pictures by itself: the photos on the pages it opened, the person's
own videos, then a search for every real thing the script names (YouTube's own frames of videos about it, Wikimedia Commons), and
the product's own screens. They travel with the scenes (`scene_writer.make`), each to the lines it shows, at most twice a video.
Nobody is asked and no video waits: the search goes on until there are enough, and says in the log what it found.
"""
from __future__ import annotations

import html
import io
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

NEED = 8               # never fewer than this, when the net has them
MOST = 26
TWICE = 2              # one picture at most twice a video
SEARCHES = 6           # YouTube searches a video (100 units each of the 10,000 a day)
AGENT = {"User-Agent": "GOLIDE-engine/1.0 (https://studio.golidee.com; hello@golidee.com) python-urllib"}
THINGS = ("A video needs REAL pictures of what its script names. List the real things a camera could show: the people by full name, the "
          "products, companies, films, places and events, the most important first, 6 to 10 of them. `name`: the shortest name every "
          "true result has in its title (\"Botez Sisters\", \"OpusClip\"). `query`: what to type in a video search to see THAT thing in this "
          "story and not a namesake (\"Botez Sisters chess stream\"). `also`: one more word of the story that a true result has in its title or "
          "description when the name alone may mean something else, else empty. `kind`: person (also a group of people), product (also an app, a site or a company) or event (also a film, a place, a match, a launch). Never an idea, a feeling or a general object.")
THINGS_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["things"], "properties": {"things": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["name", "query", "also", "kind"],
                               "properties": {**{k: {"type": "string"} for k in ("name", "query", "also")}, "kind": {"type": "string", "enum": ["person", "product", "event"]}}}}}}
MATCH = ("Real pictures of a video's story, numbered, and the video's scenes with the words said in each. For every scene give the numbers "
         "of the pictures that truly show what is said there (the person, product, company, film, place or event the words are about, also when "
         "they only say he, she or it), the best first, at most 3; an empty list for a scene about an idea, an instruction or the "
         "viewer. Spread them: use every good picture, one picture in at most 2 scenes, and the strongest one in the first scene.")
MATCH_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["scenes"], "properties": {"scenes": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "pictures"], "properties": {
        "id": {"type": "string"}, "pictures": {"type": "array", "items": {"type": "integer"}}}}}}}


def _key(text: Any) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(text).lower()))


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=30) as r:
        return r.read()


class Album:
    """The pictures kept so far: big enough, not blank, never the same one twice."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.folder, self.items, self._seen = folder, [], []

    def add(self, data: bytes, shows: str, url: str, kind: str) -> bool:
        from PIL import Image, ImageStat
        if len(self.items) >= MOST:
            return False
        try:
            with Image.open(io.BytesIO(data)) as raw:
                im = raw.convert("RGB")
        except Exception:  # noqa: BLE001 - not a picture
            return False
        if min(im.size) < 340 or max(im.size) / min(im.size) > 3.2:
            return False
        if sum(im.convert("L").resize((64, 64)).histogram()[:9]) > 0.55 * 64 * 64:  # mostly black: a carousel or a player that had not loaded
            return False
        small = im.resize((9, 8)).convert("L")
        if ImageStat.Stat(im.convert("L").resize((64, 64))).stddev[0] < 12:       # blank, or one flat colour
            return False
        px = list(small.tobytes())
        mark = sum(1 << i for i, (a, b) in enumerate((r * 9 + c, r * 9 + c + 1) for r in range(8) for c in range(8)) if px[a] > px[b])
        if any(bin(mark ^ m).count("1") <= 6 for m in self._seen):
            return False
        self._seen.append(mark)
        im.thumbnail((1600, 1600))
        name = f"r{len(self.items) + 1:02d}.jpg"
        im.save(self.folder / name, quality=90)
        self.items.append({"file": name, "shows": re.sub(r"\s+", " ", html.unescape(str(shows))).strip()[:160], "url": url,
                           "source": urllib.parse.urlparse(url).netloc.removeprefix("www."), "kind": kind,
                           "size": list(im.size)})
        return True

    def real(self) -> int:
        return sum(i["kind"] != "screen" for i in self.items)


def _theirs(thing: dict[str, str], snip: dict[str, Any]) -> bool:
    """Whether a video found by name shows the thing itself. A stranger talking about a product is not the product, and somebody
    else's video about a person may show anybody: those must come from their own channel. An event is shown by whoever filmed it."""
    name, title = _key(thing.get("name")), _key(f"{snip.get('title')} {snip.get('channelTitle')}")
    whole = title | _key(snip.get("description"))
    if not _key(thing.get("also") or "") <= whole:
        return False
    if thing.get("kind") == "event":
        return name <= title
    channel = re.sub(r"[^a-z0-9]", "", str(snip.get("channelTitle")).lower())
    if thing.get("kind") == "product":
        return re.sub(r"[^a-z0-9]", "", str(thing.get("name")).lower()) in channel
    return name <= whole and any(len(w) > 4 and w in channel for w in name)


def frame_of(video: str, get: Callable[[str], bytes], nth: int = 2) -> bytes | None:
    """A frame from inside a video (YouTube keeps three), before its cover, which is mostly words."""
    from PIL import Image
    for size in (f"maxres{nth}", f"sd{nth}", "maxresdefault"):
        try:
            data = get(f"https://i.ytimg.com/vi/{video}/{size}.jpg")
            with Image.open(io.BytesIO(data)) as im:
                if min(im.size) < 340:
                    continue
                if size.startswith("sd"):                  # a wide frame in a 4:3 picture: the black bars go
                    w, h = im.size
                    cut = io.BytesIO()
                    im.convert("RGB").crop((0, int(h * 0.125), w, int(h * 0.875))).save(cut, "JPEG", quality=95)
                    return cut.getvalue()
            return data
        except Exception:  # noqa: BLE001 - not every video has every size
            continue
    return None


def commons(name: str, get: Callable[[str], bytes], most: int = 2) -> list[tuple[bytes, str, str]]:
    """Free pictures of the named thing on Wikimedia Commons: its whole name in the file's own title."""
    from .source_capture import NOT_A_PICTURE
    q = urllib.parse.urlencode({"action": "query", "format": "json", "generator": "search", "gsrsearch": f'"{name}"', "gsrnamespace": 6,
                                "gsrlimit": 12, "prop": "imageinfo", "iiprop": "url|mime|size", "iiurlwidth": 1280})
    pages = (json.loads(get(f"https://commons.wikimedia.org/w/api.php?{q}")).get("query") or {}).get("pages") or {}
    out = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        info = (p.get("imageinfo") or [{}])[0]
        title = str(p.get("title") or "").removeprefix("File:")
        if len(out) >= most or info.get("mime") not in ("image/jpeg", "image/png") or int(info.get("width") or 0) < 640:
            continue
        if not _key(name) <= _key(title) or NOT_A_PICTURE.search(title):
            continue
        try:
            out.append((get(info.get("thumburl") or info["url"]), title.rsplit(".", 1)[0], info.get("descriptionurl") or info["url"]))
        except Exception:  # noqa: BLE001 - the next one
            continue
    return out


def collect(sources: list[dict[str, Any]], folder: Path, out: Path, things: Callable[[], list[dict[str, str]]], youtube: Any,
            get: Callable[[str], bytes] = _get) -> list[dict[str, Any]]:
    """The album: what the engine already has, then a search per named thing, then the products' own screens, until it is full enough."""
    album = Album(out)

    def have(s: dict[str, Any], file: Any, shows: str, kind: str) -> None:
        path = folder / Path(str(file)).name
        if file and path.exists():
            album.add(path.read_bytes(), shows, str(s.get("url") or ""), kind)

    good = [s for s in sources if s.get("ok")]
    about = lambda s: s.get("title") or s.get("subject") or s.get("url") or ""   # noqa: E731 (`headline` is a place on the page, not words)
    for s in good:                                                            # the person first, then what was found for a named thing
        if s.get("person") or (s.get("picture_only") and _key(s.get("subject")) <= _key(s.get("url"))):
            for file in (s.get("photos") or [])[:1]:
                have(s, file, f"{s['person']}: {s.get('title')}" if s.get("kind") == "still" else s.get("person") or about(s), "photo")
    for s in good:                                                            # one more of his own videos
        for v in (s.get("videos") or [])[:1]:
            data = frame_of(v["id"], get)
            if data:
                album.add(data, f"{s.get('person')}, in the video: {v['title']}", f"https://www.youtube.com/watch?v={v['id']}", "photo")
    named = things()
    for s in good:                                                            # an article about one of them: its own pictures are the story's
        if not s.get("person") and not s.get("picture_only") and any(_key(t.get("name")) <= _key(about(s)) for t in named if t.get("name")):
            for file in (s.get("photos") or [])[:3]:
                have(s, file, f"a picture in the article: {about(s)}", "photo")
    asked = 0
    for t in named:                                                        # every real thing the script names, always
        name = str(t.get("name") or "").strip()
        if not name:
            continue
        try:
            for data, shows, url in commons(name, get, 1):
                album.add(data, shows, url, "photo")
        except Exception as error:  # noqa: BLE001 - one place that does not answer: the next one
            print(json.dumps({"status": "commons_failed", "name": name, "error": str(error)[:120]}))
        if not youtube or asked >= SEARCHES:
            continue
        asked += 1
        try:
            found = youtube.search().list(part="snippet", q=str(t.get("query") or name), type="video", maxResults=10).execute().get("items") or []
        except Exception as error:  # noqa: BLE001
            print(json.dumps({"status": "video_search_failed", "name": name, "error": str(error)[:160]}))
            continue
        kept = 0
        for v in found:
            snip = v.get("snippet") or {}
            if not (v.get("id") or {}).get("videoId"):                        # YouTube slips a channel in now and then
                continue
            if kept >= (3 if t.get("kind") == "event" else 2) or not _theirs(t, snip):
                continue
            data = frame_of(v["id"]["videoId"], get)
            if data and album.add(data, f"{name}: a frame of the video \"{snip.get('title')}\"", f"https://www.youtube.com/watch?v={v['id']['videoId']}", "photo"):
                kept += 1
    for n in range(4):                                                        # the articles' own pictures: each one's first, more only when needed
        for s in good:
            if (n == 0 or album.real() < NEED) and not s.get("person") and not s.get("picture_only") and len(s.get("photos") or []) > n:
                have(s, s["photos"][n], f"a picture in the article: {about(s)}", "photo")
    for s in good:                                                            # the real pages: the product's own screens
        if s.get("top") and not s.get("picture_only"):
            have(s, s["top"], f"the page {about(s)}", "screen")
    print(json.dumps({"status": "real_pictures", "photos": album.real(), "screens": len(album.items) - album.real(), "searched": asked,
                      "shows": [i["shows"][:70] for i in album.items]}))
    if len(album.items) < NEED:
        print(f"::warning title=Real pictures::{len(album.items)} found, {NEED} wanted")
    return album.items


def deal(items: list[dict[str, Any]], beats: list[dict[str, Any]], ask: Callable[[str], list[dict[str, Any]]]) -> int:
    """Each picture to the scenes it shows: `real` on the beats. At most 3 a scene, one picture at most twice a video."""
    if not items or not beats:
        return 0
    text = "PICTURES\n" + "\n".join(f"{n}. {i['shows']} ({i['kind']}, {i['source']})" for n, i in enumerate(items, 1)) \
        + "\n\nSCENES\n" + "\n".join(f"{b['id']}: {b['said']}" for b in beats)
    by, used = {b["id"]: b for b in beats}, {}
    for row in ask(text):
        beat = by.get(str(row.get("id")))
        if beat is None or beat.get("real"):
            continue
        mine = []
        for n in dict.fromkeys(row.get("pictures") or []):
            if isinstance(n, int) and 1 <= n <= len(items) and used.get(n, 0) < TWICE and len(mine) < 3:
                used[n] = used.get(n, 0) + 1
                i = items[n - 1]
                mine.append({"file": i["file"], "shows": i["shows"], "source": i["source"], "kind": i["kind"], "size": i["size"]})
        if mine:
            beat["real"] = mine
    print(json.dumps({"status": "real_pictures_dealt", "scenes": sum(bool(b.get("real")) for b in beats), "of": len(beats), "pictures": len(used)}))
    return len(used)
