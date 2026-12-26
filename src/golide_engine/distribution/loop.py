"""The posting loop (owner 2026-12-15): every platform waits a random 30-40 minutes between posts, only inside posting
hours, up to its daily cap; a platform without its keys is skipped and named in the report. State and queues live in
R2 (loop/state.json, loop/queue-<platform>.json); the log in loop/log-<day>.jsonl."""
from __future__ import annotations

import json
import random
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from .adapters import KEYED, MissingKeys, Post

ROOT = Path(__file__).resolve().parents[3]
LUSAKA = timezone(timedelta(hours=2))
STUDIO = ("x", "instagram", "facebook", "linkedin")


def config(root: Path = ROOT) -> dict[str, Any]:
    return json.loads((root / "config" / "distribution.json").read_text(encoding="utf-8"))


def next_time(now: datetime, gap: list[int], rng: random.Random) -> datetime:
    return now + timedelta(minutes=rng.uniform(float(gap[0]), float(gap[1])))


def in_hours(now: datetime, hours: list[int]) -> bool:
    h = now.astimezone(LUSAKA).hour
    return hours[0] <= h < hours[1]


def due(cfg: dict[str, Any], state: dict[str, Any], now: datetime) -> list[str]:
    """Platforms whose turn it is: on the loop, inside hours, under the day's cap, past their next time."""
    if not cfg.get("on", True):           # the owner's switch (2026-12-26): nothing is drafted, drawn or posted
        return []
    if not in_hours(now, cfg.get("hours_lusaka", [7, 23])):
        return []
    day = now.astimezone(LUSAKA).date().isoformat()
    out = []
    for name, p in cfg["platforms"].items():
        if not p.get("loop"):
            continue
        st = state.get(name) or {}
        count = st.get("count", 0) if st.get("day") == day else 0
        if count >= int(p.get("daily_cap", 10)):
            continue
        at = st.get("next_at")
        if at and datetime.fromisoformat(at) > now:
            continue
        out.append(name)
    return out


class Store:
    """R2-backed JSON (state, queues, log)."""

    def __init__(self, r2):
        self.r2 = r2

    def get(self, key: str, default):
        try:
            with urllib.request.urlopen(self.r2.resolve(f"r2://{key}", expires_seconds=300), timeout=30) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001 - missing is empty
            return default

    def put(self, key: str, value) -> None:
        self.r2.put_object(key, json.dumps(value, indent=1).encode(), "application/json")


def run(store: Store, publish: Callable[[str, Post], str], drafter: Callable[[str, str, list[str]], list[dict]],
        card: Callable[[dict, str], str | None], now: datetime | None = None, rng: random.Random | None = None,
        cfg: dict | None = None, ready: Callable[[str], str | None] = lambda name: None) -> list[dict[str, Any]]:
    """One pass: post for every platform whose turn it is. Returns a report line per platform touched."""
    now = now or datetime.now(timezone.utc)
    rng = rng or random.Random()
    cfg = cfg or config()
    state = store.get("loop/state.json", {})
    day = now.astimezone(LUSAKA).date().isoformat()
    report = []
    for name in due(cfg, state, now):
        p = cfg["platforms"][name]
        st = state.get(name) or {}
        queue = store.get(f"loop/queue-{name}.json", [])
        try:
            lack = ready(name)          # no drafting (no model spend) for a platform that cannot post yet
            if lack:
                raise MissingKeys(lack)
            if not cfg.get("live", False) and len(store.get(f"loop/dry-{name}.json", [])) >= int(cfg.get("dry_samples", 3)):
                # dry run: a few samples are enough for the owner's review; nothing more is drafted (no spend)
                report.append({"platform": name, "status": "waiting_for_approval"})
                st["next_at"] = (now + timedelta(hours=6)).isoformat()
                state[name] = st
                continue
            # posts drafted before the designs (no "design") are dropped, never posted (owner 2026-12-17)
            queue = [q for q in queue if q.get("v") == 2]
            if not queue:
                queue = [dict(q, v=2) for q in drafter(name, p.get("kind", "short"), st.get("recent", []))]
            if not queue:
                raise RuntimeError("no post drafted")
            item = queue.pop(0)
            image = card(item, name) if (p.get("kind") == "card" or p.get("media") in ("image", "reel")) else None
            post = Post(platform=name, text=item["text"], replies=list(item.get("replies") or []),
                        title=item.get("title", ""), link=item.get("link", ""), image_url=image)
            if cfg.get("live", False):
                ref = publish(name, post)
            else:                      # dry run: kept for the owner's review, nothing is posted
                ref = "dry-run"
                store.put(f"loop/dry-{name}.json", store.get(f"loop/dry-{name}.json", [])[-19:] + [
                    {"text": post.text, "replies": post.replies, "link": post.link, "title": post.title,
                     "image": post.image_url, "at": now.isoformat()}])
            st.update(day=day, count=(st.get("count", 0) if st.get("day") == day else 0) + 1,
                      recent=(st.get("recent", []) + [item["text"][:160]])[-40:], last_error="")
            report.append({"platform": name, "status": "posted" if ref != "dry-run" else "drafted", "ref": ref,
                           **({} if ref != "dry-run" else {"text": post.text, "replies": post.replies, "link": post.link,
                                                            "image": post.image_url})})
            store.put(f"loop/queue-{name}.json", queue)
        except MissingKeys as e:       # keys not set yet: try again in a few hours, not every pass
            st["last_error"] = str(e)
            st["next_at"] = (now + timedelta(hours=3)).isoformat()
            report.append({"platform": name, "status": "waiting_for_keys", "why": str(e)})
            state[name] = st
            continue
        except Exception as e:  # noqa: BLE001 - one platform never stops the others
            st["last_error"] = str(e)[:300]
            report.append({"platform": name, "status": "failed", "why": str(e)[:300]})
            if str(e) == "no post drafted":     # drafting costs money: wait for fresh news, not 30 minutes
                st["next_at"] = (now + timedelta(hours=3)).isoformat()
                state[name] = st
                continue
        st["next_at"] = next_time(now, cfg.get("gap_minutes", [30, 40]), rng).isoformat()
        state[name] = st
    store.put("loop/state.json", state)
    if report:
        log = store.get(f"loop/log-{day}.json", [])
        store.put(f"loop/log-{day}.json", log + [dict(r, at=now.isoformat()) for r in report])
    return report


