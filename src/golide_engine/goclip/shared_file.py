"""A video shared from Google Drive or Dropbox (owner 2026-12-28), taken straight from there. The same two as worker/shared-file.js."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def shared_file(link: str) -> str:
    """Where the file itself is; "" for any other link."""
    u = urlparse(str(link or "").strip())
    host, asked = (u.hostname or "").lower(), parse_qs(u.query)
    one = lambda k: (asked.get(k) or [""])[0]  # noqa: E731
    if host in ("drive.google.com", "docs.google.com", "drive.usercontent.google.com"):
        found = re.search(r"/file/(?:u/\d+/)?d/([\w-]{10,})", u.path)
        key = found.group(1) if found else one("id")
        if not re.fullmatch(r"[\w-]{10,}", key):
            return ""
        more = f"&resourcekey={one('resourcekey')}" if re.fullmatch(r"[\w-]+", one("resourcekey")) else ""
        return f"https://drive.usercontent.google.com/download?id={key}&export=download&confirm=t{more}"
    if host in ("dropbox.com", "www.dropbox.com", "m.dropbox.com") and re.match(r"/(?:scl/fi|s)/", u.path):
        more = f"rlkey={one('rlkey')}&" if re.fullmatch(r"\w+", one("rlkey")) else ""
        return f"https://www.dropbox.com{u.path}?{more}dl=1"
    return ""


def fetch_shared(address: str, folder: Path) -> Path:
    target = folder / "source.mp4"
    subprocess.run(["curl", "-sSfL", "--retry", "3", "--max-filesize", str(6 * 1024 ** 3), "-o", str(target), address], check=True)
    with target.open("rb") as f:
        if f.read(512).lstrip()[:1] == b"<":        # a page instead of the file: it is no longer shared
            raise RuntimeError('We could not open that file. Share it as "Anyone with the link" and allow downloads')
    return target
