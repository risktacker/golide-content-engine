"""GoClip (owner 2026-12-08): a long video in, clean vertical clips out.

Opus Clip's core and nothing else: find the most engaging 30-60 s moments, cut them to 9:16 with the speaker's face
kept in frame, burn clean word captions, export 1080x1920 H.264 with no logo or watermark of any kind (clipping
campaigns such as Reach reject any clip carrying one). Free: faster-whisper on the runner for the words, Cloudflare
Workers AI (through the Studio Worker) to pick and score the moments, OpenCV YuNet for faces, ffmpeg for the cut.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[3]
FACE_MODEL = ROOT / "assets" / "goclip" / "face_detection_yunet_2023mar.onnx"
FONT_DIR = ROOT / "assets" / "fonts" / "captions"
FONT_NAME = "Poppins ExtraBold"
EMOJI_FONT = Path("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf")
HOOK_FONT = ROOT / "assets" / "fonts" / "Poppins-SemiBold.ttf"
HOOK_Y = 300          # top of the hook text: under the phone's top bar (230 px), above the face
HOOK_MAX_W = 820      # widest line, px of the 1080 frame (the block with its padding stays inside SAFE_W)
HOOK_SHOW = 3.0       # owner 2026-12-11: on for the first 3 s, then fades (it sat on the face), like Opus Clip
HOOK_FADE = 0.4
# Opus Clip's caption recipe: a word tracker (the spoken word lights up), an AI keyword highlighter in a second
# colour, emoji on the strongest words (one at a time) and a pop as each caption appears. ASS colours are BGR.
TRACKER = "&H00E6FF&"     # #FFE600 yellow: the word being spoken


def use_kit(kit: dict[str, Any] | None) -> None:
    """The brand kit's caption colour (owner 2026-12-23) lights the spoken word of the plain cuts too."""
    global TRACKER
    c = str((kit or {}).get("caption_color") or "")
    if re.fullmatch(r"#[0-9A-Fa-f]{6}", c):
        TRACKER = f"&H{c[5:7]}{c[3:5]}{c[1:3]}&".upper()


KEYWORD = "&H2AF82B&"     # #2BF82A green: the AI's keywords
MIN_FREE_BYTES = 80 * 1024 * 1024  # stop cutting once today's storage allowance has less than this left

OUT_W, OUT_H = 1080, 1920
MIN_CLIP, MAX_CLIP = 30.0, 60.0
# Owner 2026-12-09: clips came out 31-38 s and cut context. A clip now runs on toward 45-60 s, as long as the next
# sentence still fits, and ends on a finished sentence; 30 s stays only the floor.
TARGET_CLIP = 45.0
WINDOW = 15 * 60.0          # transcript sent to the moment finder in 15-minute windows
WINDOW_OVERLAP = 60.0


@dataclass
class Word:
    start: float
    end: float
    text: str


@dataclass
class Line:
    start: float
    end: float
    text: str


@dataclass
class Moment:
    start: float
    end: float
    score: int
    title: str
    hook: str
    reason: str
    grades: dict | None = None


# Opus Clip's own clip counts by video length (help.opus.pro "How many clips can I get"): the count follows the
# video, there is no cap to set. GoClip aims for the top of each band.
def clip_target(minutes: float) -> int:
    for limit, count in ((3, 3), (10, 12), (30, 18), (60, 25), (120, 38)):
        if minutes <= limit:
            return count
    return 45


# ---------------------------------------------------------------- source

def fetch_source(job: dict[str, Any], folder: Path, resolve_r2: Callable[[str], str], call: Callable | None = None) -> tuple[Path, dict]:
    folder.mkdir(parents=True, exist_ok=True)
    upload_key = str(job.get("upload_key") or "").strip()
    if upload_key:
        target = folder / ("source" + (Path(upload_key).suffix or ".mp4"))
        subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(target), resolve_r2(upload_key)], check=True)
        return target, {"title": str(job.get("title") or ""), "creator": ""}
    url = str(job.get("source_url") or "").strip()
    if not url:
        raise ValueError("the job has neither a link nor an upload")
    if own := shared_file(url):                 # their own file on Google Drive or Dropbox
        return fetch_shared(own, folder), {"title": str(job.get("title") or ""), "creator": ""}
    if BY_PART.match(url):                      # a stream: only the picked part ever leaves the site, and nobody is paid for it
        start, end = float(job.get("part_start") or 0), float(job.get("part_end") or 0)
        if end <= start:
            start, end = 0.0, stream_length(url)
            if end > 90 * 60 and call:
                paid = call("POST", "/api/engine/goclip/charge", {"id": job["id"], "seconds": end})      # says no and keeps the length: pasted again, the part is asked
                if not paid.get("ok"):
                    raise RuntimeError(paid.get("error") or "Paste the link again and pick a part of it")
        return fetch_part(url, folder, start, end, 1080 if not os.getenv("GOCLIP_TASK_TOKEN") else 720), {"title": str(job.get("title") or ""), "creator": str(job.get("creator") or ""), "part": [start, end]}
    if not os.environ.get("APIFY_TOKEN", "").strip():
        raise RuntimeError("Links are not switched on here. Upload the video file")
    start, end = float(job.get("part_start") or 0), float(job.get("part_end") or 0)
    if end > start:
        path, origin = apify_download(url, folder, part=(start, end))
        return path, {**origin, "part": [start, end]}
    return apify_download(url, folder)      # links go through Apify only, never cookies (owner 2026-12-24)


from .shared_file import fetch_shared, shared_file  # noqa: E402
from .stream_part import BY_PART, fetch_part, stream_length  # noqa: E402
from ..apify_video import apify_download, picture_height  # noqa: E402  (shared with the engine's model-video reader)


def take_part(source: Path, job: dict[str, Any], folder: Path) -> Path:
    """Only the part of a long video the customer picked (owner 2026-12-25); nothing is encoded again."""
    start, end = float(job.get("part_start") or 0), float(job.get("part_end") or 0)
    if end <= start:
        return source
    part = folder / "part.mkv"                  # takes any codec as it is
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-t", f"{end - start:.2f}", "-i", str(source),
                    "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", str(part)], check=True)
    return part


def plain(error: Exception) -> str:
    """The reason as a person reads it (2 Jan 2027: a command line stood on the page). Our own sentences pass; a machine's never do, they stay in the log."""
    said = str(error).strip()
    if type(error) is RuntimeError and said and not re.search(r"[\[{<\\]|/home/|/tmp/|ffmpeg|ffprobe|curl|Traceback|Errno", said):
        return said
    return "Something went wrong on our side. Press Run again, or upload the video file"


def probe(path: Path) -> dict[str, float]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True).stdout
    data = json.loads(out)
    stream = data["streams"][0]
    num, _, den = str(stream.get("r_frame_rate", "30/1")).partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return {"width": float(stream["width"]), "height": float(stream["height"]),
            "fps": max(1.0, min(fps, 60.0)), "duration": float(data["format"]["duration"])}


# ---------------------------------------------------------------- words

SPEECH_MODEL = os.getenv("GOCLIP_SPEECH_MODEL", "")       # empty: the owner's own clips the big one, a customer's the one in the container
ENGLISH_NEAR = 0.15            # an accent is not another language: English this likely, on English that is written, is English


