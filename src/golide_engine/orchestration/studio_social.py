from __future__ import annotations

import os
from datetime import datetime, timezone

from golide_engine.providers.base import PublishRequest
from golide_engine.providers.social_factory import provider_from_studio_credentials
from golide_engine.storage.r2 import r2_store_from_environment
from golide_engine.studio_bridge import StudioBridge


class StudioSocialPublisher:
    """Publish due D1-backed static posts from the credentialed Actions runtime."""

    def __init__(self, *, bridge: StudioBridge | None = None):
        self.bridge = bridge or StudioBridge(
            os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com")
        )
        self.providers = {}
        self.provider_errors: dict[str, str] = {}
        for platform in ("instagram", "facebook", "linkedin", "x", "tiktok"):
            try:
                credential = ({"api_key": self.bridge.keyed_credentials().get("BUFFER_API_KEY", "")} if platform == "tiktok"
                              else self.bridge.social_credentials(platform))
                provider = provider_from_studio_credentials(platform, credential)
            except Exception as exc:
                # A disconnected provider must not block the other routes, but the real
                # reason (expired token, reconnect needed) is kept for Studio.
                self.provider_errors[platform] = str(exc)[:300] or exc.__class__.__name__
                continue
            self.providers[provider.platform] = provider
        self.media_store = r2_store_from_environment()
        if self.media_store is None:
            raise RuntimeError("R2 temporary storage is required for social publishing")

    def run_due(
        self,
        *,
        now: datetime | None = None,
        max_posts: int = 10,
    ) -> list[dict]:
        moment = now or datetime.now(timezone.utc)
        results: list[dict] = []

        for _ in range(max_posts):
            post = self.bridge.claim_due_social(moment)
            if not post:
                break

            last_status = post.get("status", "publishing")
            media_refs = {
                str(item.get("media_ref"))
                for item in post.get("variants", [])
                if item.get("media_ref")
            } | {
                str(part).split(":", 1)[1]
                for item in post.get("variants", [])
                for part in item.get("parts") or ()
                if str(part).startswith(("cover:r2://", "slide:r2://"))
            }

            for variant in post.get("variants", []):
                platform = str(variant.get("platform", "")).strip().lower()
                if platform == "youtube":
                    # Shorts reach YouTube through the production upload; the
                    # variant only records that video id ("youtube:<id>").
                    video_id = next(
                        (str(part)[8:] for part in variant.get("parts") or ()
                         if str(part).startswith("youtube:")),
                        "",
                    )
                    updated = self.bridge.report_social_variant(
                        post["id"],
                        variant["id"],
                        status="published" if video_id else "failed",
                        remote_id=video_id or None,
                        url=f"https://youtu.be/{video_id}" if video_id else None,
                        error=None if video_id else "YouTube is uploaded by the production run",
                    )
                    last_status = updated["status"]
                    continue
                provider = self.providers.get(platform)
                if provider is None:
                    updated = self.bridge.report_social_variant(
                        post["id"],
                        variant["id"],
                        status="failed",
                        error=f"{platform} is not connected: "
                              + self.provider_errors.get(platform, "no saved login in Studio")
                              + " (reconnect it in Studio)",
                    )
                    last_status = updated["status"]
                    continue

                try:
                    raw_ref = str(variant.get("media_ref") or "").strip()
                    media_url = (
                        self.media_store.resolve(raw_ref, expires_seconds=3600)
                        if raw_ref
                        else None
                    )
                    cover_ref = next(
                        (str(part)[6:] for part in variant.get("parts") or ()
                         if str(part).startswith("cover:")),
                        "",
                    )
                    cover_url = (
                        self.media_store.resolve(cover_ref, expires_seconds=3600)
                        if cover_ref.startswith("r2://") else None
                    )
                    extra_media = tuple(
                        self.media_store.resolve(str(part)[6:], expires_seconds=3600)
                        for part in variant.get("parts") or ()
                        if str(part).startswith("slide:r2://")
                    )
                    request = PublishRequest(
                        post_id=post["id"],
                        variant_id=variant["id"],
                        platform=platform,
                        body=str(variant.get("body") or ""),
                        title=str(variant.get("title") or ""),
                        media_ref=media_url,
                        parts=tuple(p for p in (variant.get("parts") or ())
                                    if not str(p).startswith(("cover:", "slide:"))),
                        cover_url=cover_url,
                        extra_media=extra_media,
                        trial=_instagram_trial() if platform == "instagram" else None,
                    )
                    published = provider.publish(request)
                except Exception as exc:
                    updated = self.bridge.report_social_variant(
                        post["id"],
                        variant["id"],
                        status="failed",
                        error=str(exc) or exc.__class__.__name__,
                    )
                else:
                    updated = self.bridge.report_social_variant(
                        post["id"],
                        variant["id"],
                        status="published",
                        remote_id=published.content_id,
                        url=published.url,
                        error=getattr(published, "warning", None),
                    )
                last_status = updated["status"]

            if last_status == "published":
                deleted: list[str] = []
                for ref in sorted(media_refs):
                    try:
                        self.media_store.delete(ref)
                    except Exception:
                        continue
                    deleted.append(ref)
                if deleted:
                    self.bridge.mark_media_deleted(deleted)

            results.append({
                "post_id": post["id"],
                "status": last_status,
            })

        return results


def _instagram_trial() -> str | None:
    """Owner 2026-12-09: Instagram reels go out as trial reels (non-followers first); he shares the good ones to his
    profile in the app. config/edit-engine.json "instagram_trial": "MANUAL" | "SS_PERFORMANCE". Owner 2026-12-26: "they
    should only go as trial": an unreadable or empty setting is a trial too, never a public reel."""
    import json
    from pathlib import Path

    try:
        cfg = json.loads((Path(__file__).resolve().parents[3] / "config" / "edit-engine.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "MANUAL"
    value = str(cfg.get("instagram_trial") or "").strip().upper()
    return value if value in {"MANUAL", "SS_PERFORMANCE"} else "MANUAL"
