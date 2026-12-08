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
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[3]
FACE_MODEL = ROOT / "assets" / "goclip" / "face_detection_yunet_2023mar.onnx"
FONT_DIR = ROOT / "assets" / "fonts" / "captions"
FONT_NAME = "Poppins ExtraBold"

OUT_W, OUT_H = 1080, 1920
MIN_CLIP, MAX_CLIP = 30.0, 60.0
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

def fetch_source(job: dict[str, Any], folder: Path, resolve_r2: Callable[[str], str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    upload_key = str(job.get("upload_key") or "").strip()
    if upload_key:
        target = folder / ("source" + (Path(upload_key).suffix or ".mp4"))
        subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", str(target), resolve_r2(upload_key)], check=True)
        return target
    url = str(job.get("source_url") or "").strip()
    if not url:
        raise ValueError("the job has neither a link nor an upload")
    import yt_dlp

    opts: dict[str, Any] = {
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(folder / "source.%(ext)s"),
        "noplaylist": True, "quiet": True, "no_warnings": True, "retries": 3, "socket_timeout": 30,
    }
    # YouTube asks data-centre machines to sign in; the engine's existing secret YT_COOKIES gets past that.
    cookies = os.environ.get("YT_COOKIES", "").strip()
    if cookies:
        jar = folder / "cookies.txt"
        jar.write_text(cookies + "\n", encoding="utf-8")
        opts["cookiefile"] = str(jar)
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    got = sorted(p for p in folder.glob("source.*") if p.suffix != ".part")
    if not got:
        raise RuntimeError("the video did not download")
    return got[0]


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

def transcribe(source: Path, folder: Path, model_name: str = "small") -> list[Word]:
    audio = folder / "audio.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", str(audio)],
                   check=True)
    from faster_whisper import WhisperModel

    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    segments, _info = model.transcribe(str(audio), word_timestamps=True, vad_filter=True, beam_size=1)
    words: list[Word] = []
    for seg in segments:
        for w in seg.words or []:
            token = w.word.strip()
            if token:
                words.append(Word(float(w.start), float(w.end), token))
    audio.unlink(missing_ok=True)
    if not words:
        raise RuntimeError("no speech was found in the video")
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

def face_track(segment: Path, info: dict[str, float], every: float = 0.2) -> list[float]:
    """Centre x of the main face (source pixels) every `every` seconds, smoothed like a camera operator would."""
    import cv2

    cap = cv2.VideoCapture(str(segment))
    w, h = int(info["width"]), int(info["height"])
    scale = 640.0 / w if w > 640 else 1.0
    dw, dh = int(w * scale), int(h * scale)
    det = cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (dw, dh), 0.6, 0.3, 5000)
    step = max(1, int(round(info["fps"] * every)))
    raw: list[float | None] = []
    i = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % step == 0:
            ok, frame = cap.retrieve()
            centre = None
            if ok:
                small = cv2.resize(frame, (dw, dh)) if scale != 1.0 else frame
                _, faces = det.detect(small)
                if faces is not None and len(faces):
                    best = max(faces, key=lambda f: f[2] * f[3])  # the biggest face is the one talking to camera
                    centre = (best[0] + best[2] / 2) / scale
            raw.append(centre)
        i += 1
    cap.release()
    if not raw:
        return [w / 2]
    # gaps take the nearest known face; no face at all keeps the frame centred
    known = [c for c in raw if c is not None]
    if not known:
        return [w / 2] * len(raw)
    filled, last = [], known[0]
    for c in raw:
        last = c if c is not None else last
        filled.append(last)
    # camera: hold still inside a dead zone, ease toward the face, jump on a cut (the face moved far at once)
    crop_w = h * 9 / 16
    path, cam = [], filled[0]
    for target in filled:
        delta = target - cam
        if abs(delta) > 0.45 * crop_w:
            cam = target
        elif abs(delta) > 0.08 * crop_w:
            cam += delta * 0.25
        path.append(cam)
    return path


def ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def captions_ass(words: list[Word], offset: float, length: float, path: Path) -> None:
    """Clean captions: 1-3 words at a time, white with a black outline, the spoken word in gold."""
    head = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Cap,{FONT_NAME},96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,8,2,2,70,70,560,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    inside = [Word(w.start - offset, w.end - offset, w.text) for w in words
              if w.end > offset and w.start < offset + length]
    groups: list[list[Word]] = []
    for w in inside:
        g = groups[-1] if groups else None
        if (g and len(g) < 3 and w.start - g[-1].end < 0.5 and not re.search(r"[.!?,]$", g[-1].text)
                and sum(len(x.text) for x in g) + len(w.text) <= 14):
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
                word = re.sub(r"[{}\\]", "", x.text).upper()
                parts.append("{\\c&H4AC4E9&}" + word + "{\\c&HFFFFFF&}" if xi == wi else word)
            events.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{' '.join(parts)}")
    path.write_text(head + "\n".join(events) + "\n", encoding="utf-8")


