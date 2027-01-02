"""GoClip's edit for customers: what the speaker really says, and when (owner 2026-12-23: "we can't be doing 5 edits... this is users").

One small model call proposes which graphic belongs to which words; this file keeps only what is really said and puts every part on
the moment it is said. What is drawn on those words is `library_edit.py`: the finished shots of remotion/library, by plan. No model
writes code, so an edit costs cents. The older single look (remotion/auto) is gone since 2026-12-27. The owner's own edit is another thing.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LOOKS = ("sky", "paper", "night")
HOOK_FREE = 3.2                      # the hook owns the first seconds
SHOW = {"number": 3.2, "trend": 3.0, "picture": 2.7, "phrase": 2.4, "versus": 4.2, "change": 4.0, "list": 3.5}
SMALL = set("a an the of in on at to for and or but is are was were be it its this that i you we they he she my your so very just like with".split())
NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                      "seventeen eighteen nineteen twenty".split())}
TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}


def bare(text: str) -> str:
    return re.sub(r"[^\w%$]", "", str(text).replace("'s", "").replace("’s", "")).casefold()


def tokens(text: str) -> list[str]:
    return [b for b in (bare(t) for t in re.split(r"[\s/\-]+", str(text))) if b]


def same(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) > 3 and a.rstrip("s") == b.rstrip("s"))


UNITS = set("inch inches hour hours day days year years minute minutes second seconds month months week weeks gigabytes megapixels watts degrees miles feet pounds kilos meters".split())


def find(words: list[dict], phrase: str, after: int = 0) -> tuple[int, int] | None:
    """Where the phrase is said, as (first word, last word). Every word of it must be there, in order, next to each other."""
    want = tokens(phrase)
    said = [(i, t) for i, w in enumerate(words) for t in tokens(w["text"])]
    for k in range(len(said) - len(want) + 1):
        if want and said[k][0] >= after and all(same(t, x) for (_, t), x in zip(said[k:k + len(want)], want)):
            return said[k][0], said[k + len(want) - 1][0]
    return None


def spoken(words: list[dict], text: str) -> bool:
    """Every word that means something was said in the clip."""
    said = {t for w in words for t in tokens(w["text"])}
    ok = lambda t: t in SMALL or t in said or (len(t) > 3 and any(s.startswith(t[:-1]) or t.startswith(s) for s in said if len(s) > 3))
    return bool(tokens(text)) and all(ok(t) for t in tokens(text))


def short(text: str, most: int) -> str:
    t = " ".join(str(text or "").split()).strip(" .,;:")
    return t if len(t) <= most else ""


NOT = re.compile(r"(?i)^(not|no|never|none|nobody|nothing|neither|nor|without|hardly|barely|cannot|\w+n['’]t|(do|does|did|is|are|was|were|have|has|had|ca|wo|could|should|would|ai)nt|if|unless|wish|wouldve)$")
COMPARED = set("than versus vs against unlike compared beats beat".split())      # "a bigger difference in GPU" compares nothing on screen
RISE = re.compile(r"(?i)\b(gr(ow|ew)\w*|ris(e|es|ing|en)|rose|increas\w*|climb\w*|soar\w*|surg\w*|doubl(ed|es|ing)|tripl(ed|es|ing)|skyrocket\w*|(go|goes|going|went|shot|jumped) up|more and more)\b")
DROP = re.compile(r"(?i)\b(f[ae]ll(s|ing|en)?|drop(s|ped|ping)?|declin\w*|decreas\w*|shr[iau]nk\w*|crash(ed|es|ing)|plummet\w*|(go|goes|going|went) down|less and less|fewer and fewer)\b")
NAMING = set("gen generation number no part episode chapter version model series season level step lesson page type class mark line day room route".split())
VAGUE = set("etcetera etc more stuff things thing thingslikethat others other everything anything something so whatever".split())

# what the listener throws in while the other one lists things: never a part of an item (Tiwonge's podcast, 31 Dec 2026: "Tomatoes nice mixes")
LISTENER = set("nice yes yeah yep wow right okay ok interesting mhm mm hmm uh um absolutely exactly amazing lovely".split())

CHANGED = re.compile(r"(?i)\b(went|goes|going|go|came|moved?|moves|switch\w*|chang\w+|turn(s|ed)?|jump\w*|dropp?\w*|grew|grow\w*|rose|fell) (\w+ ){0,4}?(from|to|into)\b"
                     r"|\b(became|becomes?|used to|replaced|no longer|from .{2,40} to)\b")


def sentence(words: list[dict], i: int) -> tuple[int, int]:
    """The first and last word of the sentence this word stands in."""
    ends = lambda k: re.search(r"[.!?]$", words[k]["text"])
    a = next((k + 1 for k in range(i - 1, -1, -1) if ends(k)), 0)
    return a, next((k for k in range(i, len(words)) if ends(k)), len(words) - 1)


def turned(words: list[dict], a: int, z: int) -> bool:
    """The words leave out the "don't" or "if" said before them: alone on screen they would say what the speaker did not
    ("I don't think this first offering is very convincing" became "first offering is very convincing")."""
    start = sentence(words, a)[0]
    return any(NOT.match(words[k]["text"].strip(".,!?;:\"")) for k in range(start, a))


def breaks(words: list[dict], i: int) -> bool:
    """A thought may end after this word: a comma or stop, a breath, a small word next, or the end of the clip."""
    if i + 1 >= len(words) or bare(words[i + 1]["text"]) in LISTENER or re.search(r"[.,!?;:]$", words[i]["text"]) or words[i + 1]["start"] - words[i]["end"] > 0.35:
        return True
    return bare(words[i + 1]["text"]) in SMALL | {"now", "today", "then", "here", "there", "also", "too", "again", "already", "still", "because", "when", "if", "from", "by"}


def item(words: list[dict], text: str, hit: tuple[int, int]) -> str:
    """One thing of a list as it stands on screen: it ends where the thought ends, without the listener's "nice" and without the verb that opens the
    next thing ("cuts the onions, cuts the tomatoes" is Onions and Tomatoes)."""
    a, z = hit
    if [t for w in words[a:z + 1] for t in tokens(w["text"])] != tokens(text):
        return text                                      # placed by one of its words: it is written as it was proposed
    z = next((k for k in range(a, z) if re.search(r"[.,!?;:]$", words[k]["text"]) or bare(words[k + 1]["text"]) in LISTENER), z)
    before = {bare(w["text"]) for w in words[max(0, a - 3):a]} - SMALL
    while z > a and bare(words[z]["text"]) in before | LISTENER | SMALL:
        z -= 1
    return "" if bare(words[a]["text"]) in LISTENER else short(" ".join(w["text"].lstrip("-") for w in words[a:z + 1]), 30)


def a_name(words: list[dict], at: int) -> bool:
    """This figure is part of a name, not an amount: "Gen 6", "OnePlus 15", "number 16"."""
    if at == 0 or at == sentence(words, at)[0]:
        return False
    before = words[at - 1]["text"]
    if re.search(r"[.,!?;:]$", before):
        return False
    return bare(before) in NAMING or (before[:1].isupper() and at - 1 != sentence(words, at - 1)[0] and bare(before) != "i")


def next_name(words: list[dict], after: int, own: str) -> float | None:
    """When the speaker names something else: from there a picture of the first thing would be the wrong picture."""
    inside = True                                        # "Google Nest Hub Max": the rest of the same name
    for i in range(after + 1, len(words)):
        text = words[i]["text"].strip("\"'(")
        name = text[:1].isupper() and bare(text) not in SMALL and not re.match(r"I['’]", text) and i != sentence(words, i)[0]
        if inside and name and not re.search(r"[.,!?;:]$", words[i - 1]["text"]):
            continue
        inside = inside and text[:1].isdigit()
        if name and not any(same(t, o) for t in tokens(text) for o in tokens(own)):
            return words[i]["start"]
    return None


def number_said(words: list[dict], at: int) -> dict | None:
    """The figure said at this word, exactly as said: 349 with its $, 50 with its %, 1.2 with its million."""
    raw = words[at]["text"].strip(".,!?;:\"'()")
    m = re.fullmatch(r"([$€£]?)(\d[\d,]*)(\.\d+)?(%|x|k|K|m|M|b|B|bn|gb|GB|tb|TB|mm|p|hz|Hz)?", raw)
    following = bare(words[at + 1]["text"]) if at + 1 < len(words) else ""
    if m:
        value, prefix, suffix = float(m[2].replace(",", "") + (m[3] or "")), m[1], m[4] or ""
        decimals = len(m[3]) - 1 if m[3] else 0
    elif bare(raw) in NUMBERS or bare(raw) in TENS:
        value, prefix, suffix, decimals = float(NUMBERS.get(bare(raw), TENS.get(bare(raw), 0))), "", "", 0
        if value < 2 or (value < 20 and following not in UNITS | {"percent", "million", "billion", "thousand", "hundred", "dollars", "times"}):
            return None                              # "one of them", "two things": not a figure worth a picture
    else:
        return None
    last = at
    for word, sign in (("percent", "%"), ("million", "M"), ("billion", "B"), ("trillion", "T"), ("thousand", "K"), ("times", "x")):
        if following == word and not suffix:
            suffix, last = sign, at + 1
    after = bare(words[last + 1]["text"]) if last + 1 < len(words) else ""
    if after in {"dollars", "bucks"} and not prefix:
        prefix, last = "$", last + 1
    year = not prefix and not suffix and 1900 <= value <= 2100 and "," not in raw
    return {"value": value, "prefix": prefix, "suffix": suffix, "decimals": decimals, "group": not year and value >= 1000, "last": last, "unit": after in UNITS}


# ------------------------------------------------------------------------------------------------ real logos and photos

def brand_mark(name: str) -> dict | None:
    """The brand's own mark from Simple Icons (CC0), only on an exact name."""
    base = ROOT / "remotion/node_modules/simple-icons"
    try:
        listed = json.loads((base / "data/simple-icons.json").read_text(encoding="utf-8"))
    except OSError:
        return None
    listed = listed if isinstance(listed, list) else listed.get("icons", [])
    want = bare(re.sub(r"(?i)[ ,.]+(inc|corp|ltd|llc)\.?$", "", name))
    for icon in listed:
        if bare(icon["title"]) == want:
            slug = icon.get("slug") or re.sub(r"[^a-z0-9]", "", icon["title"].lower().replace("+", "plus").replace(".", "dot").replace("&", "and"))
            svg = base / "icons" / f"{slug}.svg"
            path = re.search(r'<path d="([^"]+)"', svg.read_text(encoding="utf-8")) if svg.exists() else None
            if path:
                dark = sum(int(icon["hex"][i:i + 2], 16) * k for i, k in ((0, .3), (2, .59), (4, .11))) < 185
                return {"mark": path[1], "ink": "#" + icon["hex"] if dark else "#15171c"}
    return None


