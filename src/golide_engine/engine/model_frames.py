"""Read the model video's screen for INFORMATION only (owner 2026-12-01).

"Downloading the video is possible: we screen it every 0.5 s and get all of its information, then we do our own
research and get our own screenshots or screen recordings from those same sites or channels he used. That way we stay
clean." Nothing from the model video is ever shown in ours: its frames are read (text on screen: channel names,
@handles, web addresses, numbers) and thrown away. What they name is opened and captured by us
(`source_capture.capture`), the same way the products a script names are.

Free: yt-dlp, ffmpeg and RapidOCR on the machine. Never stops a video: a video that will not download leaves the
leads empty and the script and capture go on without them.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

EVERY = 0.5          # seconds between looks (owner's number)
MOST_FRAMES = 90     # changed screens read at most (a 10-minute video has about 40-80)
CHANGE = 0.01        # share of the picture that changed (grey step over 30) for a new screen: new words count
MAX_MINUTES = 45

URL = re.compile(r"\b((?:https?://)?(?:www\.)?(?:[a-z0-9-]+\.)+(?:com|ai|io|co|net|org|app|dev|gg|tv|me|so|xyz|tools)"
                 r"(?:/[^\s\"'<>)\]]*)?)", re.I)
HANDLE = re.compile(r"(?<![\w.])@([A-Za-z0-9][A-Za-z0-9._-]{2,29})\b")
MONEY = re.compile(r"\$\s?\d[\d,.]*\s?[KkMm]?\b|\b\d[\d,.]*\s?[KkMmBb]?\s?(?:subscribers|subs|views|videos|uploads)\b", re.I)
# screens of the video site itself or of the model's own plugs are not leads
NOT_LEADS = re.compile(r"(youtube\.com/watch|youtu\.be|googlevideo|ytimg|google\.com$|gstatic|doubleclick|"
                       r"golidee\.com)", re.I)


def download(url: str, folder: Path) -> Path | None:
    """The model video, picture only. None when it will not come (bot wall, removed, too long).
    With APIFY_TOKEN set (owner 2026-12-09) it comes through Apify at 360p, no YouTube cookies; else yt-dlp, 720p."""
    folder.mkdir(parents=True, exist_ok=True)
    if os.environ.get("APIFY_TOKEN", "").strip():
        try:
            from ..apify_video import apify_download
            path, _info = apify_download(url, folder, quality="360p", name="model")
            return path
        except Exception as error:  # noqa: BLE001 - the leads are a help, never a stop
            print(json.dumps({"status": "model_frames_download_failed", "via": "apify", "error": str(error)[:240]}))
            return None
    try:
        import yt_dlp
    except ImportError:
        return None
    opts = {"format": "bv*[height<=720][ext=mp4]/bv*[height<=720]/b[height<=720]/b",
            "outtmpl": str(folder / "model.%(ext)s"), "quiet": True, "no_warnings": True, "noplaylist": True,
            "match_filter": yt_dlp.utils.match_filter_func(f"duration < {MAX_MINUTES * 60}"),
            "socket_timeout": 30, "retries": 2}
    # YouTube asks machines in data centres to sign in ("confirm you're not a bot"): the cookies of a signed-in browser
    # (secret YT_COOKIES, Netscape format, from a spare account) let the download through
    cookies = os.environ.get("YT_COOKIES", "").strip()
    if cookies:
        jar = folder / "cookies.txt"
        jar.write_text(cookies + "\n", encoding="utf-8")
        opts["cookiefile"] = str(jar)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as error:  # noqa: BLE001 - the leads are a help, never a stop
        print(json.dumps({"status": "model_frames_download_failed", "error": str(error)[:240]}))
        return None
    got = sorted(folder.glob("model.*"))
    return got[0] if got else None


def changed_frames(video: Path, folder: Path, every: float = EVERY, most: int = MOST_FRAMES) -> list[tuple[float, Path]]:
    """A frame every `every` seconds; only the ones where the screen changed are kept (at most `most`)."""
    from PIL import Image, ImageChops

    raw = folder / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps={1 / every},scale=1280:-2",
                    "-q:v", "3", str(raw / "f%05d.jpg")], check=True, timeout=1800)
    kept: list[tuple[float, Path]] = []
    last = None
    for f in sorted(raw.glob("f*.jpg")):
        t = (int(f.stem[1:]) - 1) * every
        with Image.open(f) as im:
            small = im.convert("L").resize((320, 180))
        moved = 1.0 if last is None else sum(ImageChops.difference(small, last).point(lambda v: 255 if v > 30 else 0)
                                             .histogram()[255:]) / (320 * 180)
        if moved >= CHANGE:
            kept.append((t, f))
            last = small
    if len(kept) > most:                       # evenly through the video, never only its start
        step = len(kept) / most
        kept = [kept[int(i * step)] for i in range(most)]
    return kept


def read_text(frames: list[tuple[float, Path]]) -> list[dict[str, Any]]:
    """The words on each kept screen (RapidOCR, free, on the machine)."""
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        print(json.dumps({"status": "model_frames_no_ocr"}))
        return []
    ocr = RapidOCR()
    out = []
    for t, f in frames:
        try:
            result, _ = ocr(str(f))
        except Exception:  # noqa: BLE001
            continue
        words = [str(r[1]).strip() for r in (result or []) if r and len(r) > 2 and float(r[2]) >= 0.6]
        if words:
            out.append({"t": round(t, 1), "text": " | ".join(words)})
    return out


def leads(screens: list[dict[str, Any]]) -> dict[str, list[str]]:
    """What the screens name: web addresses, @handles and the numbers shown (for the writer's fact check)."""
    urls: list[str] = []
    handles: list[str] = []
    numbers: list[str] = []
    for s in screens:
        text = str(s.get("text") or "")
        for m in URL.finditer(text):
            u = m.group(1).rstrip(".,;:|")
            u = u if u.lower().startswith("http") else "https://" + u
            if not NOT_LEADS.search(u) and u.lower() not in (x.lower() for x in urls):
                urls.append(u)
        for m in HANDLE.finditer(text):
            h = m.group(1).rstrip("._-")
            if h.lower() not in (x.lower() for x in handles):
                handles.append(h)
        for m in MONEY.finditer(text):
            n = f"{m.group(0)} (at {s.get('t')} s)"
            if len(numbers) < 60:
                numbers.append(n)
    return {"urls": urls[:20], "handles": handles[:20], "numbers": numbers}


def read(url: str, out: Path) -> dict[str, Any]:
    """Screen the model video and save what it shows to `out` (read again from there: never paid or downloaded
    twice). The frames and the video are deleted; only the words stay."""
    if out.exists():
        try:
            return json.loads(out.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    result: dict[str, Any] = {"url": url, "screens": [], "leads": {"urls": [], "handles": [], "numbers": []}}
    tmp = Path(tempfile.mkdtemp(prefix="model-frames-"))
    try:
        video = download(url, tmp) if url else None
        if video:
            frames = changed_frames(video, tmp)
            result["screens"] = read_text(frames)
            result["leads"] = leads(result["screens"])
            result["frames_read"] = len(frames)
    except Exception as error:  # noqa: BLE001
        result["error"] = str(error)[:240]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "model_frames", "screens": len(result["screens"]),
                      "urls": len(result["leads"]["urls"]), "handles": len(result["leads"]["handles"])}))
    return result


