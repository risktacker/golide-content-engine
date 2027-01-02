"""Made now, published on its own day (owner 2026-12-25: "these videos can be kept to us without being uploaded").

A video with `release.keep` is rendered, checked and packed as always, then the whole package waits in our storage (kept-videos/,
which no cleanup touches: the 72 h sweep reads temp/ only) and he watches it at golidee.com/films/<id>. Its spec stays in the
queue with `kept`; 8 hours before its release time a scheduler run takes the package back out and the normal release goes on:
YouTube (with the release time), the social copies, Studio.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

PREFIX = "kept-videos"
BEFORE = timedelta(hours=8)


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def should_keep(spec: dict[str, Any], now: datetime | None = None) -> bool:
    release = spec.get("release") or {}
    return bool(release.get("keep")) and not spec.get("kept") and \
        _time(str(release["scheduled_at"])) - BEFORE > (now or datetime.now(timezone.utc))


def is_kept(spec: dict[str, Any]) -> bool:
    return bool(spec.get("kept"))


def _store():
    from ..storage.r2 import r2_store_from_environment
    store = r2_store_from_environment()
    if store is None:
        raise RuntimeError("the finished video cannot be kept: R2 storage is not configured")
    return store


def _files(root: Path, pid: str) -> list[Path]:
    work = root / "productions" / pid
    return [p for p in (root / "release-packages" / pid).rglob("*") if p.is_file()] + \
        [p for p in [root / "build" / pid / "video-cover.jpg", work / "narration-ai.mp3", *work.glob("*.json"), *(work / "edit").glob("*.json")] if p.is_file()]


def keep(spec: dict[str, Any], spec_path: Path, root: Path, store: Any = None) -> str:
    """Pack it into storage, read it back, and only then clear the heavy files. Returns the key of the watching copy."""
    pid, store = str(spec["id"]), store or _store()
    folder = root / "release-packages" / pid
    package = json.loads((folder / "package-manifest.json").read_text(encoding="utf-8"))["files"]
    meta = json.loads((folder / package["metadata"]["file"]).read_text(encoding="utf-8"))
    files = _files(root, pid)
    box = io.BytesIO()
    with zipfile.ZipFile(box, "w", zipfile.ZIP_STORED) as z:
        for p in files:
            z.write(p, p.relative_to(root))
    store.put_object(f"{PREFIX}/{pid}.zip", box.getvalue(), "application/zip")
    if _fetch(store, pid) != box.getvalue():
        raise RuntimeError("the kept copy does not match the finished video")
    watch = f"{PREFIX}/{pid}.mp4"
    store.put_object(watch, (folder / package["video"]["file"]).read_bytes(), "video/mp4")
    store.put_object(f"{PREFIX}/{pid}.jpg", (folder / package["thumbnail"]["file"]).read_bytes(), "image/jpeg")
    if "spoken_captions" in package:
        store.put_object(f"{PREFIX}/{pid}.srt", (folder / package["spoken_captions"]["file"]).read_bytes(), "application/x-subrip")
    store.put_object(f"{PREFIX}/{pid}.json", json.dumps({"product": meta["title"], "format": "own"}).encode(), "application/json")
    spec["kept"] = {"key": f"{PREFIX}/{pid}.zip", "at": datetime.now(timezone.utc).isoformat()}
    spec["generate_at"] = (_time(str(spec["release"]["scheduled_at"])) - BEFORE).isoformat().replace("+00:00", "Z")
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
    for heavy in (folder, root / "build" / pid):         # the saved work of many waiting videos would fill the run's 10 GB
        shutil.rmtree(heavy, ignore_errors=True)
    folder.with_suffix(".zip").unlink(missing_ok=True)
    return watch


def _fetch(store: Any, pid: str) -> bytes:
    with urllib.request.urlopen(store.resolve(f"r2://{PREFIX}/{pid}.zip", expires_seconds=1800), timeout=600) as r:
        return r.read()


def restore(spec: dict[str, Any], root: Path, store: Any = None) -> None:
    with zipfile.ZipFile(io.BytesIO(_fetch(store or _store(), str(spec["id"])))) as z:
        z.extractall(root)
    unlink(spec, root)


def credits_last(text: str) -> str:
    """Our own pages lead, the people a video credits come at the end (owner 2026-12-26); a video made before that gets it on its day."""
    lines = text.split("\n")
    people = [x for x in lines if re.match(r".{2,60} on YouTube: https://www\.youtube\.com/", x)]
    if not people:
        return text
    return "\n".join(x for x in lines if x not in people).strip() + "\n\n" + "\n".join(people)


def unlink(spec: dict[str, Any], root: Path) -> None:
    """Description lines he took out after the video was made (`external.drop_links`): only the words under the video change."""
    from ..release.package import sha256
    drop = set((spec.get("external") or {}).get("drop_links") or [])
    swap = (spec.get("external") or {}).get("swap_lines") or {}          # {a line of the description: the corrected line}
    pid = str(spec["id"])
    folder = root / "release-packages" / pid
    sealed = folder / "package-manifest.json"
    if not sealed.exists():
        return
    seal = json.loads(sealed.read_text(encoding="utf-8"))
    item = seal["files"]["metadata"]
    for path in (folder / item["file"], root / "productions" / pid / "upload-metadata.json"):
        if path.exists():
            meta = json.loads(path.read_text(encoding="utf-8"))
            meta["description"] = credits_last("\n".join(swap.get(x, x) for x in str(meta.get("description") or "").split("\n")
                                                         if x.rsplit(" ", 1)[-1] not in drop))
            rows = (spec.get("external") or {}).get("chapters") or []       # timestamps written after it was made (owner 2027-01-02)
            if rows:
                from ..vector.chapters import with_chapters
                meta["chapters"], meta["description"] = rows, with_chapters(meta["description"], rows)
            if meta.get("link") in drop:
                meta["link"] = "https://golidee.com"
            path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    item.update(sha256=sha256(folder / item["file"]), bytes=(folder / item["file"]).stat().st_size)
    sealed.write_text(json.dumps(seal, indent=2) + "\n", encoding="utf-8")


def show(pid: str, key: str) -> bool:
    """Its watching page, golidee.com/films/<id> (film-to-site.yml); a video is never held back by its page."""
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        return False
    body = json.dumps({"ref": os.environ.get("GITHUB_REF_NAME") or "main", "inputs": {"name": pid, "r2": key}}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(
                f"https://api.github.com/repos/{repo}/actions/workflows/film-to-site.yml/dispatches", data=body, method="POST",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}), timeout=30):
            return True
    except Exception as error:  # noqa: BLE001
        print(f"::warning title=No watching page::{str(error)[:200]}")
        return False


def recut(spec: dict[str, Any], spec_path: Path, root: Path, database: Any) -> None:
    """Made again before its day (`recut` in its spec): the same script and voice, never read or paid twice; the pages, the
    storyboard, the pictures and the description are new. Its thumbnail stays.
    `recut: "touch"` (owner 2026-12-25: "keep this new one", only the real person was missing): the storyboard and every scene he
    approved stay; only the lines that change are written."""
    from .rebuild import Rebuild
    pid = str(spec["id"])
    job = Rebuild(root, database, pid)
    job.spec_path = spec_path
    touch = spec["recut"] == "touch"
    os.environ["GOLIDE_NEW_STORYBOARD"] = "0" if touch else "1"
    job.prepare()
    (job.work / "upload-metadata.json").unlink(missing_ok=True)
    (job.work / "edit" / "people.json").unlink(missing_ok=True)
    if touch:
        (job.work / "edit" / "keep-scenes").write_text("yes\n", encoding="utf-8")
    else:
        (job.work / "edit" / "keep-scenes").unlink(missing_ok=True)
        (job.work / "research.json").unlink(missing_ok=True)
        shutil.rmtree(job.work / "edit" / "sources", ignore_errors=True)
        database.execute("DELETE FROM stage_runs WHERE production_id=? AND stage IN ('research','sources-capture-v1')", (pid,))
    database.execute("DELETE FROM stage_runs WHERE production_id=? AND stage IN ('metadata','people-v1')", (pid,))
    for key in ("recut", "kept"):
        spec.pop(key, None)
    spec_path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