def wiki(url: str, **params) -> dict:
    ask = urllib.request.Request(url + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2}),
                                 headers={"User-Agent": "GoClip/1.0 (https://golidee.com; hello@golidee.com)"})
    with urllib.request.urlopen(ask, timeout=20) as answer:
        return json.loads(answer.read())


def free_photo(title: str, said_as: str, folder: Path, k: int) -> dict | None:
    """The lead photo of the Wikipedia page of exactly this thing, only when its licence is free, with its author named."""
    try:
        page = wiki("https://en.wikipedia.org/w/api.php", action="query", titles=title, redirects=1, prop="pageimages|pageprops|description",
                    piprop="name", pilicense="free")["query"]["pages"][0]
        if page.get("missing") or "disambiguation" in page.get("pageprops", {}):
            return None
        if re.search(r"(?i)\b(company|corporation|conglomerate|retailer|business|organi[sz]ation|country|continent|state|city)\b", page.get("description", "")):
            return None                                  # a company's photo is its office tower, a country's a hill: neither shows what he means
        names = [page["pageimage"]] if page.get("pageimage") else []
        item = page.get("pageprops", {}).get("wikibase_item")
        if item:                                         # the picture Wikidata's editors chose for this very thing
            claims = wiki("https://www.wikidata.org/w/api.php", action="wbgetclaims", entity=item, property="P18").get("claims", {}).get("P18", [])
            names += [c["mainsnak"]["datavalue"]["value"] for c in claims if c["mainsnak"].get("datavalue")][:2]
        if not all(any(same(t, x) for x in tokens(page["title"])) for t in tokens(said_as)):
            return None                                  # a page about something else
        info = None
        for name in names:
            one = (wiki("https://commons.wikimedia.org/w/api.php", action="query", titles="File:" + name, prop="imageinfo",
                        iiprop="url|extmetadata|size|mime", iiurlwidth=1000)["query"]["pages"][0].get("imageinfo") or [None])[0]
            if one and one["mime"] == "image/jpeg" and min(one["width"], one["height"]) >= 420 and one["width"] <= 3 * one["height"]:
                info = one                               # a photo; a drawing of a logo or a banner is not
                break
        if info is None:
            print(json.dumps({"photo": title, "none_of": names}), flush=True)
            return None
        meta = info["extmetadata"]
        licence = meta.get("LicenseShortName", {}).get("value", "")
        author = " ".join(re.sub(r"<[^>]+>", " ", meta.get("Artist", {}).get("value", "")).split())[:34]
        got = folder / f"photo{k}.jpg"
        ask = urllib.request.Request(info["thumburl"], headers={"User-Agent": "GoClip/1.0 (https://golidee.com; hello@golidee.com)"})
        with urllib.request.urlopen(ask, timeout=30) as answer:
            got.write_bytes(answer.read())
        return {"src": got.name, "credit": " / ".join(x for x in ("Photo: " + (author or "Wikimedia Commons"), licence) if x)}
    except Exception as error:  # noqa: BLE001 - no photo, no picture block; the clip goes on
        print(json.dumps({"photo": title, "error": str(error)[:120]}), flush=True)
        return None