def for_writer(result: dict[str, Any], most_chars: int = 6000) -> str:
    """The screens as text for the script writer: who and what the model video showed when it said a number."""
    lines = [f"[{s['t']} s] {s['text']}" for s in result.get("screens") or []]
    text = "\n".join(lines)
    return text[:most_chars]


def _key(x: str) -> str:
    return re.sub(r"[^a-z0-9]", "", x.lower())


def pages_for(script: str, result: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Owner 2026-12-01: "when handles are mentioned or names, check those things and capture just as we do to real
    products". Every @handle and web address the SCRIPT says is opened; one only seen on the model's screen is opened
    when the script names it (its name said aloud), so a stray address on his screen is never captured."""
    said = _key(script)
    pages: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(url: str, name: str, kind: str) -> None:
        k = url.lower().rstrip("/")
        if k not in seen and not NOT_LEADS.search(url):
            seen.add(k)
            pages.append({"url": url, "title": f"{name} ({kind})", "claims": [], "product": name, "lead": kind})

    for h in HANDLE.findall(script):
        add(f"https://www.youtube.com/@{h}", h, "channel")
    for m in URL.finditer(script):
        u = m.group(1).rstrip(".,;:")
        if "golidee" not in u.lower():
            add(u if u.lower().startswith("http") else "https://" + u, re.sub(r"^https?://(www\.)?", "", u).split("/")[0],
                "site")
    lead = (result or {}).get("leads") or {}
    for h in lead.get("handles") or []:
        if len(_key(h)) >= 4 and _key(h) in said:
            add(f"https://www.youtube.com/@{h}", h, "channel")
    for u in lead.get("urls") or []:
        host = re.sub(r"^https?://(www\.)?", "", u).split("/")[0]
        name = host.split(".")[0]
        if len(_key(name)) >= 4 and _key(name) in said:
            add(u, name, "site")
    return pages[:8]
