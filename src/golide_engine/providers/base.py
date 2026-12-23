from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


@dataclass(frozen=True)
class ProviderOutput:
    value: Any
    request_id: str | None = None
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    details: dict[str, Any] | None = None


class ResearchProvider(Protocol):
    def research(self, brief: str) -> ProviderOutput: ...


class ScriptProvider(Protocol):
    def write_script(self, brief: str, research_packet: str) -> ProviderOutput: ...


class AssetProvider(Protocol):
    def create_image(self, prompt: str, output: Path, size: str, reference_images: list[Path] | None = None) -> ProviderOutput: ...


class VoiceProvider(Protocol):
    def synthesize(self, script: str, output: Path) -> ProviderOutput: ...


class CaptionProvider(Protocol):
    def transcribe_words(self, audio: Path, prompt: str = "") -> ProviderOutput: ...


class ThumbnailProvider(Protocol):
    def create_thumbnail(self, prompt: str, output: Path, size: str, reference_images: list[Path] | None = None) -> ProviderOutput: ...


@dataclass(frozen=True)
class PublishRequest:
    post_id: str
    variant_id: str
    platform: str
    body: str
    title: str = ""
    media_ref: str | None = None
    parts: tuple[str, ...] = ()
    cover_url: str | None = None  # Reels cover image (signed HTTPS URL)
    extra_media: tuple[str, ...] = ()  # further carousel images (signed HTTPS URLs)
    trial: str | None = None  # Instagram trial reel: "MANUAL" or "SS_PERFORMANCE" (owner 2026-12-09, GoClip)
    link: str | None = None   # Facebook: a link post, shown as a card with the page's picture (owner 2026-12-23, announcements)


@dataclass(frozen=True)
class PublishResult:
    content_id: str
    url: str | None = None
    warning: str | None = None  # published, but not as intended (e.g. carousel fell back to one image)


class SocialProvider(Protocol):
    platform: str

    def publish(self, request: PublishRequest) -> PublishResult:
        """Publish one normalized platform variant and return its remote identity."""
        ...