def spoken_language(model, audio, title: str = "") -> str | None:
    """The language of the whole video, asked at up to 8 places with speech in them. The model's own guess listens to the first 30 seconds only
    and takes an accent for another language (30 Dec 2026, English from Zambia). None = let the model decide."""
    import numpy as np
    span, total = 30 * 16000, len(audio)
    starts = sorted({int(v) for v in np.linspace(0, max(0, total - span), 8)}) if total > span else [0]
    loud = sorted(starts, key=lambda a: -float(np.abs(audio[a:a + span]).mean()))[:8]
    sums: dict[str, float] = {}
    for a in loud:
        try:
            _best, _p, every = model.detect_language(audio[a:a + span])
        except Exception:  # noqa: BLE001 - this place says nothing; the others do
            continue
        for name, p in every:
            sums[name] = sums.get(name, 0.0) + float(p) / len(loud)
    if not sums:
        return None
    best = max(sums, key=sums.get)
    plain = bool(re.search(r"\b(the|and|how|why|what|to|of|with|your|you|is|are|for|on)\b", title, re.I))
    if best != "en" and (sums.get("en", 0) >= sums[best] * 0.6 or plain and sums.get("en", 0) >= ENGLISH_NEAR):
        best = "en"
    print(json.dumps({"goclip_language": best, "heard": {k: round(v, 2) for k, v in sorted(sums.items(), key=lambda e: -e[1])[:4]}}), flush=True)
    return best


# How a written line looks in each language, told to the model at EVERY half minute. Told only at the start, it stopped writing commas and stops after 30 seconds
# and misheard ("when I got my NRC" became "when I bought my mind my NRC"): Tiwonge's podcast, 31 Dec 2026. A language that is not here is read without it.
WRITTEN = {"en": "So, first of all, thank you. I said yes, and then we started. What was it? Okay, let's go.",
           "es": "Bueno, primero que nada, gracias. Dije que sí, y luego empezamos. ¿Qué era? Vale, vamos.",
           "pt": "Bom, antes de tudo, obrigado. Eu disse que sim, e depois começamos. O que era? Certo, vamos.",
           "fr": "Alors, tout d'abord, merci. J'ai dit oui, et puis on a commencé. C'était quoi ? D'accord, allons-y.",
           "de": "Also, zuerst einmal danke. Ich habe ja gesagt, und dann haben wir angefangen. Was war das? Okay, los geht's.",
           "it": "Allora, prima di tutto, grazie. Ho detto di sì, e poi abbiamo iniziato. Che cos'era? Va bene, andiamo."}


def told(title: str, language: str | None) -> str:
    """What the model is told beside the sound: the names in the title, when it is a title and not a file's name, and how a line is written."""
    names = title.strip()[:180]
    names = "" if re.search(r"(?i)\.(mp4|mov|m4v|mkv|webm)$", names) or " " not in names else f"{names}. "
    return (names + WRITTEN.get(language or "", "")).strip()


def transcribe(source: Path, folder: Path, model_name: str = "", title: str = "") -> list[Word]:
    # ffmpeg hands the sound over as 16 kHz mono samples, so faster-whisper never opens the file itself (its own
    # file reader broke on the new PyAV: "open() got an unexpected keyword argument 'metadata_errors'")
    import numpy as np
    from faster_whisper import WhisperModel

    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000",
                          "-f", "f32le", "-"], check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32).copy()
    model_name = model_name or SPEECH_MODEL or ("small" if os.getenv("GOCLIP_TASK_TOKEN") else "large-v3-turbo")
    threads = os.cpu_count() or 4
    big = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8", cpu_threads=threads)
    # tried on English from Zambia (30 Dec 2026): the small model said Swahili at 84%, the big one English at 99.9%. The big one always names the
    # language; it writes the words too, except a customer's long video, where the small one is told which language it hears
    language = spoken_language(big, audio, title)
    model = big if model_name == "large-v3-turbo" or len(audio) < 20 * 60 * 16000 else WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=threads)
    segments, _info = model.transcribe(audio, word_timestamps=True, vad_filter=True, beam_size=5, language=language,
                                       hotwords=told(title, language) or None, condition_on_previous_text=False)
    words: list[Word] = []
    for seg in segments:
        for w in seg.words or []:
            token = w.word.strip()
            if not token:
                continue
            # whisper splits numbers ("$10" ",000", "50" "%"): the pieces join the word before, so a caption
            # never shows ",000 TO PURSUE"
            if words and (re.match(r"^[,.]\d", token) or token in {"%", "k", "K"}) and re.search(r"\d$", words[-1].text):
                words[-1] = Word(words[-1].start, float(w.end), words[-1].text + token)
                continue
            words.append(Word(float(w.start), float(w.end), token))
    if not words:
        raise RuntimeError("no speech was found in the video")
    if language == "en":                      # he says "I", never "i"
        words = [Word(w.start, w.end, re.sub(r"^i(?=$|['\u2019])", "I", w.text)) for w in words]
    return words


def lines_from(words: list[Word], max_words: int = 22) -> list[Line]:
    """Sentences (or breaths): the units a clip may start and end on."""
    lines: list[Line] = []
    bucket: list[Word] = []
    for i, w in enumerate(words):
        bucket.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt.start - w.end) if nxt else 99.0
        if re.search(r"[.!?]$", w.text) or gap > 0.8 or len(bucket) >= max_words or nxt is None:
            lines.append(Line(bucket[0].start, bucket[-1].end, " ".join(x.text for x in bucket)))
            bucket = []
    return lines


# ---------------------------------------------------------------- moments

def windows(lines: list[Line]) -> list[list[Line]]:
    if not lines:
        return []
    out, start, end_all = [], lines[0].start, lines[-1].end
    while start < end_all:
        chunk = [ln for ln in lines if ln.start >= start and ln.start < start + WINDOW]
        if chunk:
            out.append(chunk)
        start += WINDOW - WINDOW_OVERLAP
    return out


def snap(moment_start: float, moment_end: float, lines: list[Line]) -> tuple[float, float] | None:
    """Start on a sentence start, end on a sentence end, 30-60 s long."""
    if not lines:
        return None
    first = min(range(len(lines)), key=lambda i: abs(lines[i].start - moment_start))
    start = lines[first].start
    last = first
    while last + 1 < len(lines) and lines[last].end < moment_end - 0.3:
        last += 1
    while lines[last].end - start < MIN_CLIP and last + 1 < len(lines):
        last += 1
    while lines[last].end - start > MAX_CLIP and last > first:
        last -= 1
    # keep the thought going: on toward 45 s, then on to a finished sentence, never past 60 s
    while (last + 1 < len(lines) and lines[last].end - start < TARGET_CLIP
           and lines[last + 1].end - start <= MAX_CLIP):
        last += 1
    probe_last = last
    while (not re.search(r"[.!?]$", lines[probe_last].text) and probe_last + 1 < len(lines)
           and lines[probe_last + 1].end - start <= MAX_CLIP):
        probe_last += 1
    if re.search(r"[.!?]$", lines[probe_last].text):
        last = probe_last
    end = lines[last].end
    if end - start > MAX_CLIP:  # one very long sentence: cut on the word boundary nearest 60 s
        end = start + MAX_CLIP
    if end - start < MIN_CLIP:
        return None
    return round(max(0.0, start - 0.15), 2), round(end + 0.25, 2)


def pick(candidates: list[Moment], lines: list[Line], max_clips: int, min_score: int = 0) -> list[Moment]:
    chosen: list[Moment] = []
    for m in sorted(candidates, key=lambda c: c.score, reverse=True):
        if m.score < min_score:
            break
        span = snap(m.start, m.end, lines)
        if not span:
            continue
        s, e = span
        if any(min(e, c.end) - max(s, c.start) > 0.3 * (e - s) for c in chosen):
            continue
        chosen.append(Moment(s, e, m.score, m.title, m.hook, m.reason, m.grades))
        if len(chosen) >= max_clips:
            break
    return sorted(chosen, key=lambda c: c.start)