# ------------------------------------------------------------------------------------------------ from proposals to blocks

def block_from(p: dict, words: list[dict], folder: Path, k: int) -> dict | None:
    """One proposal as a block with times, or None when it says something the speaker does not."""
    kind, where = p.get("type"), find(words, p.get("quote", ""))
    if kind not in SHOW or where is None:
        return None
    a, z = where
    if kind in ("phrase", "trend", "change") and turned(words, a, z):
        return None
    if kind == "trend":                                  # a line that climbs is a claim: he must say that it climbs, and not deny it
        first, last = sentence(words, a)[0], sentence(words, z)[1]
        line = " ".join(w["text"] for w in words[first:last + 1])
        if not (RISE if str(p.get("direction", "")).lower() == "up" else DROP).search(line) or any(NOT.match(w["text"].strip(".,!?;:\"")) for w in words[first:last + 1]):
            return None
    if kind == "change" and not CHANGED.search(" ".join(w["text"] for w in words[max(sentence(words, a)[0], a - 6):z + 1])):
        return None                                      # two thoughts after each other are not a before and an after
    if kind == "versus":                                 # "vs" only where the speaker compares; naming two things is not a contest
        first, last = sentence(words, a)[0], sentence(words, z)[1]
        if not COMPARED & {t for w in words[first:last + 1] for t in tokens(w["text"])}:
            return None
    at = lambda i: round(words[i]["start"], 3)
    label = short(p.get("label", ""), 38)
    label = label if label and spoken(words, label) else ""
    parts = [t for t in (short(t, 30) for t in (p.get("items") or [])) if bare(t) not in VAGUE]

    def placed(least: int, most: int) -> list[dict] | None:
        out, seek = [], sentence(words, a)[0] if kind == "list" else a
        loose = kind == "list"                           # one item that cannot be placed costs that item, not the list
        for n, t in enumerate(parts[:most]):
            if not t or not spoken(words, t):
                if loose:
                    continue
                return None
            hit = find(words, t, seek) or next(((i, i) for i in range(seek, min(len(words), z + 25)) if set(tokens(words[i]["text"])) & (set(tokens(t)) - SMALL)), None)
            if hit is None and not out and kind in ("versus", "change") and find(words[:a], t):
                hit = (a, a - 1)                         # the first side was named before: it stands there from the start
            if hit is None:
                if loose:
                    continue
                return None
            follows = loose and any((find(words, x, hit[1] + 1) or (-1,))[0] == hit[1] + 1 for x in parts[n + 1:n + 2])      # the next thing starts right here
            if loose and not follows and not breaks(words, hit[1]):      # cut in the middle ("insanely good" of "insanely good two-day battery")
                stop = next((k for k in range(hit[1] + 1, min(len(words), hit[1] + 4)) if breaks(words, k)), None)
                longer = short(" ".join(w["text"].lstrip("-") for w in words[hit[0]:stop + 1]), 30) if stop else ""
                if not longer:
                    continue
                t, hit = longer, (hit[0], stop)
            if loose:
                t = item(words, t, hit)
                if out and t:                            # "sharing the smile being good" and "being good to customers": the first one ends where the second begins
                    had, now = out[-1]["text"].split(), tokens(t)
                    cut = next((k for k in range(1, len(had)) if [bare(x) for x in had[k:]] == now[:len(had) - k]), 0)
                    out[-1]["text"] = " ".join(had[:cut]) if cut else out[-1]["text"]
                    if set(tokens(t)) - SMALL <= set(tokens(out[-1]["text"])):
                        t = ""                           # said already
                if not t:
                    seek = hit[1] + 1
                    continue
            out.append({"text": t[0].upper() + t[1:], "at": at(hit[0])})
            seek = hit[1] + 1
        return out if len(out) >= least and len({i["text"].casefold() for i in out}) == len(out) else None

    if kind == "number":
        for i in range(a, z + 1):
            n = number_said(words, i)
            if n:
                last, unit = n.pop("last"), n.pop("unit")
                sign = n["prefix"] or n["suffix"]
                if not sign and a_name(words, i):
                    continue                             # "Gen 6" is a name; a 6 alone on screen says nothing
                if not sign and not unit and n["value"] < 100:
                    continue
                if unit or not label or bare(label) in {bare(words[i]["text"]), ""} or any(ch.isdigit() for ch in label):
                    after = []
                    both = unit and last + 3 < len(words) and bare(words[last + 2]["text"]) == "and" and number_said(words, last + 3)
                    for w in words[last + 1:last + (5 if both else 3 if unit and not words[last + 1]["text"].startswith("-") else 4)]:      # "7 minutes and 46 seconds" is one figure
                        after.append(w["text"])
                        if re.search(r"[.,!?;:]$", w["text"]):
                            break
                    while after and bare(after[-1]) in SMALL:
                        after.pop()                      # "minutes and" ends nowhere
                    label = short(" ".join(after).lstrip("- "), 38) if after and bare(after[0]) not in SMALL else ""
                if not label and not sign:
                    return None                          # a bare figure that says of what nothing
                return {"type": kind, "items": [{"text": "", "at": at(i)}], "label": label, **n}
        return None
    if kind == "list":
        items = placed(2, 4)
        return {"type": kind, "items": items, "label": label} if items else None
    if kind in ("versus", "change"):
        items = placed(2, 2)
        return {"type": kind, "items": items} if items and len(parts) == 2 else None
    if kind == "trend":
        up = str(p.get("direction", "")).lower()
        return {"type": kind, "items": [{"text": "", "at": at(z)}], "label": label, "up": up == "up"} if label and up in ("up", "down") else None
    if kind == "picture":
        name = short(p.get("name", ""), 26)
        hit = find(words, name) if name else None
        if not hit:
            return None
        if not any(ch.isupper() for i in range(hit[0], hit[1] + 1) for ch in words[i]["text"]) or (hit[0] == 0 and hit[1] == 0):
            return None                                  # an ordinary word is not a thing with a picture ("calendar" showed a jewel)
        first = name.split()[0]
        found = brand_mark(name) or free_photo(p.get("wikipedia") or name, name, folder, k) or (brand_mark(first) if first != name else None)
        until = next_name(words, hit[1], name)
        if until is not None and until - words[hit[0]]["start"] < 1.65:
            return None                                  # two names in one breath: Google's mark while he says Amazon is the wrong picture
        return {"type": kind, "items": [{"text": name, "at": at(hit[0])}], **({"until": until} if until else {}), **found} if found else None
    whole = a == 0 or re.search(r"[.,!?;:]$", words[a - 1]["text"]) or re.search(r"[.!?]$", words[z]["text"])
    if not 3 <= z - a + 1 <= 12 or not whole:
        return None                                      # half a sentence on screen says nothing
    from .clip import clean_word
    said = [{"text": clean_word(w["text"].strip(",.;:\"")), "at": round(w["start"], 3)} for w in words[a:z + 1]]
    key = max(range(len(said)), key=lambda i: (tokens(said[i]["text"]) and tokens(said[i]["text"])[0] not in SMALL, len(said[i]["text"])))
    return {"type": kind, "items": said, "key": key}


