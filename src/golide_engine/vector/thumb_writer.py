"""The thumbnail of a long video, WRITTEN for its story in Remotion (owner 2026-12-23, approved from stills).

Like the video's scenes (edit/scene_writer.py): Claude Code, on the owner's plan, writes each thumbnail as code
(config/thumb-edit-brief.md) from Goli's 3D pictures, the story's real pages and icons made in Blender (tools/thumb_icons.py).
Owner's rules: Goli's gestures are the picture; an icon only where one is needed, and then a real 3D object, the logo too;
ONE finish per thumbnail, molten (a solid Blender mesh) or glass, never both. No image model.

    thumb-edit/<job>/story.zip     story.json, pages/          (production -> designer)
    thumb-edit/<job>/thumb.png     the picture                 (designer -> production)
    thumb-edit/<job>/thumb.json    its layout, finish, words
    thumb-edit/<job>/failed.json   why it stopped

No silent stand-in: it is asked twice, then the stage stops and says so (a re-run carries on from there).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = "thumb-edit.yml"
WAIT_MINUTES = 75


def switched_on(cfg: dict[str, Any], fmt: str = "long") -> bool:
    return fmt == "long" and bool((cfg.get("thumb_writer") or {}).get("enabled"))


def _store():
    from ..storage.r2 import r2_store_from_environment
    store = r2_store_from_environment()
    if store is None:
        raise RuntimeError("written thumbnail: R2 storage is not configured")
    return store


def put(job: str, name: str, data: bytes, kind: str = "application/octet-stream") -> None:
    _store().put_object(f"thumb-edit/{job}/{name}", data, kind)


def get(job: str, name: str) -> bytes | None:
    try:
        with urllib.request.urlopen(_store().resolve(f"r2://thumb-edit/{job}/{name}", expires_seconds=900), timeout=120) as r:
            return r.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def bundle(story: dict[str, Any], pictures: list[Path]) -> bytes:
    """story.json and the real pictures, the same bytes for the same story."""
    if pictures:                               # the hand-over machines have no Pillow and need none
        from PIL import Image
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("story.json"), json.dumps(story, indent=1, ensure_ascii=False, sort_keys=True))
        for k, path in enumerate(pictures[:8]):
            im = Image.open(path)
            clear = im.mode == "RGBA" and im.getextrema()[3][0] < 255      # a cut-out keeps its see-through ground
            im = im.convert("RGBA" if clear else "RGB")
            im.thumbnail((1600, 1600))
            buf = io.BytesIO()
            im.save(buf, "PNG") if clear else im.save(buf, "JPEG", quality=88)
            z.writestr(zipfile.ZipInfo(f"pages/{k + 1:02d}-{re.sub(r'[^a-z0-9]+', '-', path.stem.lower())}.{'png' if clear else 'jpg'}"), buf.getvalue())
    return out.getvalue()


def start(job: str) -> None:
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not repo or not token:
        raise RuntimeError("written thumbnail: GITHUB_REPOSITORY and GITHUB_TOKEN are needed to start the designer")
    body = json.dumps({"ref": os.environ.get("GITHUB_REF_NAME") or "main", "inputs": {"job": job}}).encode()
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/workflows/{WORKFLOW}/dispatches", data=body,
                                     method="POST", headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=30):
        pass


def make(production_id: str, story: dict[str, Any], pictures: list[Path], target: Path, *, tries: int = 2,
         wait_minutes: int = WAIT_MINUTES, poll_seconds: int = 30) -> str:
    """Ask for the thumbnail and wait. Returns its style name; one already made for this same story is used again."""
    from PIL import Image

    data = bundle(story, pictures)
    job = f"{production_id}-{hashlib.sha256(data).hexdigest()[:10]}"
    picture, why = get(job, "thumb.png"), ""
    for attempt in range(tries):
        if picture:
            break
        put(job, "failed.json", b"{}", "application/json")
        put(job, "story.zip", data, "application/zip")
        start(job)
        print(json.dumps({"status": "thumbnail_started", "job": job, "try": attempt + 1}), flush=True)
        deadline, why = time.time() + wait_minutes * 60, f"nothing after {wait_minutes} minutes"
        while time.time() < deadline:
            time.sleep(poll_seconds)
            picture = get(job, "thumb.png")
            if picture:
                break
            failed = get(job, "failed.json")
            if failed and failed.strip() not in (b"", b"{}"):
                why = failed.decode("utf-8", "replace")[:400]
                break
    if not picture:
        raise RuntimeError(f"the thumbnail was not made: {why}")
    note = json.loads(get(job, "thumb.json") or b"{}")
    target.parent.mkdir(parents=True, exist_ok=True)
    Image.open(io.BytesIO(picture)).convert("RGB").resize((1280, 720)).save(target)
    return "|".join(["scene:" + str(note.get("layout") or "own"), str(note.get("finish") or ""), str(note.get("colour") or ""),
                     str(note.get("shape") or ""), str(note.get("goli_at") or "")])


def last_ones(root: Path = ROOT, skip: str = "", limit: int = 3) -> dict[str, list[str]]:
    """The last long videos' designs and their YouTube ids, newest first: the designer is shown the pictures themselves."""
    rows = []
    for path in (root / "data" / "production-records").glob("*.json"):
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        given = r.get("generation_parameters")
        style = given.get("thumbnail_style") if isinstance(given, dict) else ""
        if style and path.stem != skip:
            rows.append((str(r.get("recorded_at") or ""), str(style), str(r.get("youtube_video_id") or "")))
    rows = sorted(rows, reverse=True)[:limit]
    return {"recent": [s for _, s, _ in rows], "recent_videos": [v for _, _, v in rows]}