def parse_moments(payload: Any) -> list[Moment]:
    items = payload.get("moments", []) if isinstance(payload, dict) else payload
    out = []
    for it in items or []:
        try:
            s, e = float(it["start"]), float(it["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if e <= s:
            continue
        # Opus Clip's Virality Score: 0-99 from Hook, Flow, Value and Trend
        grades = {}
        for part in ("hook", "flow", "value", "trend"):
            try:
                grades[part] = max(0, min(99, int(float(it.get(part)))))
            except (TypeError, ValueError):
                pass
        if len(grades) == 4:
            score = round(sum(grades.values()) / 4)
        else:
            try:
                score = int(float(it.get("score", 0)))
            except (TypeError, ValueError):
                score = 0
        out.append(Moment(s, e, max(0, min(99, score)), str(it.get("title", ""))[:90], str(it.get("hook_line") or "")[:200],
                          str(it.get("reason", ""))[:240], grades or None))
    return out


# ---------------------------------------------------------------- faces and the cut

def face_samples(segment: Path, info: dict[str, float], every: float = 0.2) -> list[tuple[float, float, float] | None]:
    """The speaker's face every `every` seconds as (centre x, centre y, height) in source pixels, None where no face.
    The speaker is the face that stays put across the clip (a presenter card, the host), not the biggest face of the
    moment (a puppet or a guest shown for a second)."""
    return main_track(all_faces(segment, info, every), int(info["width"]))


def main_track(samples: list[list[tuple[float, float, float]]], w: int) -> list[tuple[float, float, float] | None]:
    flat = [f for faces in samples for f in faces]
    if not flat:
        return [None] * len(samples)
    near = lambda a, b: abs(a[0] - b[0]) < 0.12 * w and abs(a[1] - b[1]) < 0.12 * w
    # the anchor: the place a face is seen in the most samples (ties go to the bigger face)
    anchor = max(flat, key=lambda f: (sum(any(near(f, g) for g in faces) for faces in samples), f[2]))
    out: list[tuple[float, float, float] | None] = []
    for faces in samples:
        close = [f for f in faces if near(f, anchor)]
        out.append(max(close, key=lambda f: f[2]) if close else None)
    return out


def all_faces(segment: Path, info: dict[str, float], every: float = 0.2) -> list[list[tuple[float, float, float]]]:
    """Every face every `every` seconds as (centre x, centre y, height) in source pixels."""
    import cv2

    cap = cv2.VideoCapture(str(segment))
    w, h = int(info["width"]), int(info["height"])
    scale = 640.0 / w if w > 640 else 1.0
    dw, dh = int(w * scale), int(h * scale)
    det = cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (dw, dh), 0.6, 0.3, 5000)
    step = max(1, int(round(info["fps"] * every)))
    raw: list[list[tuple[float, float, float]]] = []
    i = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % step == 0:
            ok, frame = cap.retrieve()
            found = []
            if ok:
                small = cv2.resize(frame, (dw, dh)) if scale != 1.0 else frame
                _, faces = det.detect(small)
                for f in (faces if faces is not None else []):
                    found.append(((f[0] + f[2] / 2) / scale, (f[1] + f[3] / 2) / scale, f[3] / scale))
            raw.append(found)
        i += 1
    cap.release()
    return raw


def _camera(targets: list[float], span: float) -> list[float]:
    """A camera operator: hold still inside a dead zone, ease toward the target, jump on a cut."""
    path, cam = [], targets[0]
    for target in targets:
        delta = target - cam
        if abs(delta) > 0.45 * span:
            cam = target
        elif abs(delta) > 0.08 * span:
            cam += delta * 0.25
        path.append(cam)
    return path


def source_cuts(video: Path) -> tuple[list[int], int]:
    """The first frame of every shot of the source, and how many frames there are."""
    import cv2
    import numpy as np
    cap, was, cuts, n = cv2.VideoCapture(str(video)), None, [0], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        tiny = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_AREA).astype(np.float32).mean(axis=2)
        if was is not None and (np.abs(tiny - was).mean() > 26 or tiny.std() > 4 and np.corrcoef(tiny.ravel(), was.ravel())[0, 1] < .5):
            cuts.append(n)
        was = tiny; n += 1
    cap.release()
    return cuts, n


def shot_path(xs: list[float], cuts: list[int], frames: int, step: float, span: float) -> list[float]:
    """The camera for every frame. Each shot of the source starts its own path: it never slides from one man to the next over a cut."""
    import math

    import numpy as np
    out: list[float] = []
    for k, a in enumerate(cuts):
        z = cuts[k + 1] if k + 1 < len(cuts) else frames
        first = min(math.ceil(a / step), len(xs) - 1)
        last = max(first, min(math.ceil(z / step) - 1, len(xs) - 1))
        path = _camera(xs[first:last + 1], span)
        out += list(np.interp(np.arange(a, z) / step, np.arange(first, last + 1), path))
    return out


def _filled(raw: list[tuple[float, float, float] | None], default: tuple[float, float, float]):
    known = [f for f in raw if f is not None]
    if not known:
        return [default] * max(1, len(raw))
    out, last = [], known[0]
    for f in raw:
        last = f if f is not None else last
        out.append(last)
    return out


def face_track(segment: Path, info: dict[str, float], every: float = 0.2) -> list[float]:
    """Centre x of the main face (source pixels) every `every` seconds, smoothed like a camera operator would."""
    w, h = int(info["width"]), int(info["height"])
    filled = _filled(face_samples(segment, info, every), (w / 2, h / 2, h))
    return _camera([f[0] for f in filled], h * 9 / 16)


# Owner 2026-12-12: a presenter in a corner card or a screen recording lost its content to the face crop (the Part 3
# clips showed an empty panel and Goli's card). Like Opus Clip, the layout follows the source:
#   face  - one person fills the frame: the 9:16 crop follows the face (talking heads, TJR);
#   split - the face is small (corner card, wide shot): the whole frame on top, the speaker cropped below,
#           the captions between them, never on a face;
#   fit   - no face (screen recording, slides): the whole frame across the width, captions under it.
SMALL_FACE = 0.10          # face height / frame height under this = a wide shot: the speaker is not the frame
CARD_FACE = 0.30           # under this and well off centre = a presenter card in a corner
CONTENT_TOP = 250          # split/fit: the whole frame, 1080 x 608, under the phone's top bar
SPEAKER_TOP, SPEAKER_H = 1080, 620
SAFE_W = 920               # widest caption line (px of 1080): words never leave the frame


def choose_layout(raw: list[tuple[float, float, float] | None], w: int, h: int) -> str:
    known = [f for f in raw if f is not None]
    if len(known) < max(2, 0.3 * len(raw)):
        return "fit"
    mid = len(known) // 2
    size = sorted(f[2] for f in known)[mid]
    off = sorted(abs(f[0] - w / 2) for f in known)[mid]
    # a corner card (the face well off centre and not filling the frame) or a wide shot (a tiny face)
    if (size < CARD_FACE * h and off > 0.25 * w) or size < SMALL_FACE * h:
        return "split"
    return "face"