def own_numbers(words: list[dict]) -> list[dict]:
    """Figures the model missed: money, percent, millions. They always earn a picture."""
    out = []
    for i in range(len(words)):
        n = number_said(words, i)
        if n and (n["prefix"] or n["suffix"]):
            out.append({"type": "number", "quote": words[i]["text"]})
    return out


def loud_words(clip: Path, words: list[dict]) -> list[float]:
    """How hard each word is said, against the speaker's own middle."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    sound = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    level = [float(np.sqrt(np.mean(sound[int(w["start"] * 8000):max(int(w["start"] * 8000) + 400, int(w["end"] * 8000))] ** 2))) if len(sound) > w["start"] * 8000 + 400 else 0.0 for w in words]
    middle = sorted(level)[len(level) // 2] or 1.0
    return [v / middle for v in level]


def captions(words: list[dict], length: float) -> list[dict]:
    from .clip import _caption_size, clean_word
    groups: list[list[dict]] = []
    for w in words:
        g = groups[-1] if groups else None
        if g and len(g) < 3 and w["start"] - g[-1]["end"] < 0.5 and not re.search(r"[.!?,]$", g[-1]["text"]) and sum(len(x["text"]) for x in g) + len(w["text"]) <= 12:
            g.append(w)
        else:
            groups.append([w])
    out = []
    for i, g in enumerate(groups):
        end = min(groups[i + 1][0]["start"] if i + 1 < len(groups) else length, g[-1]["end"] + 0.6)
        text = [clean_word(x["text"]).upper() for x in g]
        out.append({"from": g[0]["start"], "to": round(max(end, g[0]["start"] + 0.05), 3), "size": _caption_size(" ".join(text)),
                    "words": [{"text": t, "at": x["start"]} for t, x in zip(text, g)]})
    return out


def is_wide(clip: Path) -> int:
    """Where a wide picture ends, when the cutter laid one across the frame with its own blur above and below it; else 0."""
    import cv2
    import numpy as np
    cap, hits, seen, edge = cv2.VideoCapture(str(clip)), 0, 0, np.zeros(260)
    for t in (1, 5, 11, 19, 28):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if ok:
            grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            sharp = cv2.Laplacian(grey, cv2.CV_64F)
            rows = np.abs(np.diff(grey[760:1021].astype(np.float32), axis=0))
            edge += np.median(rows, axis=1)                  # the end of the picture is a step across the whole width
            seen += 1
            hits += int(sharp[420:990].std() > 3 * max(0.2, sharp[20:380].std(), sharp[1040:1900].std()))
    cap.release()
    if not seen or hits < 0.6 * seen:
        return 0
    return 760 + int(edge.argmax()) + 1 if edge.max() > 2 * seen else 1008


def face_at_start(clip: Path) -> dict | None:
    """Where a face is while the hook shows, so the hook never covers it."""
    from .clip import face_samples, probe
    info = probe(clip)
    seen = [f for f in face_samples(clip, info, 0.4)[:9] if f]
    if len(seen) < 2:
        return None
    return {"x": round(seen[0][0]), "y": round(sum(f[1] for f in seen) / len(seen)), "h": round(max(f[2] for f in seen))}


def lines_for_model(words: list[dict]) -> str:
    out, line = [], []
    for w in words:
        line.append(w["text"])
        if re.search(r"[.!?]$", w["text"]) or len(line) >= 26:
            out.append(" ".join(line)); line = []
    return "\n".join(out + ([" ".join(line)] if line else []))


def kept_readings(job: str, n: int):
    """The model's own readings of our test clips, saved: the rules above are tried again and again without paying for a reading."""
    saved = ROOT / "tests/fixtures/goclip_readings.json"
    got = json.loads(saved.read_text(encoding="utf-8")).get(f"{job}/{n}") if saved.exists() else None
    turn = iter(got or [])
    return (lambda _text: next(turn, [])) if got else None


