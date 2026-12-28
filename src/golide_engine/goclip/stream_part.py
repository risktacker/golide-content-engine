"""Only a part of a long stream (owner 2026-12-28: "i dont think the solution is download these long videos like streams 12 hours").
A stream is kept as thousands of small pieces with a list that says how long each one is. We read the list, take the pieces inside
the part the customer picked and put them together: 20 minutes of a 12-hour stream is 20 minutes of data, nothing more."""
from __future__ import annotations

import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin


BY_PART = re.compile(r"^https?://(www\.|m\.)?twitch\.tv/(videos/\d+|\w+/v/\d+)", re.I)      # worker/other-sites.js byPart


def pieces(playlist: str, base: str, start: float, end: float) -> tuple[str, list[str], float, float]:
    """(the opening piece or "", the pieces that touch start..end, where the first one begins, how long the whole stream is)."""
    at, long, head, first, picked = 0.0, 0.0, "", None, []
    for line in playlist.splitlines():
        line = line.strip()
        if line.startswith("#EXTINF:"):
            long = float(re.match(r"#EXTINF:([\d.]+)", line).group(1))
        elif line.startswith("#EXT-X-MAP:"):
            head = urljoin(base, re.search(r'URI="([^"]+)"', line).group(1))
        elif line and not line.startswith("#"):
            if at + long > start and at < end:
                first = at if first is None else first
                picked.append(urljoin(base, line))
            at += long
    return head, picked, first or 0.0, at


def _get(url: str) -> bytes:
    for tried in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                return r.read()
        except Exception:  # noqa: BLE001 - one piece of hundreds: asked again before the video is given up
            if tried == 3:
                raise
    return b""


def stream_address(link: str, height: int = 720) -> str:
    """Where the list of pieces is, at the best picture up to this height; nothing is downloaded."""
    ran = subprocess.run(["yt-dlp", "--no-warnings", "--socket-timeout", "30", "-g", "-f", f"b[height<={height}]/w", link], capture_output=True, text=True, timeout=180)
    if ran.returncode or not ran.stdout.strip():
        if re.search(r"subscri|private|does not exist|unavailable|not found|removed", ran.stderr, re.I):
            raise RuntimeError("This video is private, removed or for members only, so it cannot be downloaded")
        raise RuntimeError(f"This stream could not be opened: {ran.stderr.strip()[-200:]}")
    return ran.stdout.strip().splitlines()[0]


def stream_length(link: str) -> float:
    address = stream_address(link)
    return pieces(_get(address).decode("utf-8", "replace"), address, 0, 0)[3]


def fetch_part(link: str, folder: Path, start: float, end: float, height: int = 720) -> Path:
    address = stream_address(link, height)
    head, picked, first, whole = pieces(_get(address).decode("utf-8", "replace"), address, start, end)
    if not picked:
        raise RuntimeError(f"This video is {round(whole / 60)} minutes long. Pick a part inside it")
    folder.mkdir(parents=True, exist_ok=True)
    raw, out = folder / "pieces.bin", folder / "source.mp4"
    with ThreadPoolExecutor(8) as pool, raw.open("wb") as f:
        if head:
            f.write(_get(head))
        for at in range(0, len(picked), 32):          # a few at a time: the machine never holds more than these in memory
            for piece in pool.map(_get, picked[at:at + 32]):
                f.write(piece)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, start - first):.2f}", "-i", str(raw), "-t", f"{end - start:.2f}",
                    "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-avoid_negative_ts", "make_zero", str(out)], check=True)
    raw.unlink()
    return out