def speaker_path(raw, w: int, h: int) -> list[tuple[int, int, int, int]]:
    """Split layout: the speaker crop (x, y, width, height) per sample, eased like a camera, the head in the top third."""
    filled = _filled(raw, (w / 2, h / 2, h * 0.1))
    sizes = sorted(f[2] for f in filled)
    fh = sizes[len(sizes) // 2]
    ch = int(min(h, max(fh * 3.0, h * 0.22)))
    cw = int(min(w, ch * OUT_W / SPEAKER_H))
    ch = int(cw * SPEAKER_H / OUT_W)
    xs = _camera([f[0] for f in filled], cw)
    ys = _camera([f[1] for f in filled], ch)
    out = []
    for cx, cy in zip(xs, ys):
        # centred on the speaker: near an edge the window narrows evenly instead of sliding (a corner card stays in
        # the middle of its panel), the backdrop fills the sides
        half = int(min(cw / 2, cx, w - cx))
        y = int(min(max(cy - ch * 0.4, 0), h - ch))
        out.append((int(cx) - half, y, 2 * half, ch))
    return out


def backdrop(frame):
    """The frame blurred and darkened to fill the 9:16 canvas behind split and fit layouts (drawn at quarter size)."""
    import cv2

    fh, fw = frame.shape[:2]
    s = max(OUT_W / 4 / fw, OUT_H / 4 / fh)
    small = cv2.resize(frame, (max(1, int(fw * s)), max(1, int(fh * s))), interpolation=cv2.INTER_AREA)
    y0, x0 = (small.shape[0] - OUT_H // 4) // 2, (small.shape[1] - OUT_W // 4) // 2
    small = small[y0:y0 + OUT_H // 4, x0:x0 + OUT_W // 4]
    small = cv2.GaussianBlur(small, (0, 0), 6)
    small = cv2.convertScaleAbs(small, alpha=0.45)
    return cv2.resize(small, (OUT_W, OUT_H), interpolation=cv2.INTER_LINEAR)


def caption_margin(layout: str) -> int:
    """MarginV of the captions (bottom of the line from the frame bottom) for each layout."""
    return {"split": OUT_H - (SPEAKER_TOP - 50), "fit": OUT_H - 1150}.get(layout, 560)


def ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _bare(text: str) -> str:
    return re.sub(r"[^\w']", "", text).casefold()


def captions_ass(words: list[Word], offset: float, length: float, path: Path, keywords: list[str] | None = None,
                 margin_v: int = 560) -> None:
    """Opus-style captions: 1-3 words at a time in heavy white capitals, the spoken word in yellow, the AI's keywords
    in green, each caption popping in."""
    keys = {_bare(k) for kw in (keywords or []) for k in str(kw).split() if len(_bare(k)) > 2}
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Cap,{FONT_NAME},110,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,8,2,2,70,70,{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    inside = [Word(w.start - offset, w.end - offset, w.text) for w in words
              if w.end > offset and w.start < offset + length]
    groups: list[list[Word]] = []
    for w in inside:
        g = groups[-1] if groups else None
        if (g and len(g) < 3 and w.start - g[-1].end < 0.5 and not re.search(r"[.!?,]$", g[-1].text)
                and sum(len(x.text) for x in g) + len(w.text) <= 12):
            g.append(w)
        else:
            groups.append([w])
    events = []
    for gi, g in enumerate(groups):
        g_end = groups[gi + 1][0].start if gi + 1 < len(groups) else g[-1].end + 0.4
        g_end = min(g_end, g[-1].end + 0.6)
        for wi, w in enumerate(g):
            start = w.start if wi else g[0].start
            end = g[wi + 1].start if wi + 1 < len(g) else g_end
            if end <= start:
                continue
            parts = []
            for xi, x in enumerate(g):
                word = clean_word(re.sub(r"[{}\\]", "", x.text)).upper()
                key = _bare(x.text) in keys
                if xi == wi:
                    parts.append("{\\c" + TRACKER + "}" + word + "{\\c&HFFFFFF&}")
                elif key:
                    parts.append("{\\c" + KEYWORD + "}" + word + "{\\c&HFFFFFF&}")
                else:
                    parts.append(word)
            pop = "{\\fscx70\\fscy70\\t(0,90,\\fscx108\\fscy108)\\t(90,150,\\fscx100\\fscy100)}" if wi == 0 else ""
            fit = _caption_size(" ".join(x.text.upper() for x in g))
            size = "{\\fs%d}" % fit if fit < 110 else ""
            events.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{size}{pop}{' '.join(parts)}")
    path.write_text(head + "\n".join(events) + "\n", encoding="utf-8")


SWEAR = re.compile(r"(?i)\b(f+u+c+k\w*|motherf\w*|shit\w*|bullshit|bitch\w*|asshole\w*|dick\w*|pussy|cunt\w*|bastard\w*|damn\w*|nigg\w*)\b")


def clean_word(word: str) -> str:
    """Swear words keep their first letter (owner 2026-12-12: a TJR clip burned 'FUCKING' on screen; platforms limit
    reach for on-screen profanity)."""
    return SWEAR.sub(lambda m: m.group(0)[0] + "*" * (len(m.group(0)) - 1), word)


def _caption_size(text: str, size: int = 110) -> int:
    """The caption's font size so the line (outline included, popped to 108%) stays inside SAFE_W."""
    from PIL import ImageFont

    try:
        font = ImageFont.truetype(str(FONT_DIR / "Poppins-ExtraBold.ttf"), size)
    except OSError:
        return size
    width = font.getlength(text) * 1.08 + 16
    return size if width <= SAFE_W else max(48, int(size * SAFE_W / width))


def emoji_cues(words: list[Word], offset: float, length: float, pairs: list[dict] | None) -> list[tuple[float, float, str]]:
    """Opus-style emoji: at most one on screen, on the first time its word is spoken, held 1.2 s, never closer than
    2.5 s to the last one."""
    cues: list[tuple[float, float, str]] = []
    wanted = [(_bare(str(p.get("word", ""))), str(p.get("emoji", "")).strip()) for p in (pairs or [])]
    wanted = [(w, e) for w, e in wanted if w and e]
    used: set[str] = set()
    for w in words:
        t = w.start - offset
        if t < 0 or t > length - 0.5:
            continue
        for word, emoji in wanted:
            if word in used or _bare(w.text) != word:
                continue
            if cues and t - cues[-1][0] < 2.5:
                continue
            cues.append((t, min(t + 1.2, length), emoji))
            used.add(word)
    return cues


def emoji_image(emoji: str, size: int = 150):
    """The emoji as a BGRA picture from Noto Color Emoji (OFL licence); None when the font has no picture for it."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    if not EMOJI_FONT.exists():
        return None
    try:
        font = ImageFont.truetype(str(EMOJI_FONT), 109)
    except OSError:
        return None
    canvas = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(canvas).text((80, 80), emoji, font=font, embedded_color=True, anchor="mm")
    box = canvas.getbbox()
    if not box:
        return None
    img = canvas.crop(box)
    img = img.resize((size, max(1, round(img.height * size / img.width))), Image.LANCZOS)
    arr = np.array(img)
    return arr[:, :, [2, 1, 0, 3]]


def hook_text_on() -> bool:
    """The hook headline on the video: config/edit-engine.json goclip.hook_text (off until the owner approves the stills)."""
    try:
        cfg = json.loads((ROOT / "config" / "edit-engine.json").read_text())
    except (OSError, ValueError):
        return False
    return bool((cfg.get("goclip") or {}).get("hook_text"))


def hook_lines(text: str, font, max_w: int = HOOK_MAX_W) -> list[str]:
    """Breaks the hook into 1-3 balanced lines (the way clippers break them by hand: even lines, no orphan word)."""
    words = text.split()
    if not words:
        return []
    width = lambda s: font.getlength(s)
    best = [text]
    for count in (1, 2, 3):
        if count > len(words):
            break
        # the most even split into `count` lines
        target = width(text) / count
        lines, line = [], []
        for w in words:
            if line and width(" ".join(line + [w])) > target * 1.12 and len(lines) < count - 1:
                lines.append(" ".join(line)); line = []
            line.append(w)
        lines.append(" ".join(line))
        best = lines
        if max(width(l) for l in lines) <= max_w:
            return lines
    return best


def hook_card(text: str, width: int = OUT_W):
    """The hook headline as a BGRA picture: ONE white rounded block, its lines broken evenly and centred, dark words
    (owner 2026-12-12: one text layer, not a box per line; never wider than the safe frame). Poppins SemiBold (OFL)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    text = " ".join(str(text or "").split())
    if not text:
        return None
    size = 70
    font = ImageFont.truetype(str(HOOK_FONT), size)
    lines = hook_lines(text, font)
    while size > 44 and max(font.getlength(l) for l in lines) > HOOK_MAX_W:
        size -= 4
        font = ImageFont.truetype(str(HOOK_FONT), size)
        lines = hook_lines(text, font)
    pad_x, pad_y, radius = int(size * 0.55), int(size * 0.38), int(size * 0.34)
    asc, desc = font.getmetrics()
    line_h = int((asc + desc) * 1.08)
    block_w = int(max(font.getlength(l) for l in lines)) + 2 * pad_x
    block_h = line_h * len(lines) + 2 * pad_y
    img = Image.new("RGBA", (width, block_h + 8), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    x0 = (width - block_w) // 2
    draw.rounded_rectangle((x0, 4, x0 + block_w, 4 + block_h), radius=radius, fill=(255, 255, 255, 255))
    for i, line in enumerate(lines):
        draw.text((width / 2, 4 + pad_y + i * line_h + asc), line, font=font, fill=(18, 18, 18, 255), anchor="ms")
    arr = np.array(img)
    return arr[:, :, [2, 1, 0, 3]]


HOOK_IN = 0.3


def hook_motion(t: float) -> tuple[float, float, int]:
    """The hook's motion at time t: (opacity, scale, y offset). It drops in and settles (0.3 s, eased), holds, then
    fades off at HOOK_SHOW."""
    if t < HOOK_IN:
        k = t / HOOK_IN
        e = 1 - (1 - k) ** 3
        return min(1.0, k * 2), 0.86 + 0.14 * e, int(-30 * (1 - e))
    return hook_opacity(t), 1.0, 0


def hook_opacity(t: float) -> float:
    """How much of the hook shows at time t: whole for HOOK_SHOW seconds, then a HOOK_FADE fade out."""
    if t <= HOOK_SHOW:
        return 1.0
    return max(0.0, 1.0 - (t - HOOK_SHOW) / HOOK_FADE)


def paste_top(frame, art, top: int = HOOK_Y, opacity: float = 1.0) -> None:
    """Pastes a full-width BGRA picture with its top at `top`."""
    if opacity <= 0:
        return
    h = min(art.shape[0], frame.shape[0] - top)
    a = art[:h]
    alpha = a[:, :, 3:4] / 255.0 * opacity
    region = frame[top:top + h, :a.shape[1]]
    frame[top:top + h, :a.shape[1]] = (region * (1 - alpha) + a[:, :, :3] * alpha).astype(frame.dtype)


def hook_top(art_h: int, face_band: tuple[int, int] | None) -> int:
    """Where the hook block goes: HOOK_Y, unless the speaker's face is there in the first seconds (a selfie video's face
    sits high). Then just under the chin, above the captions; else just above the head; never over the face."""
    if not face_band:
        return HOOK_Y
    top, bottom = face_band
    if HOOK_Y + art_h <= top or HOOK_Y >= bottom:
        return HOOK_Y
    below = bottom + 30
    if below + art_h <= CAPTION_CEILING:
        return below
    above = top - art_h - 20
    return above if above >= 230 else min(below, CAPTION_CEILING - art_h)


CAPTION_CEILING = 1245      # captions (face layout) start about here (110 px line, bottom at 1360)


def paste_hook(frame, art, t: float, top: int = HOOK_Y) -> None:
    """The hook block at time t with its motion (drop in, settle, fade), scaled about its own centre."""
    import cv2

    opacity, scale, dy = hook_motion(t)
    if opacity <= 0:
        return
    if abs(scale - 1.0) > 0.005:
        h0 = art.shape[0]
        a = cv2.resize(art, (max(1, int(art.shape[1] * scale)), max(1, int(h0 * scale))), interpolation=cv2.INTER_AREA)
        pad = (art.shape[1] - a.shape[1]) // 2
        full = __import__("numpy").zeros((a.shape[0], art.shape[1], 4), dtype=art.dtype)
        full[:, pad:pad + a.shape[1]] = a
        art, top = full, top + (h0 - a.shape[0]) // 2
    paste_top(frame, art, max(0, top + dy), opacity)


def _paste(frame, art, cx: int, cy: int, scale: float) -> None:
    import cv2

    if scale <= 0.05:
        return
    a = cv2.resize(art, (max(1, int(art.shape[1] * scale)), max(1, int(art.shape[0] * scale))))
    y0, x0 = cy - a.shape[0] // 2, cx - a.shape[1] // 2
    y1, x1 = y0 + a.shape[0], x0 + a.shape[1]
    if y0 < 0 or x0 < 0 or y1 > frame.shape[0] or x1 > frame.shape[1]:
        return
    alpha = a[:, :, 3:4] / 255.0
    frame[y0:y1, x0:x1] = (frame[y0:y1, x0:x1] * (1 - alpha) + a[:, :, :3] * alpha).astype(frame.dtype)


def clean_path(video: Path) -> Path:
    return video.with_name(video.stem + "-src.mp4")


def edit_sheet(words: list[Word], m: Moment, meta: dict[str, Any], job: dict[str, Any], origin: dict[str, Any]) -> dict[str, Any]:
    """What the pro editor is told about a clip: its words timed from the clip's own 0, the hook and the campaign rules."""
    try:
        rules = json.loads(job.get("rules") or "{}")
    except (TypeError, ValueError):
        rules = {}
    return {"duration": round(m.end - m.start, 3), "creator": job.get("creator") or origin.get("creator", ""),
            "source_title": origin.get("title", ""), "source_url": "" if shared_file(job.get("source_url", "")) else job.get("source_url", ""),
            "hook_text": meta.get("hook_text", ""), "title": meta.get("title", ""), "keywords": meta.get("keywords") or [],
            "rules": rules,
            "words": [{"start": round(max(0.0, w.start - m.start), 3), "end": round(min(m.end, w.end) - m.start, 3),
                       "text": clean_word(w.text)} for w in words if m.start <= w.start < m.end]}


def render_clip(source: Path, info: dict[str, float], moment: Moment, words: list[Word], folder: Path,
                index: int, keywords: list[str] | None = None, emojis: list[dict] | None = None,
                hook: str = "", keep: bool = False, plain: bool = False) -> tuple[Path, Path]:
    """`plain`: the cut as it was filmed, no repair and no light: shown in under a minute while the rest is made."""
    import cv2
    import numpy as np

    folder.mkdir(parents=True, exist_ok=True)
    length = moment.end - moment.start
    segment = folder / f"seg{index}.mp4"
    # exact cut first (re-encoded), so frames and sound stay in sync for the crop pass
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{moment.start:.2f}", "-i", str(source),
                    "-t", f"{length:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                    "-c:a", "aac", "-b:a", "192k", str(segment)], check=True)
    better = folder / f"sharp{index}.mp4"
    try:                                    # a 360p source is repaired first (sharp.py)
        from .sharp import sharpen
        if not plain and sharpen(segment, better):
            better.replace(segment)
    except Exception as error:  # noqa: BLE001 - soft is better than nothing
        print(json.dumps({"goclip_sharp": "not used", "error": str(error)[:200]}), flush=True)
    finally:
        better.unlink(missing_ok=True)
    lit = folder / f"lit{index}.mp4"
    try:                                    # the light corrected like in Lightroom (light.py); what it cannot read stays as it was filmed
        from .light import light
        if not plain and light(segment, lit):
            lit.replace(segment)
    except Exception as error:  # noqa: BLE001 - a clip is never lost to its light
        print(json.dumps({"goclip_light": "not used", "error": str(error)[:200]}), flush=True)
    finally:
        lit.unlink(missing_ok=True)
    seg_info = probe(segment)
    w, h, fps = int(seg_info["width"]), int(seg_info["height"]), seg_info["fps"]
    vertical = w / h <= 9 / 16 + 0.01
    every = 0.2
    layout = "vertical"
    face_band = None
    if not vertical:
        raw = face_samples(segment, seg_info, every)
        layout = choose_layout(raw, w, h)
        if layout == "face":
            filled = _filled(raw, (w / 2, h / 2, h))
            path = shot_path([f[0] for f in filled], *source_cuts(segment), every * fps, h * 9 / 16)
            crop_w = int(round(h * 9 / 16)) // 2 * 2
            early = [f for f in raw[:int((HOOK_SHOW + HOOK_FADE) / every) + 1] if f is not None]
            if early:
                k_out = OUT_H / h
                face_band = (int(min(f[1] - 0.9 * f[2] for f in early) * k_out),
                             int(max(f[1] + 0.7 * f[2] for f in early) * k_out))
        elif layout == "split":
            spk = speaker_path(raw, w, h)
    print(f"GOCLIP_LAYOUT clip {index}: {layout}", flush=True)
    ass = folder / f"cap{index}.ass"
    captions_ass(words, moment.start, length, ass, keywords, margin_v=caption_margin(layout))
    cues = [(a, b, art) for a, b, e in emoji_cues(words, moment.start, length, emojis)
            if (art := emoji_image(e)) is not None] if layout in ("face", "vertical", "fit") else []
    emoji_y = 1500 if layout == "fit" else 1160
    headline = hook_card(hook) if hook else None
    hook_y = hook_top(headline.shape[0], face_band) if headline is not None else HOOK_Y
    out = folder / f"goclip-{index:02d}.mp4"
    sub = f"subtitles={ass.as_posix()}:fontsdir={FONT_DIR.as_posix()}"
    encode = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", f"{fps:.3f}",
              "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-map_metadata", "-1", str(out)]
    if vertical:  # already vertical: fit and centre, nothing cropped
        sc = min(OUT_W / w, OUT_H / h)
        fit_w, fit_h = int(w * sc) // 2 * 2, int(h * sc) // 2 * 2
    content_h = int(round(h * OUT_W / w)) // 2 * 2
    proc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}",
         "-r", f"{fps:.3f}", "-i", "-", "-i", str(segment), "-map", "0:v", "-map", "1:a?", "-vf", sub,
         "-shortest", *encode], stdin=subprocess.PIPE)
    # the same picture without captions, emoji or hook: what "Edit like a pro" works from (owner 2026-12-22)
    clean = None if plain else subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}",
         "-r", f"{fps:.3f}", "-i", "-", "-i", str(segment), "-map", "0:v", "-map", "1:a?", "-shortest",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", "-map_metadata", "-1", str(clean_path(out))], stdin=subprocess.PIPE)
    cap = cv2.VideoCapture(str(segment))
    n = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = n / fps
        k = t / every
        if layout == "vertical":
            canvas = np.zeros((OUT_H, OUT_W, 3), dtype=np.uint8)
            y0, x0 = (OUT_H - fit_h) // 2, (OUT_W - fit_w) // 2
            canvas[y0:y0 + fit_h, x0:x0 + fit_w] = cv2.resize(frame, (fit_w, fit_h), interpolation=cv2.INTER_CUBIC)
        elif layout == "face":
            centre = path[min(n, len(path) - 1)]
            x = int(round(min(max(centre - crop_w / 2, 0), w - crop_w)))
            canvas = cv2.resize(frame[:, x:x + crop_w], (OUT_W, OUT_H), interpolation=cv2.INTER_CUBIC)
        else:
            canvas = backdrop(frame)
            top = CONTENT_TOP if layout == "split" else 400
            canvas[top:top + content_h] = cv2.resize(frame, (OUT_W, content_h), interpolation=cv2.INTER_AREA)
            if layout == "split":
                sx, sy, sw, sh = spk[min(int(round(k)), len(spk) - 1)]
                pw = min(OUT_W, int(sw * SPEAKER_H / sh)) // 2 * 2
                px = (OUT_W - pw) // 2
                canvas[SPEAKER_TOP:SPEAKER_TOP + SPEAKER_H, px:px + pw] = cv2.resize(
                    frame[sy:sy + sh, sx:sx + sw], (pw, SPEAKER_H), interpolation=cv2.INTER_CUBIC)
        if clean:
            clean.stdin.write(canvas.tobytes())
        for a, b, art in cues:  # the emoji pops in just above the captions
            if a <= t < b:
                age = t - a
                scale = min(1.0, age / 0.12) * (1.12 if age < 0.2 else 1.0) * (min(1.0, (b - t) / 0.1))
                _paste(canvas, art, OUT_W // 2, emoji_y, scale)
        if headline is not None:  # the hook: drops in, holds 3 s, fades off
            paste_hook(canvas, headline, t, hook_y)
        proc.stdin.write(canvas.tobytes())
        n += 1
    cap.release()
    proc.stdin.close()
    if clean:
        clean.stdin.close()
    if clean and clean.wait() != 0:
        raise RuntimeError(f"clip {index} (clean copy) failed to encode")
    if proc.wait() != 0:
        raise RuntimeError(f"clip {index} failed to encode")
    thumb = folder / f"goclip-{index:02d}.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.0", "-i", str(out), "-frames:v", "1",
                    "-vf", "scale=540:-2", "-q:v", "4", str(thumb)], check=True)
    if not keep:
        segment.unlink(missing_ok=True)
    return out, thumb