def story_of(production_id: str) -> dict[str, Any]:
    """A finished video's story again from the repo's own records (for a new thumbnail on it)."""
    record = json.loads((ROOT / "data" / "production-records" / f"{production_id}.json").read_text(encoding="utf-8"))
    spec: dict[str, Any] = {}
    for path in (ROOT / "production-queue").glob(f"{production_id}*.json"):
        spec = json.loads(path.read_text(encoding="utf-8"))
    link = re.search(r'YouTube video "([^"]+)".*?(https://www\.youtube\.com/watch\?v=[\w-]{11})', str(spec.get("brief") or ""), re.S)
    model = spec.get("source_breakout") or ({"title": link[1], "url": link[2]} if link else {})
    kit = str((record.get("generation_parameters") or {}).get("kit") or "royal") if isinstance(record.get("generation_parameters"), dict) else "royal"
    return {"title": record["production"]["title"], "script": record.get("narration") or "", "kit": kit,
            "model_title": str(model.get("title") or ""), "model_url": str(model.get("url") or ""), **last_ones(skip=production_id)}


# ---- used by the workflow -----------------------------------------------------------------------------------------

def model_picture(url: str) -> bytes | None:
    found = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", url or "")
    for name in ("maxresdefault", "hqdefault") if found else ():
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{found[1]}/{name}.jpg", timeout=30) as r:
                return r.read()
        except OSError:
            continue
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["fetch", "deliver", "failed"])
    ap.add_argument("--job", default="")
    ap.add_argument("--production-id", default="")
    ap.add_argument("--folder", type=Path, default=Path("in"))
    ap.add_argument("--note", default="")
    a = ap.parse_args(argv)
    if a.action == "fetch":
        a.folder.mkdir(parents=True, exist_ok=True)
        data = bundle(story_of(a.production_id), []) if a.production_id else get(a.job, "story.zip")
        if not data:
            raise SystemExit(f"story.zip of {a.job} is not in storage")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            z.extractall(a.folder)
        story = json.loads((a.folder / "story.json").read_text(encoding="utf-8"))
        picture = model_picture(str(story.get("model_url") or ""))
        if picture:
            (a.folder / "model.jpg").write_bytes(picture)
        for k, video in enumerate((story.get("recent_videos") or [])[:3], 1):
            seen = model_picture(f"https://youtu.be/{video}") if video else None
            if seen:
                (a.folder / f"recent-{k}.jpg").write_bytes(seen)
        print(json.dumps({"title": story.get("title"), "kit": story.get("kit"), "model": bool(picture)}))
    elif a.action == "deliver":
        put(a.job, "thumb.json", (a.folder / "thumb.json").read_bytes(), "application/json")
        put(a.job, "thumb.png", (a.folder / "thumb.png").read_bytes(), "image/png")
    else:
        put(a.job, "failed.json", json.dumps({"error": a.note or "the designer failed"}).encode(), "application/json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
