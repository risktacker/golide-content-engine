"""GoClip's ready edit (owner 2026-12-23: "we can't be doing 5 edits... this is users"). Every clip gets one.

The motion graphics are made once, on Video ShotCraft's own motions (remotion/auto/Scenes.tsx, owner 2026-12-25). For a clip, one small model call proposes which graphic belongs to
which words; this file keeps only what the speaker really says, puts every part on the moment it is said, and Remotion renders
it. No model writes code, so an edit costs cents. The owner's own "Edit like a pro" (Claude writes the scenes) is another thing.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LOOKS = ("sky", "paper", "night")
TURN = ("night", "sky", "night", "paper")      # the looks over the clips of one video
HOOK_FREE = 3.2                      # the hook owns the first seconds
SHOW = {"number": 2.8, "trend": 2.8, "picture": 2.5, "phrase": 2.4, "versus": 3.6, "change": 3.4, "things": 2.6, "quote": 2.8, "footage": 2.4}
GAP = 1.1                            # seconds of the speaker alone between two graphics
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


UNITS = set("hertz hz milliamp mah millimeter millimeters mm inch inches hour hours day days year years minute minutes second seconds month months week weeks gigabytes megapixels watts degrees miles feet pounds kilos meters".split())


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
    if i + 1 >= len(words) or re.search(r"[.,!?;:]$", words[i]["text"]) or words[i + 1]["start"] - words[i]["end"] > 0.35:
        return True
    return bare(words[i + 1]["text"]) in SMALL | {"now", "today", "then", "here", "there", "also", "too", "again", "already", "still", "because", "when", "if", "from", "by"}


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


# what a word is drawn with when the icon set's own name is not the word people use
DRAWN = {"edge": "square", "edges": "square", "curve": "spline", "curved": "spline", "swipe": "pointer", "hand swipe": "pointer", "notification": "bell", "notifications": "bell", "press release": "newspaper", "case": "smartphone",
         "concept": "lightbulb", "hole": "circle-dot", "price tag": "tag", "phone": "smartphone", "money": "banknote", "cash": "banknote", "price": "tag", "finger": "pointer", "fingers": "pointer", "bezel": "smartphone", "display": "monitor", "speaker": "volume-2", "fast": "zap",
         "speed": "gauge", "strong": "biceps-flexed", "love": "heart", "idea": "lightbulb", "question": "circle-question-mark", "people": "users", "person": "user", "video": "clapperboard", "warning": "triangle-alert",
         "danger": "triangle-alert", "robot": "bot", "ai": "sparkles", "house": "house", "home": "house", "shop": "store", "growth": "trending-up", "goal": "target", "size": "ruler", "time": "clock", "talk": "message-circle",
         "search": "search", "internet": "globe", "world": "globe", "email": "mail", "write": "pen-line", "broken": "heart-crack", "sleep": "moon", "win": "trophy", "food": "utensils", "work": "briefcase", "school": "graduation-cap"}
_ICONS: dict = {}


def icon(draw: str) -> dict | None:
    """The Lucide icon (ISC) for a plain word: its name first, then the words its makers filed it under. None when nothing really fits."""
    if not _ICONS:
        base = ROOT / "remotion/node_modules/lucide-static"
        try:
            _ICONS.update(nodes=json.loads((base / "icon-nodes.json").read_text(encoding="utf-8")), tags=json.loads((base / "tags.json").read_text(encoding="utf-8")))
        except OSError:
            return None
    text = " ".join(re.findall(r"[a-z0-9]+", str(draw or "").lower()))[:40]
    if not text:
        return None
    one = lambda t: t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t
    tries = [text] + ([" ".join(map(one, text.split()))] if " ".join(map(one, text.split())) != text else [])
    for t in list(tries):
        tries += [w for w in reversed(t.split()) if w not in tries and w not in SMALL | {"off", "up", "down", "on"}]     # "phone case": the case, then the phone
    for t in tries:
        for name in (DRAWN.get(t, ""), t.replace(" ", "-")):
            if name in _ICONS["nodes"]:
                return {"nodes": _ICONS["nodes"][name], "id": name}
        want, best = t.split(), None
        for name, tags in _ICONS["tags"].items():
            if name not in _ICONS["nodes"]:
                continue
            parts = name.split("-")
            score = (6 if set(want) <= set(parts) else 0) + (5 if t in [str(x).lower() for x in tags] else 0) - .4 * len(parts)
            if score > 3 and (best is None or score > best[0]):
                best = (score, name)
        if best:
            return {"nodes": _ICONS["nodes"][best[1]], "id": best[1]}
    return None


REJECTS = set("less downside downsides problem problems gone away remove removed removing removes breaks broke broken ridiculous unacceptable unfortunately worse annoying lose loses lost hate hating hates without weird rough".split())


def state_of(item: dict, words: list[dict], i: int) -> str:
    """Struck out or approved only where the sentence itself says so: a cross on something he praises would turn his words round."""
    a, z = sentence(words, i)
    line = words[a:z + 1]
    denies = any(NOT.match(w["text"].strip(".,!?;:\"")) for w in line)
    if item.get("no") and (denies or REJECTS & {t for w in line for t in tokens(w["text"])}):
        return "no"
    return "yes" if item.get("yes") and not item.get("no") and not denies else ""


STYLES = (("battery", {"mah", "milliamp", "battery", "charge", "charging"}), ("gauge", {"hz", "hertz", "fps", "mph", "rpm", "watts", "speed", "kmh"}),
          ("clock", {"minutes", "minute", "hours", "hour", "seconds", "second", "days", "day"}), ("size", {"inch", "inches", "mm", "millimeter", "millimeters", "feet", "miles", "cm", "meters"}))
SHORT_UNIT = {"hertz": "Hz", "hz": "Hz", "milliamp": "mAh", "mah": "mAh", "millimeter": "mm", "millimeters": "mm", "inches": "inch", "watts": "W", "gigabytes": "GB"}


# ------------------------------------------------------------------------------------------------ from proposals to blocks

def block_from(p: dict, words: list[dict], folder: Path, k: int) -> dict | None:
    """One proposal as a block with times, or None when it says something the speaker does not."""
    kind, where = p.get("type"), find(words, p.get("quote", ""))
    kind = "things" if kind == "list" else kind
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
    given = [i if isinstance(i, dict) else {"text": i} for i in (p.get("items") or [])]
    about = {short(i.get("text", ""), 30): i for i in given}
    parts = [t for t in about if bare(t) not in VAGUE]

    def placed(least: int, most: int) -> list[dict] | None:
        out, seek = [], sentence(words, a)[0] if kind == "things" else a
        loose = kind == "things"                           # one item that cannot be placed costs that item, not the list
        for t in parts[:most]:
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
            if loose and not breaks(words, hit[1]):      # cut in the middle ("insanely good" of "insanely good two-day battery")
                stop = next((k for k in range(hit[1] + 1, min(len(words), hit[1] + 4)) if breaks(words, k)), None)
                longer = short(" ".join(w["text"].lstrip("-") for w in words[hit[0]:stop + 1]), 30) if stop else ""
                if not longer:
                    continue
                t, hit = longer, (hit[0], stop)
            told = about.get(t) or next((v for k, v in about.items() if k and k.casefold() in t.casefold()), {})
            art, mood = icon(told.get("draw", "")) or icon(t), state_of(told, words, hit[0]) if kind == "things" else ""
            out.append({"text": t[0].upper() + t[1:], "at": at(hit[0]), **({"art": art} if art else {}), **({"state": mood} if mood else {})})
            seek = hit[1] + 1
        used = set()
        for i in out:                                    # the same picture twice says nothing the second time
            if i.get("art") and i["art"]["id"] in used:
                other = icon(i["text"])
                i.pop("art")
                if other and other["id"] not in used:
                    i["art"] = other
            used.add((i.get("art") or {}).get("id"))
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
                if i and bare(words[i - 1]["text"]) in {"to", "or"} and i > 1 and number_said(words, i - 2) is not None or i > 1 and bare(words[i - 1]["text"]) == "to" and bare(words[i - 2]["text"]) in NUMBERS:
                    continue                             # "one to two millimeters" is a range: its end alone is a wrong figure
                said_unit = bare(words[last + 1]["text"]) if unit else ""
                shown = SHORT_UNIT.get(said_unit, said_unit)
                if said_unit in {"minutes", "minute"} and last + 4 < len(words) and bare(words[last + 2]["text"]) == "and" and number_said(words, last + 3) and bare(words[last + 4]["text"]).startswith("second"):
                    tail = int(number_said(words, last + 3)["value"])      # "7 minutes and 46 seconds" is one figure
                    n, shown = {**n, "suffix": f":{tail:02d}", "decimals": 0}, "min : sec"
                if label and (any(ch.isdigit() for ch in label) or set(tokens(label)) <= {said_unit, "hour", "hours"} or bare(label) == bare(words[i]["text"])):
                    label = ""
                if not label and not sign and not unit:
                    return None                          # a bare figure that says of what nothing
                near = {t for w in words[i:last + 5] for t in tokens(w["text"])} | set(tokens(label))
                year = not sign and not unit and 1900 <= n["value"] <= 2100
                style = "price" if n["prefix"] else "ring" if n["suffix"] == "%" and n["value"] <= 100 else "year" if year else next((k for k, own in STYLES if ({said_unit} | (near if k == "battery" else set())) & own), "roll")
                art = icon(p.get("draw", "")) or (icon(label) if label else None)
                return {"type": kind, "items": [{"text": "", "at": at(i)}], "label": "" if year else label, **n, "style": style, **({"unit": shown} if shown else {}), **({"art": art} if art else {})}
        return None
    if kind == "quote":                                  # somebody else's words: only where he says that they are
        first = sentence(words, a)[0]
        lead = {t for w in words[max(first, a - 9):a] for t in tokens(w["text"])}
        if not 3 <= z - a + 1 <= 14 or not lead & {"says", "say", "said", "saying", "comment", "comments", "asked", "asking", "ask", "wrote", "told", "tells", "like", "thinking", "called"}:
            return None
        from .clip import clean_word
        return {"type": kind, "items": [{"text": clean_word(w["text"]), "at": round(w["start"], 3)} for w in words[a:z + 1]]}
    if kind == "things":
        items = placed(1, 4)
        if not items or (len(items) == 1 and not items[0].get("art")) or sum("art" not in i for i in items) > len(items) / 2:
            return None                                  # words alone are the captions' work
        title = short(p.get("title", ""), 26)
        title = title if title and len(items) > 1 and spoken(words, title) and title.casefold() not in {i["text"].casefold() for i in items} else ""
        return {"type": kind, "items": items, **({"title": title} if title else {})}
    if kind in ("versus", "change"):
        items = placed(2, 2)
        if not items or len(parts) != 2:
            return None
        verdict, line = short(p.get("verdict", ""), 22), words[sentence(words, a)[0]:sentence(words, z)[1] + 1]
        hit = find(line, verdict) if kind == "versus" and verdict else None
        verdict = verdict if hit and not turned(line, *hit) else ""
        win = p.get("win") if kind == "versus" and p.get("win") in (0, 1) else None
        return {"type": kind, "items": items, **({"verdict": verdict} if verdict else {}), **({"win": win} if win is not None else {})}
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
        photo = lambda: free_photo(p.get("wikipedia") or name, name, folder, k)
        found = (photo() or brand_mark(name) or brand_mark(first)) if first != name else (brand_mark(name) or photo())      # the thing itself before its maker's logo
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


def schedule(blocks: list[dict], words: list[dict], length: float, faces: list | None = None) -> list[dict]:
    """Blocks in time order, never on the hook, never on each other, each long enough to read; the speaker returns between."""
    worth = {"picture": 5, "number": 5, "versus": 5, "change": 4.6, "quote": 4.4, "things": 4, "trend": 3.5, "phrase": 2}
    value = lambda b: worth[b["type"]] + (.3 * (len(b["items"]) - 1) if b["type"] == "things" else 0)
    timed = []
    for b in blocks:
        start = max(0.0, b["items"][0]["at"] - (0.15 if b["type"] != "number" else 0.35))
        end = max(start + SHOW[b["type"]], b["items"][-1]["at"] + 1.6)
        ends = [w["end"] for w in words if start + 1.8 <= w["end"] <= end + 0.5]
        end = min(max([e for e in ends if e >= end - 1.0], default=end), length - 0.6, b.get("until") or length)
        if start >= HOOK_FREE and 1.8 <= end - start <= 7.5 and b["items"][-1]["at"] <= end - 0.8:      # its last part is seen too
            timed.append({**b, "from": round(start, 3), "to": round(end, 3)})
    kept: list[dict] = []
    for b in sorted(timed, key=lambda b: -value(b)):
        if b["type"] == "phrase" and sum(o["type"] == "phrase" for o in kept) >= 2:
            continue                                     # captions already carry the words; graphics carry the rest
        if sum(o["to"] - o["from"] for o in kept) + b["to"] - b["from"] > .62 * length:
            continue                                     # he carries the clip
        if all(b["from"] >= o["to"] + GAP or b["to"] + GAP <= o["from"] for o in kept):
            kept.append(b)
    kept.sort(key=lambda b: b["from"])
    for b in kept:
        b["view"] = "full"
        seen = [f is None for i, f in enumerate(faces or []) if b["from"] <= i * .5 <= b["to"]]
        # while the clip shows a thing and not his face, that stays on screen, framed under the graphic
        if seen and sum(seen) >= .8 * len(seen) and b["type"] in ("number", "things", "phrase") and len(b["items"]) <= (12 if b["type"] == "phrase" else 2):
            b["live"] = True
    return kept


def loud_words(clip: Path, words: list[dict]) -> list[float]:
    """How hard each word is said, against the speaker's own middle."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    sound = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    level = [float(np.sqrt(np.mean(sound[int(w["start"] * 8000):max(int(w["start"] * 8000) + 400, int(w["end"] * 8000))] ** 2))) if len(sound) > w["start"] * 8000 + 400 else 0.0 for w in words]
    middle = sorted(level)[len(level) // 2] or 1.0
    return [v / middle for v in level]


def scenes(blocks: list[dict], words: list[dict], loud: list[float], length: float, face: bool) -> list[dict]:
    """The whole clip as scenes: the graphics, and between them the speaker with a new framing about every 3 seconds, cut
    where a sentence starts or a word is hit hard."""
    out, t = [], 0.0
    frames = ((1.0, .05), (1.16, .04), (1.06, .05), (1.26, .03))
    turn = 0

    def alone(a: float, b: float) -> None:
        nonlocal turn
        while b - a > 0.02:
            stop = b
            if b - a > 4.4:
                spots = [(loud[i] + (0.7 if i and re.search(r"[.!?]$", words[i - 1]["text"]) else 0), w["start"]) for i, w in enumerate(words)
                         if a + 2.0 <= w["start"] <= min(a + 4.2, b - 1.4)]
                if spots:
                    stop = max(spots)[1]
            zoom, push = frames[turn % 4] if face else (1.0, 0.03) if turn % 2 else (1.09, 0.03)
            out.append({"from": round(a, 3), "to": round(stop, 3), "view": "speaker", "zoom": zoom, "push": push})
            a, turn = stop, turn + 1

    for b in blocks:
        alone(t, b["from"])
        out.append({"from": b["from"], "to": b["to"], "view": b["view"], "block": {k: v for k, v in b.items() if k not in ("from", "to", "view", "until")}})
        t = b["to"]
    alone(t, length)
    return out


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


def face_of(clip: Path, raw: list | None = None) -> dict | None:
    """The speaker's face in the finished 9:16 picture; None when he is not the picture (a screen recording, a split)."""
    from .clip import face_samples, probe
    raw = raw if raw is not None else face_samples(clip, probe(clip), 0.5)
    seen = sorted((f for f in raw if f), key=lambda f: f[2])
    if len(seen) < max(3, 0.45 * len(raw)):
        return None
    mid = lambda k: sorted(f[k] for f in seen)[len(seen) // 2]
    face = {"x": round(mid(0)), "y": round(mid(1)), "h": round(mid(2))}
    return face if face["h"] >= 150 else None


def plan(clip: Path, sheet: dict, proposals: list[dict], folder: Path, look: str = "") -> dict:
    words, length = [w for w in sheet["words"] if w["end"] > w["start"]], float(sheet["duration"])
    wide = is_wide(clip)
    from .clip import face_samples, probe
    faces = face_samples(clip, probe(clip), 0.5)
    face = None if wide else face_of(clip, faces)
    made, why = [], []
    for k, p in enumerate((proposals + own_numbers(words))[:36]):
        b = block_from(p, words, folder, k)
        (made if b else why).append(b or {"type": p.get("type"), "quote": str(p.get("quote"))[:60], "items": p.get("items"), "name": p.get("name")})
    seen, single = set(), []
    pair = lambda b: tuple(i["text"].casefold() for i in b["items"])
    for b in [b for b in made if b["type"] == "versus"]:  # the one he prefers is lit only when both readings heard the same one
        heard = [o.get("win") for o in made if o["type"] == "versus" and pair(o) == pair(b)]
        b["sure"] = len(heard) > 1 and len(set(heard)) == 1
    for b in made:
        if not b.pop("sure", True):
            b.pop("win", None)
    for b in made:                                       # the same figure, logo or list once
        mark = (b["type"], b.get("value"), b.get("mark") or b["items"][0]["text"], b["items"][0]["at"] if b["type"] != "picture" else 0)
        if mark not in seen:
            seen.add(mark); single.append(b)
    blocks = schedule(single, words, length, [None] * 999 if wide else faces)
    style = sheet.get("style") or {}
    if not os.getenv("GOCLIP_TASK_TOKEN"):
        print(json.dumps({"auto_edit": {"proposed": len(proposals), "valid": len(single), "shown": [[b["type"], b["view"], b["from"], b["to"]] for b in blocks],
                                    "refused": why, "face": face, "wide": wide}}, ensure_ascii=False), flush=True)
    return {"duration": length, "look": look if look in LOOKS else TURN[0], "accent": style.get("caption_color") or "#ffd60a", "captionLook": style.get("caption_look") or "",
            "hook": sheet.get("hook_text") or "", "face": face, "hookFace": face_at_start(clip), "wide": wide, "wideTop": max(0, wide - 608) if wide else 0, "scenes": scenes(blocks, words, loud_words(clip, words), length, bool(face)),
            "captions": captions(words, length)}


def swishes(starts: list[float], length: float, out: Path) -> Path:
    """A soft swish as each graphic comes in, made here from noise (no sample of anyone's), far under the voice."""
    import wave

    import numpy as np
    rate, rng = 48000, np.random.default_rng(7)
    track, n = np.zeros(int(length * rate) + rate, dtype=np.float32), int(0.34 * rate)
    noise = np.convolve(rng.standard_normal(n + 64), np.hanning(26) / 13, mode="same")[:n]
    one = noise * np.sin(np.pi * np.linspace(0, 1, n) ** 0.7) ** 2
    one = (one - np.convolve(one, np.ones(240) / 240, mode="same")) / (np.abs(one).max() or 1) * 0.075
    for t in starts:
        at = max(0, int((t - 0.1) * rate))
        track[at:at + n] += one[:max(0, len(track) - at)]
    with wave.open(str(out), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(rate)
        f.writeframes((np.clip(track, -1, 1) * 32767).astype("<i2").tobytes())
    return out


def render(clip: Path, the_plan: dict, folder: Path, out: Path) -> dict:
    """Remotion draws the picture; the clip's own sound goes back under it, a soft swish added. Returns the seconds it took."""
    shutil.copy(ROOT / "assets/fonts/captions/Poppins-ExtraBold.ttf", folder / "Cap.ttf")
    if clip.resolve() != (folder / "clip.mp4").resolve():
        shutil.copy(clip, folder / "clip.mp4")
    (folder.parent / "plan.json").write_text(json.dumps(the_plan, ensure_ascii=False), encoding="utf-8")
    began, silent = time.time(), folder.parent / "silent.mp4"
    browser = os.getenv("REMOTION_BROWSER")
    subprocess.run(["npx", "remotion", "render", "auto/index.ts", "auto", str(silent.resolve()), f"--props={(folder.parent / 'plan.json').resolve()}",
                    f"--public-dir={folder.resolve()}", "--muted", "--codec=h264", "--crf=19", "--x264-preset=veryfast", "--jpeg-quality=88", "--bundle-cache=false", "--log=error",
                    f"--concurrency={os.cpu_count() or 2}", *([f"--browser-executable={browser}"] if browser else [])], cwd=ROOT / "remotion", check=True)
    from .pro_edit import probe
    swish = swishes([s["from"] for s in the_plan["scenes"] if s.get("block")], the_plan["duration"], folder.parent / "swish.wav")
    mixed = ["-filter_complex", "[1:a][2:a]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k"] \
        if probe(clip)["sound"] else ["-map", "0:v", "-map", "2:a", "-c:v", "copy", "-c:a", "aac"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(silent), "-i", str(clip), "-i", str(swish), *mixed, "-movflags", "+faststart",
                    "-map_metadata", "-1", str(out)], check=True)
    return {"render_s": round(time.time() - began, 1)}


def lines_for_model(words: list[dict]) -> str:
    out, line = [], []
    for w in words:
        line.append(w["text"])
        if re.search(r"[.!?]$", w["text"]) or len(line) >= 26:
            out.append(" ".join(line)); line = []
    return "\n".join(out + ([" ".join(line)] if line else []))


def auto(clip: Path, sheet: dict, ask, work: Path, out: Path, look: str = "") -> dict:
    """The whole ready edit of one clip. ask(text) -> the model's proposals."""
    folder = work / "public"
    shutil.rmtree(work, ignore_errors=True); folder.mkdir(parents=True)
    began = time.time()
    from concurrent.futures import ThreadPoolExecutor
    said = lines_for_model(sheet["words"])
    with ThreadPoolExecutor(2) as both:                  # two readings together: one alone sometimes sees only half of what is there
        first, second = both.map(ask, (said, said))
    the_plan = plan(clip, sheet, first + second, folder, look)
    planned = round(time.time() - began, 1)
    took = {**render(clip, the_plan, folder, out), "plan_s": planned, "blocks": [s["block"]["type"] for s in the_plan["scenes"] if s.get("block")]}
    from .pro_edit import probe, problems, read_frames
    info = probe(out)
    found = problems(info, probe(clip), read_frames(out, info["duration"], work / "sheet.jpg"))
    if found:
        raise RuntimeError("the ready edit is not good enough to keep: " + "; ".join(found))
    return took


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
        code, body = bridge._request("POST", "/api/engine/goclip/plan", {"id": job, "transcript": text, "v": 2})
        if code >= 400:
            raise RuntimeError(f"Studio did not give a plan ({code}): {body[:200]!r}")
        got = json.loads(body)
        if not os.getenv("GOCLIP_TASK_TOKEN"):           # a customer's words never go into our logs
            print(json.dumps({"proposals": got}, ensure_ascii=False), flush=True)
        return got.get("blocks") or []
    return ask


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
    step("report", job, str(n), "editing")
    base = f"temp/goclip/{job}/goclip-{n:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    for key, name in ((base + "-src.mp4", "clip.mp4"), (base + "-edit.json", "clip.json")):
        subprocess.run(["curl", "-sSfL", "-o", str(folder / name), _store()._presign("GET", key, 900)], check=True)
    sheet, kit = json.loads((folder / "clip.json").read_text(encoding="utf-8")), json.loads(body).get("kit") or {}
    sheet["style"] = {"caption_color": kit.get("caption_color") or "", "caption_look": kit.get("caption_look") or ""}
    final = folder / "final.mp4"
    took = auto(folder / "clip.mp4", sheet, asker(job), folder / "work", final, look if look in LOOKS else TURN[(n - 1) % 4])
    if tag:                                              # the free plan's small "Made with GoClip"
        brand(final, folder / "tagged.mp4", FREE_TAG).replace(final)
    (folder / "report.json").write_text(json.dumps({"shots": []}), encoding="utf-8")
    print(json.dumps({"ready_edit": f"{job}/{n}", **took}), flush=True)
    step("deliver", job, str(n), str(folder), f"{max(1, round((time.time() - began) / 60))} min")


def trial(job: str, numbers: list[int], work: Path) -> None:
    """Ready edits of clips already in storage, kept beside them as -auto.mp4, their stills printed (nothing is replaced)."""
    import base64
    from .pro_edit import _put, _store, brand_kit
    store = _store()
    for k, n in enumerate(numbers):
        base, src = f"temp/goclip/{job}/goclip-{n:02d}", work / f"in{n}"
        src.mkdir(parents=True, exist_ok=True)
        for key, name in ((base + "-src.mp4", "clip.mp4"), (base + "-edit.json", "clip.json")):
            subprocess.run(["curl", "-sSfL", "-o", str(src / name), store._presign("GET", key, 900)], check=True)
        sheet, (kit, _) = json.loads((src / "clip.json").read_text(encoding="utf-8")), brand_kit(src, job)
        sheet["style"] = {"caption_color": kit.get("caption_color") or "", "caption_look": kit.get("caption_look") or ""}

        out = src / "auto.mp4"
        took = auto(src / "clip.mp4", sheet, kept_readings(job, n) or asker(job), work / f"w{n}", out, TURN[(n - 1) % 4])
        _put(store, out, base + "-auto.mp4", "video/mp4")
        print(json.dumps({"goclip_auto": f"{job}/{n}", "seconds": sheet["duration"], "cpus": os.cpu_count(), **took}), flush=True)
        data = base64.b64encode((work / f"w{n}" / "sheet.jpg").read_bytes()).decode()
        for i in range(0, len(data), 4000):
            print(f"AUTOSHEET{n}:" + data[i:i + 4000], flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else "")
        sys.exit()
    trial(sys.argv[1], [int(n) for n in sys.argv[2].split(",")], Path(sys.argv[3]))