def row(m: Moment, meta: dict[str, Any], clip_text: str) -> dict[str, Any]:
    """What Studio is told about a clip, the same for its first look and its finished cut."""
    return {"start": m.start, "end": m.end, "duration": round(m.end - m.start, 2), "score": m.score, "title": meta.get("title") or m.title, "hook": m.hook,
            "reason": m.reason, "grades": m.grades or {}, "meta": meta, "transcript": clip_text}


def wide_path(video: Path) -> Path:
    return video.with_name(video.stem + "-wide.mp4")


def shared_screen(segment: Path, wide: Path, seen: dict | None = None, voice: bool = True, source_h: float = 0) -> dict:
    """Every clip (owner 2026-12-30): the uncropped picture kept for the edit, and who talks where in it (stage.py); {} for a vertical source."""
    from .stage import camera
    try:
        info = probe(segment)
        if info["width"] / info["height"] < 1.2:
            return {}
        where = camera(segment, seen, voice)
        if 0 < source_h < info["height"]:      # a small source, repaired: the card stands further back from the face (screen.tsx aim), so it stays clean
            where["low"] = int(source_h)
        # 30 pictures a second like the edit, and a key picture often, so every frame is found at once
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(segment), "-an", "-r", "30", "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-g", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(wide)], check=True)
        return where
    except Exception as error:  # noqa: BLE001 - the vertical cut is there already
        print(json.dumps({"shared_screen": "not used", "error": str(error)[:200]}), flush=True)
        wide.unlink(missing_ok=True)
        return {}


