"""The gate for a written thumbnail (owner 2026-12-23), run in the designer's folder by the designer and by the workflow.
The right size, ONE finish, few and large words that can be read at phone size, no figure nobody said, not pale or empty."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import cv2

from check_scenes import unsaid

FINISHES = ("molten", "glass")


SHAPES = ("before-after", "line-up", "screen", "cards", "one-object", "photo", "own")
# pictures made before the shape was written down (owner 2026-12-30: 3 in a row were a before-and-after under 3 different slugs)
OLD = {"junk-or-keep": "before-after", "tied-to-sorted": "before-after", "engine-swap": "before-after", "photo-catch": "photo", "goli-cards": "cards"}


def shape_of(style: str) -> str:
    parts = str(style).split("|")
    slug = parts[0].removeprefix("scene:")
    return parts[3] if len(parts) > 3 and parts[3] else OLD.get(slug, slug)


def shape_problems(note: dict, recent: list[str]) -> list[str]:
    """The composition, not its name: never the one of the last two thumbnails, Goli never standing in the same place 3 times."""
    shape, at = str(note.get("shape") or ""), str(note.get("goli_at") or "")
    wrong = [] if shape in SHAPES else [f"thumb.json: shape is one of {', '.join(SHAPES)}"]
    if at not in ("left", "middle", "right", "none"):
        wrong.append("thumb.json: goli_at is left, middle, right or none")
    if shape != "own" and shape in [shape_of(r) for r in recent[:2]]:
        wrong.append(f"the shape {shape} was used for one of the last two thumbnails: another composition, not another name (look at recent-1.jpg, recent-2.jpg)")
    if at == "middle" and any(shape_of(r) == "before-after" or str(r).endswith("|middle") for r in recent[:1]):
        wrong.append("Goli stood in the middle on the last thumbnail: put him left or right, or leave him out")
    return wrong


def finish_problems(note: dict, source: str, made: list[str]) -> list[str]:
    """One finish in the picture: read from the source itself, not from what the note says."""
    used = sorted({n for n in made if n in source} | set(re.findall(r"[\w-]+-(?:molten|glass)-[0-9a-f]{6}", source)))
    kinds = {f for f in FINISHES for n in used if f"-{f}-" in n}
    wrong = []
    if len(kinds) > 1:
        wrong.append("glass and molten are mixed: one finish in the whole picture, the logo tile included")
    if note.get("finish") not in FINISHES:
        wrong.append("thumb.json: finish is molten or glass")
    elif kinds and kinds != {note["finish"]}:
        wrong.append(f"thumb.json says {note['finish']}, the picture uses {', '.join(sorted(kinds))}")
    wrong += [f"public/ic/{n}.png is used but not there" for n in used if n not in made]
    return wrong


def flat_numbers(source: str) -> list[str]:
    """A price, multiple or percentage set large as flat type: it is an object of the finish (owner 2026-12-23)."""
    found = re.findall(r"<Head\s+size=\{(\d+)\}[^>]*>\s*([$€£+]?\d[\d.,]*\s?(?:¢|%|x|k|K|M|B)?)\s*</Head>", source)
    return [f"{t.strip()} is flat type: make it with thumb_icons.py text:{t.strip()}" for size, t in found if int(size) >= 120]


def flat_logos(source: str) -> list[str]:
    """Every company logo is a tile from thumb_icons.py (owner 2026-12-23: "from this day"), never an svg or a picture."""
    flat = re.findall(r"simple-icons|fontawesome|data:image/svg|[\w./-]+\.svg\b|[\w./-]*logo[\w-]*\.(?:png|jpe?g|webp)", source, re.I)
    flat = sorted({f for f in flat if not re.search(r"logo-[\w-]+-(?:molten|glass)-[0-9a-f]{6}\.png$", f)})
    return [f"flat logo in the picture ({f}): make it with thumb_icons.py logo:<svg>:<#tile>:<#mark>" for f in flat]


def word_problems(note: dict, script: str) -> list[str]:
    words = [str(w) for w in note.get("words") or []]
    count = len(" ".join(words).split())
    wrong = [] if words else ["thumb.json: words is empty"]
    if count > 9:
        wrong.append(f"{count} words in the picture, 9 at most")
    bad = unsaid(" ".join(words), script)
    if bad:
        wrong.append("figures nobody said: " + ", ".join(bad))
    return wrong


def main() -> int:
    story = json.loads(Path("story.json").read_text(encoding="utf-8"))
    img = cv2.imread("out/thumb.png")
    if img is None or not Path("out/thumb.json").exists():
        print("out/thumb.png and out/thumb.json are both needed")
        return 1
    note = json.loads(Path("out/thumb.json").read_text(encoding="utf-8"))
    source = "\n".join(p.read_text(encoding="utf-8") for p in Path("src").glob("*.tsx") if p.name != "kit.tsx")
    wrong = finish_problems(note, source, [p.stem for p in Path("public/ic").glob("*.png")])
    wrong += flat_numbers(source) + flat_logos(source)
    said = f"{story.get('title', '')} {story.get('script', '')}"
    wrong += word_problems(note, said)
    if (img.shape[1], img.shape[0]) != (1280, 720):
        wrong.append(f"size {img.shape[1]}x{img.shape[0]}, not 1280x720")
        img = cv2.resize(img, (1280, 720))
    if "goli/" not in source and "<Goli" not in source and note.get("goli"):
        wrong.append("thumb.json names Goli, the picture does not have him")
    if not 3 <= len(str(note.get("story") or "").split()) <= 25:
        wrong.append("thumb.json has no `story`: the small story the picture tells, in one short sentence")
    if str(note.get("layout") or "") in {str(r).split("|")[0].removeprefix("scene:") for r in (story.get("recent") or [])[:2]}:
        wrong.append(f"layout {note['layout']} was used for one of the last two thumbnails")
    wrong += shape_problems(note, story.get("recent") or [])
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # a line-up of tools stands in a light studio (owner 2026-12-24); everything else stays strong in colour
    if float(((hsv[..., 1] < 40) & (hsv[..., 2] > 215)).mean()) > (.72 if str(note.get("layout") or "").startswith("line-up") else .45):
        wrong.append("pale and washed out: nearly half the picture is white")
    edges = cv2.Canny(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 40, 120) > 0
    if float(edges.mean()) < .008:
        wrong.append("nearly empty")
    try:
        from rapidocr_onnxruntime import RapidOCR
        small = cv2.resize(cv2.resize(img, (320, 180), interpolation=cv2.INTER_AREA), (1280, 720), interpolation=cv2.INTER_CUBIC)
        read = [t for _, t, s in (RapidOCR()(small)[0] or []) if float(s) > .5]
        plain = lambda t: re.sub(r"[^a-z0-9]", "", str(t).lower())  # noqa: E731
        seen, main_line = plain("".join(read)), plain((note.get("words") or [""])[0])
        parts = [plain(p) for p in str((note.get("words") or [""])[0]).split() if len(plain(p)) > 2]
        if main_line and main_line not in seen and parts and not any(p in seen for p in parts):
            wrong.append(f"the main words cannot be read at phone size (read: {' | '.join(read)[:120]})")
    except ImportError:
        print("note: no text reader on this machine, the words are not read back")
    print("\n".join(wrong) if wrong else "the thumbnail passes")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    raise SystemExit(main())