def asker(job: str):
    from .clip import patient_bridge
    bridge = patient_bridge()

    def ask(text: str) -> list[dict]:
        code, body = bridge._request("POST", "/api/engine/goclip/plan", {"id": job, "transcript": text})
        if code >= 400:
            raise RuntimeError(f"Studio did not give a plan ({code}): {body[:200]!r}")
        got = json.loads(body)
        if not os.getenv("GOCLIP_TASK_TOKEN"):           # a customer's words never go into our logs
            print(json.dumps({"proposals": got}, ensure_ascii=False), flush=True)
        return got.get("blocks") or []
    return ask


def own_files(told: dict, folder: Path, only: str = "") -> list[dict]:
    """The customer's own pictures, fetched: [{id, name, file}]. only: just this one."""
    from .pro_edit import _store
    out, who = [], str(told.get("owner_id") or "")
    for p in told.get("pictures") or []:
        if re.fullmatch(r"[0-9a-f]{16}", str(p.get("id"))) and only in ("", p["id"]):
            to = folder / f"kit-{p['id']}"
            if subprocess.run(["curl", "-sSfL", "-o", str(to), _store()._presign("GET", f"goclip-kit/{who + '/' if who else ''}p-{p['id']}", 900)]).returncode == 0:
                out.append({"id": p["id"], "name": str(p["name"])[:26], "file": to})
    return out