def talker_frames(segment: Path, clean: Path, source: Path | None = None, start: float = 0.0, seen: dict | None = None, cards: bool = True) -> list[dict]:
    """Starter (cards False) and Pro: the clean copy framed by who is talking (talkers.py); [] when there is nobody to follow, and the clean copy stays as it was."""
    from .talkers import frame
    framed = clean.with_name(clean.stem + "-framed.mp4")
    try:
        info = probe(segment)
        frames = frame(segment, framed, source, start, seen, cards) if info["width"] / info["height"] > 1.2 else []
        if any(f["kind"] != "wide" for f in frames):
            framed.replace(clean)
            return frames
    except Exception as error:  # noqa: BLE001 - the ordinary crop is there already
        print(json.dumps({"talkers": "not used", "error": str(error)[:200]}), flush=True)
    finally:
        framed.unlink(missing_ok=True); segment.unlink(missing_ok=True)
    return []


def free_tag(video: Path, job: dict) -> None:
    if job.get("tag"):                  # the free plan's small "Made with GoClip"
        from .pro_edit import FREE_TAG, brand
        brand(video, video.with_name(video.stem + "-tag.mp4"), FREE_TAG).replace(video)


PIECE = 80 * 1024 * 1024         # one request to Studio carries less than 100 MB