def studio_publisher():
    """X, Instagram, Facebook and LinkedIn through the Studio logins; the rest through their keys."""
    from ..providers.base import PublishRequest
    from ..providers.social_factory import provider_from_studio_credentials
    from ..studio_bridge import StudioBridge
    import os
    bridge = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com"))
    cache: dict[str, Any] = {}

    def publish(name: str, post: Post) -> str:
        if name in STUDIO:
            if name not in cache:
                try:
                    cache[name] = provider_from_studio_credentials(name, bridge.social_credentials(name))
                except Exception as e:  # noqa: BLE001
                    raise MissingKeys(f"{name} is not connected in Studio ({str(e)[:120]})") from e
            body = post.text
            parts = tuple(post.replies) if name == "x" else ()
            if name != "x" and post.replies:
                body = "\n\n".join([post.text, *post.replies])
            trial = None
            if name == "instagram" and post.image_url and ".mp4" in post.image_url.split("?")[0]:
                # owner 2026-12-17: Instagram posts go out as trial reels, the same as GoClip's reels
                from ..orchestration.studio_social import _instagram_trial
                trial = _instagram_trial()
            video = bool(post.image_url) and ".mp4" in post.image_url.split("?")[0]
            req = PublishRequest(post_id=f"loop-{name}", variant_id=f"loop-{name}-{datetime.now().timestamp():.0f}",
                                 platform=name, body=body, title="" if video else post.title,   # no title = a Reel on Facebook
                                 media_ref=post.image_url, parts=parts,
                                 trial=trial)
            return cache[name].publish(req).content_id
        return KEYED[name](post)
    return publish


_studio_ok: dict[str, str | None] = {}


def keys_ready(name: str) -> str | None:
    """Why a platform cannot post yet (None = ready). Owner 2026-12-16 ("we are not spending 0.01 uselessly"): Studio
    platforms are asked BEFORE anything is drafted, so a platform that is not connected never costs a model call."""
    if name in STUDIO:
        if name not in _studio_ok:
            import os
            from ..studio_bridge import StudioBridge
            try:
                StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com")).social_credentials(name)
                _studio_ok[name] = None
            except Exception as e:  # noqa: BLE001
                _studio_ok[name] = f"{name} is not connected in Studio ({str(e)[:100]})"
        return _studio_ok[name]
    from .adapters import missing
    lack = missing(name)
    return ("missing " + ", ".join(lack)) if lack else None


def load_studio_keys() -> list[str]:
    """Owner 2026-12-16: keys are pasted once on Studio's Connections page; the loop reads them at the start of a run
    (a GitHub secret with the same name still wins). Returns the names loaded."""
    import os
    from ..studio_bridge import StudioBridge
    try:
        values = StudioBridge(os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com")).keyed_credentials()
    except Exception:  # noqa: BLE001 - no keys from Studio: platforms just wait for them
        return []
    loaded = []
    for name, value in values.items():
        if not os.getenv(name, "").strip():
            os.environ[name] = value
            loaded.append(name)
    return loaded