def render_clip(source: Path, info: dict[str, float], moment: Moment, words: list[Word], folder: Path,
                index: int) -> tuple[Path, Path]:
    import cv2

    folder.mkdir(parents=True, exist_ok=True)
    length = moment.end - moment.start
    segment = folder / f"seg{index}.mp4"
    # exact cut first (re-encoded), so frames and sound stay in sync for the crop pass
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{moment.start:.2f}", "-i", str(source),
                    "-t", f"{length:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
                    "-c:a", "aac", "-b:a", "192k", str(segment)], check=True)
    seg_info = probe(segment)
    w, h, fps = int(seg_info["width"]), int(seg_info["height"]), seg_info["fps"]
    ass = folder / f"cap{index}.ass"
    captions_ass(words, moment.start, length, ass)
    out = folder / f"goclip-{index:02d}.mp4"
    sub = f"subtitles={ass.as_posix()}:fontsdir={FONT_DIR.as_posix()}"
    encode = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", f"{fps:.3f}",
              "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-map_metadata", "-1", str(out)]

    if w / h <= 9 / 16 + 0.01:
        # already vertical: fit and centre, nothing cropped
        vf = (f"scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease,pad={OUT_W}:{OUT_H}:(ow-iw)/2:(oh-ih)/2,"
              f"setsar=1,{sub}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(segment), "-vf", vf, *encode], check=True)
    else:
        path = face_track(segment, seg_info)
        crop_w = int(round(h * 9 / 16)) // 2 * 2
        every = 0.2
        proc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}",
             "-r", f"{fps:.3f}", "-i", "-", "-i", str(segment), "-map", "0:v", "-map", "1:a?", "-vf", sub,
             "-shortest", *encode], stdin=subprocess.PIPE)
        cap = cv2.VideoCapture(str(segment))
        n = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = n / fps
            k = t / every
            lo = min(int(k), len(path) - 1)
            hi = min(lo + 1, len(path) - 1)
            centre = path[lo] + (path[hi] - path[lo]) * (k - int(k))
            x = int(round(min(max(centre - crop_w / 2, 0), w - crop_w)))
            view = frame[:, x:x + crop_w]
            proc.stdin.write(cv2.resize(view, (OUT_W, OUT_H), interpolation=cv2.INTER_CUBIC).tobytes())
            n += 1
        cap.release()
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"clip {index} failed to encode")
    thumb = folder / f"goclip-{index:02d}.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1.0", "-i", str(out), "-frames:v", "1",
                    "-vf", "scale=540:-2", "-q:v", "4", str(thumb)], check=True)
    segment.unlink(missing_ok=True)
    return out, thumb


# ---------------------------------------------------------------- the run

def run(job_id: str, work: Path) -> None:
    from ..storage.r2 import r2_store_from_environment
    from ..studio_bridge import StudioBridge

    bridge = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))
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
        say("downloading")
        source = fetch_source(job, work, lambda key: store._presign("GET", key, 6 * 3600))
        info = probe(source)
        if info["duration"] > 4 * 3600:
            raise RuntimeError("the video is longer than 4 hours")
        say("transcribing", f"{int(info['duration'] // 60)} min of video")
        words = transcribe(source, work)
        lines = lines_from(words)
        say("finding moments")
        max_clips = clip_target(info["duration"] / 60)
        parts = windows(lines)
        want = max(3, min(12, round(max_clips * 1.5 / max(1, len(parts)))))
        candidates: list[Moment] = []
        for chunk in parts:
            text = "\n".join(f"[{ln.start:.1f}-{ln.end:.1f}] {ln.text}" for ln in chunk)
            got = call("POST", "/api/engine/goclip/moments", {"id": job_id, "transcript": text, "want": want})
            candidates += parse_moments(got)
        chosen = pick(candidates, lines, max_clips)
        if not chosen:
            raise RuntimeError("no stand-alone 30-60 s moment was found in this video")
        say("cutting", f"{len(chosen)} clips")
        clips_dir = work / "clips"
        for i, m in enumerate(chosen, 1):
            video, thumb = render_clip(source, info, m, words, clips_dir, i)
            key = f"temp/goclip/{job_id}/goclip-{i:02d}.mp4"
            tkey = f"temp/goclip/{job_id}/goclip-{i:02d}.jpg"
            for path, k, kind in ((video, key, "video/mp4"), (thumb, tkey, "image/jpeg")):
                subprocess.run(["curl", "-sSf", "--retry", "3", "-X", "PUT", "-H", f"Content-Type: {kind}",
                                "--data-binary", f"@{path}", store._presign("PUT", k, 900)], check=True)
            call("POST", "/api/engine/goclip/clips", {"job_id": job_id, "clips": [{
                "n": i, "start": m.start, "end": m.end, "duration": round(m.end - m.start, 2), "score": m.score,
                "title": m.title, "hook": m.hook, "reason": m.reason, "grades": m.grades or {},
                "video_key": key, "thumb_key": tkey}]})
            video.unlink(missing_ok=True)
            say("cutting", f"{i} of {len(chosen)} clips ready")
        # an uploaded long video is not kept once its clips are cut (a YouTube link never reaches storage)
        if job.get("upload_key"):
            try:
                store.delete("r2://" + str(job["upload_key"]))
            except Exception as error:  # noqa: BLE001 - the 72-hour sweep still removes it
                print(json.dumps({"goclip": job_id, "source_delete": str(error)[:200]}))
        say("done", f"{len(chosen)} clips")
    except Exception as error:  # the job shows the reason in GoClip
        try:
            say("failed", str(error))
        finally:
            raise


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else "goclip-work"))