def _send(store, path: Path, key: str, kind: str) -> None:
    subprocess.run(["curl", "-sSf", "--retry", "3", "-X", "PUT", "-H", f"Content-Type: {kind}", "--data-binary", f"@{path}", store._presign("PUT", key, 3600)], check=True, capture_output=True)


def put_source(store, source: Path, cache: str) -> None:
    """The video in pieces, for the machines that make its clips ready; Studio deletes it after the last edit."""
    size, piece = source.stat().st_size, source.with_name("piece.bin")
    with source.open("rb") as file:
        for k in range((size + PIECE - 1) // PIECE):
            piece.write_bytes(file.read(PIECE))
            _send(store, piece, f"{cache}/part-{k:03d}", "application/octet-stream")
    piece.write_text(json.dumps({"parts": (size + PIECE - 1) // PIECE, "bytes": size}), encoding="utf-8")
    _send(store, piece, f"{cache}/parts.json", "application/json")
    piece.unlink()


def ready_clip(job: dict, source: Path, info: dict, i: int, m: Moment, words: list[Word], meta: dict, origin: dict, clips_dir: Path, store) -> dict:
    """One clip made ready for its edit: a small source repaired, the light corrected, who talks and where. Its files are stored; what Studio is told comes back."""
    mine, tier = not job.get("owner_id"), str(job.get("tier") or "free")          # mine: the owner's own clips, directed by Claude
    video, thumb = render_clip(source, info, m, words, clips_dir, i, meta.get("keywords"), meta.get("emojis"),
                               meta.get("hook_text", "") if hook_text_on() else "", keep=True)
    clean = clean_path(video)
    segment, faces = clips_dir / f"seg{i}.mp4", None
    try:
        from .talkers import read
        faces = read(segment)
    except Exception as error:  # noqa: BLE001 - the ordinary crop is there already
        print(json.dumps({"faces": "not read", "error": str(error)[:200]}), flush=True)
    seen = shared_screen(segment, wide_path(video), faces, mine or tier != "free", info["height"]) if faces else {}
    frames = talker_frames(segment, clean, source, m.start, faces, tier == "pro") if faces and not mine and tier in ("starter", "pro") else []
    segment.unlink(missing_ok=True)
    free_tag(video, job)
    sheet = clips_dir / f"goclip-{i:02d}-edit.json"
    sheet.write_text(json.dumps({**edit_sheet(words, m, meta, job, origin), **({"camera": seen} if seen else {}), **({"frames": frames} if frames else {})}, ensure_ascii=False), encoding="utf-8")
    base = f"temp/goclip/{job['id']}/"
    files = [(video, "video/mp4"), *([(wide_path(video), "video/mp4")] if seen else []), (thumb, "image/jpeg"), (clean, "video/mp4"), (sheet, "application/json")]
    size = sum(path.stat().st_size for path, _ in files)
    for path, kind in files:
        _send(store, path, base + path.name, kind)
    told = {"bytes": size, "video_key": base + video.name, "thumb_key": base + thumb.name}
    for path in (video, clean, wide_path(video), thumb):
        path.unlink(missing_ok=True)
    return told


def ready_here(job: dict, n: int, folder: Path, store) -> dict:
    """On the machine that edits one customer clip: the video and the clip's sheet fetched, the clip made ready, Studio told."""
    folder.mkdir(parents=True, exist_ok=True)
    cache = f"temp/goclip/{job['id']}/cache"

    def get(name: str) -> Path:
        path = folder / name
        subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(path), store._presign("GET", f"{cache}/{name}", 3600)], check=True, capture_output=True)
        return path

    told = json.loads(get(f"clip-{n:02d}.json").read_text(encoding="utf-8"))
    whole, source = json.loads(get("parts.json").read_text(encoding="utf-8")), folder / "source.mp4"
    with source.open("wb") as file:
        for k in range(whole["parts"]):
            piece = get(f"part-{k:03d}")
            with piece.open("rb") as part:
                shutil.copyfileobj(part, file)
            piece.unlink()
    if source.stat().st_size != whole["bytes"]:
        raise RuntimeError("the video did not arrive whole")
    use_kit(job.get("kit"))
    m = Moment(**told["moment"])
    shown = ready_clip(job, source, probe(source), n, m, [Word(*w) for w in told["words"]], told["meta"], told["origin"], folder / "clips", store)
    source.unlink()
    return {**row(m, told["meta"], told["text"]), "n": n, "again": 1, "made": 1, **shown}


# ---------------------------------------------------------------- the run

def patient_bridge():
    """Studio, given 4 minutes to answer: finding moments, writing post texts and planning graphics are model calls."""
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen
    from ..studio_bridge import USER_AGENT, StudioBridge

    def transport(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
        req = Request(url, data=body, method=method, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **headers})
        try:
            with urlopen(req, timeout=240) as resp:
                return int(resp.status), resp.read()
        except HTTPError as error:
            return int(error.code), error.read() or b""

    return StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"), transport=transport)


def run(job_id: str, work: Path) -> None:
    from ..storage.r2 import r2_store_from_environment

    bridge = patient_bridge()
    store = r2_store_from_environment()
    if store is None:
        raise RuntimeError("R2 secrets are missing")

    def call(method: str, path: str, payload: dict | None = None) -> dict:
        status, body = bridge._request(method, path, payload)
        data = json.loads(body.decode("utf-8") or "{}") if body else {}
        if status >= 400:
            raise RuntimeError(f"Studio {path} answered {status}: {data.get('error', '')}")
        return data

    def say(status: str, note: str = "") -> None:
        print(json.dumps({"goclip": job_id, "status": status, "note": note}), flush=True)
        call("POST", "/api/engine/goclip/status", {"id": job_id, "status": status, "note": note[:400]})

    try:
        job = call("GET", f"/api/engine/goclip/job?id={job_id}")
        use_kit(job.get("kit"))
        say("downloading")
        if call("GET", "/api/engine/goclip/budget").get("remaining", 0) < MIN_FREE_BYTES:
            raise RuntimeError("Daily storage limit reached. You're done clipping for today.")
        # a job's long video and words are kept (temp/goclip/cache/, the 72-hour sweep) so Run again never asks
        # YouTube for the same video twice: repeated downloads are what gets a link refused
        cache = f"temp/goclip/{job_id}/cache" if os.getenv("GOCLIP_TASK_TOKEN") else f"temp/goclip/cache/{job_id}"
        work.mkdir(parents=True, exist_ok=True)
        cached_src, cached_meta = work / "source.mp4", work / "cache.json"
        def _get(key: str, path: Path) -> bool:
            return subprocess.run(["curl", "-sSfL", "-o", str(path), store._presign("GET", key, 3600)],
                                  capture_output=True).returncode == 0
        def _put(path: Path, key: str, kind: str) -> None:
            subprocess.run(["curl", "-sSf", "--retry", "3", "-X", "PUT", "-H", f"Content-Type: {kind}",
                            "--data-binary", f"@{path}", store._presign("PUT", key, 3600)], check=True)
        if _get(f"{cache}/source.mp4", cached_src) and _get(f"{cache}/cache.json", cached_meta) and picture_height(str(cached_src)):      # a broken file is fetched again
            source = cached_src
            saved = json.loads(cached_meta.read_text(encoding="utf-8"))
            origin = saved.get("origin", {})
            words = [Word(*w) for w in saved.get("words", [])]
            print(json.dumps({"goclip": job_id, "cache": "video and words reused"}), flush=True)
        else:
            source, origin = fetch_source(job, work, lambda key: store._presign("GET", key, 6 * 3600), call)
            words = []
            # saved the moment it lands, before anything else can fail
            if not os.getenv("GOCLIP_TASK_TOKEN"):      # in the container the upload itself is still in storage
                _put(source, f"{cache}/source.mp4", "video/mp4")
            cached_meta.write_text(json.dumps({"origin": origin, "words": []}), encoding="utf-8")
            _put(cached_meta, f"{cache}/cache.json", "application/json")
        if not origin.get("part"):                  # a link came as its part already
            source = take_part(source, job, work)
        if not picture_height(str(source)):
            raise RuntimeError("This video file cannot be opened. Save it as MP4 and upload it again")
        info = probe(source)
        if info["duration"] > 4 * 3600:
            raise RuntimeError("the video is longer than 4 hours")
        picked = float(job.get("part_end") or 0) - float(job.get("part_start") or 0)     # the cut lands a moment early: that is not charged
        paid = call("POST", "/api/engine/goclip/charge", {"id": job_id, "seconds": min(info["duration"], picked) if picked > 0 else info["duration"]})
        if not paid.get("ok"):
            raise RuntimeError(paid.get("error") or "not enough minutes left")
        if not words:
            say("transcribing", f"{int(info['duration'] // 60)} min of video")
            words = transcribe(source, work, title=str(origin.get("title") or job.get("title") or ""))
            cached_meta.write_text(json.dumps({"origin": origin, "words": [[w.start, w.end, w.text] for w in words]}),
                                   encoding="utf-8")
            _put(cached_meta, f"{cache}/cache.json", "application/json")
        lines = lines_from(words)
        say("finding moments")
        max_clips = clip_target(info["duration"] / 60)
        parts = windows(lines)
        want = max(3, min(12, round(max_clips * 1.5 / max(1, len(parts)))))
        candidates: list[Moment] = []
        def asked(chunk: list[Line]) -> list[Moment]:
            text = "\n".join(f"[{ln.start:.1f}-{ln.end:.1f}] {ln.text}" for ln in chunk)
            got = call("POST", "/api/engine/goclip/moments", {"id": job_id, "transcript": text, "want": want})
            found = parse_moments(got)
            print(json.dumps({"goclip": job_id, "window_lines": len(chunk), "moments_raw": str(got)[:600],
                              "parsed": len(found)}), flush=True)
            return found

        with ThreadPoolExecutor(4) as pool:
            for found in pool.map(asked, parts):
                candidates += found
        chosen = pick(candidates, lines, max_clips)
        print(json.dumps({"goclip": job_id, "lines": len(lines), "candidates": len(candidates), "chosen": len(chosen),
                          "first_lines": [[ln.start, ln.end, ln.text[:40]] for ln in lines[:3]]}), flush=True)
        if not chosen:
            raise RuntimeError("no stand-alone 30-60 s moment was found in this video")
        say("cutting", f"{len(chosen)} clips")
        clips_dir = work / "clips"
        made = 0
        told: dict[int, dict] = {}

        def written(i: int, m: Moment) -> tuple[str, dict]:
            """The clip's words and what is written about it, asked once."""
            clip_text = " ".join(w.text for w in words if m.start <= w.start < m.end)
            if i in told:
                return clip_text, told[i]
            # title, description, hashtags, tags, caption keywords and emoji for this clip (Workers AI, free)
            told[i] = call("POST", "/api/engine/goclip/meta", {"id": job_id, "transcript": clip_text,
                                                            "source_title": origin.get("title", ""),
                                                               "creator": origin.get("creator", "")})
            return clip_text, told[i]

        # A customer's clip is made ready by the machine that edits it, so all of them go side by side (owner 2027-01-02: 18 clips, one after the
        # other, took 50 minutes). It finds the video and the clip's own sheet here.
        apart = bool(os.getenv("GOCLIP_TASK_TOKEN"))
        if apart:
            put_source(store, source, cache)
        lock, full = threading.Lock(), []

        def first(at: tuple[int, Moment]) -> None:
            """The clip as it was filmed, shown at once (owner 2026-12-31: "why is cutting taking minutes, people don't wait for that long")."""
            nonlocal made
            i, m = at
            if full or call("GET", "/api/engine/goclip/budget").get("remaining", 0) < MIN_FREE_BYTES:
                full.append(i)
                return
            clip_text, meta = written(i, m)
            video, thumb = render_clip(source, info, m, words, work / "first", i, meta.get("keywords"), meta.get("emojis"),
                                       meta.get("hook_text", "") if hook_text_on() else "", plain=True)
            free_tag(video, job)
            key, tkey = (f"temp/goclip/{job_id}/goclip-{i:02d}-first.{end}" for end in ("mp4", "jpg"))
            _put(video, key, "video/mp4"); _put(thumb, tkey, "image/jpeg")
            if apart:
                sheet = work / f"clip-{i:02d}.json"
                sheet.write_text(json.dumps({"moment": asdict(m), "meta": meta, "text": clip_text, "origin": origin,
                                             "words": [[w.start, w.end, w.text] for w in words if m.start - 5 <= w.start < m.end + 5]}), encoding="utf-8")
                _put(sheet, f"{cache}/{sheet.name}", "application/json")
            with lock:
                call("POST", "/api/engine/goclip/clips", {"job_id": job_id, "clips": [{**row(m, meta, clip_text), "n": i, "first": 1, **({"edit": 1} if apart else {}), "video_key": key, "thumb_key": tkey,
                                                                                      "bytes": video.stat().st_size + thumb.stat().st_size}]})
                made += 1
                say("cutting", f"{made} of {len(chosen)} clips ready")
            for path in (video, thumb):
                path.unlink(missing_ok=True)

        # 1. Every clip as it was filmed, 3 at a time
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(first, enumerate(chosen, 1)))
        if full:
            budget = call("GET", "/api/engine/goclip/budget")
            say("done", f"Daily storage limit reached: {made} of {len(chosen)} clips cut. "
                        f"You're done clipping for today; GoClip opens again at {budget.get('reset_label', '')}.")
            return
        # 2. The owner's own clips made ready here, 2 at a time and the best ones first: their edits start at once
        if not apart:
            ready = 0

            def second(at: tuple[int, Moment]) -> None:
                nonlocal ready
                clip_text, meta = written(*at)
                shown = ready_clip(job, source, info, at[0], at[1], words, meta, origin, clips_dir, store)
                with lock:
                    call("POST", "/api/engine/goclip/clips", {"job_id": job_id, "clips": [{**row(at[1], meta, clip_text), "n": at[0], "clean": 1, "again": 1, "best": 1, **shown}]})
                    ready += 1
                    say("polishing", f"{ready} of {len(chosen)}")

            say("polishing", f"0 of {len(chosen)}")
            with ThreadPoolExecutor(2) as pool:
                list(pool.map(second, sorted(enumerate(chosen, 1), key=lambda at: (-at[1].score, at[0]))))
        # an uploaded long video is not kept once its clips are cut (a YouTube link never reaches storage)
        if job.get("upload_key"):
            try:
                store.delete("r2://" + str(job["upload_key"]))
            except Exception as error:  # noqa: BLE001 - the 72-hour sweep still removes it
                print(json.dumps({"goclip": job_id, "source_delete": str(error)[:200]}))
        for key in (f"{cache}/source.mp4", f"{cache}/cache.json"):
            try:
                store.delete("r2://" + key)
            except Exception:  # noqa: BLE001 - the 72-hour sweep still removes it
                pass
        say("done", f"{len(chosen)} clips")
    except Exception as error:  # the job shows the reason in GoClip
        try:
            say("failed", plain(error))
        finally:
            raise


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else "goclip-work"))