def make(job: str, n: int, folder: Path, look: str = "") -> None:
    """A customer's clip: its clean copy in, the finished edit beside it, Studio told."""
    from .clip import patient_bridge
    from .pro_edit import FREE_TAG, _store, brand, main as pro
    code, body = patient_bridge()._request("GET", f"/api/engine/goclip/job?id={job}")
    if code >= 400:
        raise RuntimeError(f"Studio did not give the job ({code})")
    began, tag = time.time(), json.loads(body).get("tag")

    def step(*args: str) -> None:
        sys.argv = ["pro_edit", *args]
        pro()

    def free(bare: Path) -> Path:                        # the free plan's small "Made with GoClip", under the captions: it stays whatever style is picked
        return brand(bare, bare.with_name("tagged.mp4"), FREE_TAG, top=60)      # above his card on the shared screen
    if look.startswith("captions:"):                                         # only the captions change: no picture is drawn again
        from .caption_layer import safe_change
        safe_change(job, n, folder, look)
        return
    if look != "second":
        step("report", job, str(n), "editing")
    base = f"temp/goclip/{job}/goclip-{n:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    if subprocess.run(["curl", "-sSfL", "-o", str(folder / "clip.json"), _store()._presign("GET", base + "-edit.json", 900)], capture_output=True).returncode:
        from .clip import ready_here                                         # its first edit: the clip is made ready here, beside all the others
        shown = ready_here(json.loads(body), n, folder / "ready", _store())
        code, said = patient_bridge()._request("POST", "/api/engine/goclip/clips", {"job_id": job, "clips": [shown]})
        if code >= 400:
            raise RuntimeError(f"Studio did not take the clip ({code})")
    for key, name in ((base + "-src.mp4", "clip.mp4"), (base + "-edit.json", "clip.json")):
        subprocess.run(["curl", "-sSfL", "-o", str(folder / name), _store()._presign("GET", key, 900)], check=True)
    # the uncropped picture for the shared screen; a clip cut before 30 Dec 2026 has none
    if subprocess.run(["curl", "-sSfL", "-o", str(folder / "wide.mp4"), _store()._presign("GET", base + "-wide.mp4", 900)], capture_output=True).returncode:
        (folder / "wide.mp4").unlink(missing_ok=True)
    if ":" in look or look == "second":                                      # Pro: one graphic swapped or taken out, on the edit's own kept plan
        from .library_edit import remake
        subprocess.run(["curl", "-sSfL", "-o", str(folder / "was.tgz"), _store()._presign("GET", base + "-project.tgz", 900)], check=True)
        own = own_files(json.loads(body), folder, look.split(":")[2] if look.startswith("picture:") else "-")
        if look.startswith("picture:") and not own:
            raise RuntimeError("that picture is not in the kit any more")
        kept = folder / "caps-was.json"                      # the caption style he picked stays on the changed edit
        had = subprocess.run(["curl", "-sSfL", "-o", str(kept), _store()._presign("GET", base + "-caps.json", 900)], capture_output=True).returncode == 0
        took = remake(folder / "clip.mp4", folder / "was.tgz", look, folder / "work", folder / "final.mp4", own[0] if own else None, json.loads(kept.read_text(encoding="utf-8")).get("style") if had else None, free if tag else None)
        if look == "second":                             # the other version stands beside the first, it never takes its place
            from .pro_edit import _put, brand_kit, cover, report
            final, front = folder / "final.mp4", cover(folder / "final.mp4", folder / "cover.jpg")
            if json.loads(body).get("tagged"):
                final = brand(final, folder / "tagged.mp4", *brand_kit(folder, job))
            _put(_store(), final, base + "-prob.mp4", "video/mp4"); _put(_store(), front, base + "-prob.jpg", "image/jpeg")
            report(job, n, "second", "", final.stat().st_size)
            return
        (folder / "work" / "project.tgz").replace(folder / "project.tgz")
        (folder / "report.json").write_text(json.dumps({"shots": took["shots"]}), encoding="utf-8")
        step("deliver", job, str(n), str(folder), f"{max(1, round((time.time() - began) / 60))} min")
        return
    sheet, kit = json.loads((folder / "clip.json").read_text(encoding="utf-8")), json.loads(body).get("kit") or {}
    sheet["style"] = {"caption_color": kit.get("caption_color") or "", "caption_look": kit.get("caption_look") or ""}
    final = folder / "final.mp4"
    turn, told = LOOKS.index(look) if look in LOOKS else n - 1, json.loads(body)
    from .library_edit import PRO, edit
    from .pro_edit import brand_kit
    tier, (own_kit, logo) = str(told.get("tier") or "free"), brand_kit(folder, job)
    took = edit(folder / "clip.mp4", sheet, asker(job), folder / "work", final, turn, tier, {"colour": own_kit.get("color"), "file": logo}, own_files(told, folder) if tier in PRO else None, free if tag else None)
    graphics = took.pop("graphics")
    (folder / "work" / "project.tgz").replace(folder / "project.tgz")
    (folder / "report.json").write_text(json.dumps({"shots": graphics}), encoding="utf-8")
    print(json.dumps({"customer_edit": f"{job}/{n}", **took}), flush=True)
    step("deliver", job, str(n), str(folder), f"{max(1, round((time.time() - began) / 60))} min")


if __name__ == "__main__":
    make(sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else "")
