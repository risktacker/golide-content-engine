"""TikTok for Studio's videos and GoClip's clips, through Buffer (owner 2026-12-23): the key he saved on Connections."""
from __future__ import annotations

import re

from .base import PublishRequest, PublishResult, SocialProvider
from .meta import _require_publish_enabled


class TikTokProvider(SocialProvider):
    platform = "tiktok"

    def __init__(self, *, api_key: str):
        self.api_key = api_key.strip()
        if not self.api_key:
            raise ValueError("the Buffer API key is not saved in Studio")

    def publish(self, request: PublishRequest) -> PublishResult:
        from ..distribution.adapters import tiktok_post
        _require_publish_enabled()
        if not request.media_ref:
            raise ValueError("a TikTok post needs its video")
        if re.search(r"\.(jpe?g|png|webp)$", request.media_ref.split("?")[0], re.I):
            raise ValueError("only videos go to TikTok")
        ref, link = tiktok_post(self.api_key, request.body, request.title, request.media_ref, video=True)
        return PublishResult(content_id=ref, url=link or None)
