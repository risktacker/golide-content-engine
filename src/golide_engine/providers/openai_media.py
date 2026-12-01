from __future__ import annotations

import base64
import subprocess
import tempfile
from contextlib import ExitStack
from pathlib import Path

from PIL import Image, ImageFile

from .base import ProviderOutput
from .openai_client import client
from ..visual_identity import VisualIdentity


class OpenAIImageProvider:
    def __init__(self, model: str = "gpt-image-2", quality: str = "medium"):
        self.model = model
        self.quality = quality

    @staticmethod
    def _identity() -> VisualIdentity:
        policy_path = Path.cwd() / "config" / "visual-identity.json"
        if not policy_path.exists():
            raise RuntimeError(
                "locked G$LIDE visual identity config is missing; image generation is blocked"
            )
        return VisualIdentity(policy_path)

    @classmethod
    def _locked_prompt(cls, prompt: str) -> str:
        """Apply the repository's locked visual identity to every generated image."""
        return cls._identity().apply(prompt)

    @classmethod
    def _references_for(
        cls,
        prompt: str,
        supplied: list[Path] | None,
        *,
        thumbnail: bool,
    ) -> list[Path]:
        identity = cls._identity()
        references = list(supplied or [])
        # A thumbnail is a branded host surface: it must never invent a replacement
        # person. Explicit avatar scenes get the same treatment. Ordinary subject
        # visuals do not receive the avatar reference, so the model is not encouraged
        # to insert a person where the story calls for a mechanism/object/diagram.
        # GOLIDE Black (2026-10-04): thumbnails are single-subject line art, not
        # the paper-cut avatar, so the avatar is attached only when asked for.
        if identity.requests_avatar(prompt):
            canonical = identity.canonical_avatar_reference()
            canonical_resolved = canonical.resolve()
            references = [
                item for item in references
                if item.resolve() != canonical_resolved
            ]
            references.insert(0, canonical)
        return references

    @staticmethod
    def _normalize_edit_references(references: list[Path], temp_dir: Path) -> list[Path]:
        """Normalize JPEG edit references to RGB PNG for the Images API.

        Keep the locked canonical bytes/checksum untouched. Prefer ffmpeg for the
        normal path, then recover legacy/truncated JPEG snapshots with Pillow in the
        temporary request directory only. This prevents one malformed cached JPEG
        from blocking thumbnail QA/upload while preserving the canonical identity.
        """
        normalized: list[Path] = []
        for index, source in enumerate(references):
            if source.suffix.lower() not in {".jpg", ".jpeg"}:
                normalized.append(source)
                continue

            target = temp_dir / f"reference-{index:02d}.png"
            command = [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(source),
                "-vf",
                "format=rgb24",
                str(target),
            ]
            try:
                subprocess.run(command, check=True)
            except subprocess.CalledProcessError as ffmpeg_error:
                payload = source.read_bytes()
                candidate = source
                if payload.startswith(b"\xff\xd8") and not payload.endswith(b"\xff\xd9"):
                    candidate = temp_dir / f"reference-{index:02d}-repaired.jpg"
                    candidate.write_bytes(payload + b"\xff\xd9")

                try:
                    ImageFile.LOAD_TRUNCATED_IMAGES = True
                    with Image.open(candidate) as image:
                        image.load()
                        image.convert("RGB").save(target, format="PNG")
                except Exception as pillow_error:
                    raise RuntimeError(
                        f"unable to decode image-edit reference {source}; "
                        "both ffmpeg and Pillow rejected the canonical bytes"
                    ) from pillow_error

                if not target.is_file() or target.stat().st_size == 0:
                    raise RuntimeError(
                        f"image-edit reference recovery produced no PNG for {source}"
                    ) from ffmpeg_error

            normalized.append(target)
        return normalized

    def _create(
        self,
        prompt: str,
        output: Path,
        size: str,
        reference_images: list[Path] | None,
        *,
        thumbnail: bool,
    ) -> ProviderOutput:
        references = self._references_for(prompt, reference_images, thumbnail=thumbnail)
        prompt = self._locked_prompt(prompt)
        if references:
            with tempfile.TemporaryDirectory(prefix="golide-image-ref-") as temp_name:
                normalized = self._normalize_edit_references(references, Path(temp_name))
                with ExitStack() as stack:
                    handles = [stack.enter_context(path.open("rb")) for path in normalized]
                    response = client().images.edit(
                        model=self.model,
                        image=handles,
                        prompt=prompt,
                        size=size,
                        quality=self.quality,
                    )
        else:
            response = client().images.generate(
                model=self.model,
                prompt=prompt,
                size=size,
                quality=self.quality,
            )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(base64.b64decode(response.data[0].b64_json))
        usage = getattr(response, "usage", None)
        if usage and hasattr(usage, "model_dump"):
            usage = usage.model_dump()
        elif usage and not isinstance(usage, dict):
            usage = None
        return ProviderOutput(output, getattr(response, "id", None), details=usage)

    def create_image(
        self,
        prompt: str,
        output: Path,
        size: str,
        reference_images: list[Path] | None = None,
    ) -> ProviderOutput:
        return self._create(
            prompt,
            output,
            size,
            reference_images,
            thumbnail=False,
        )

    def create_thumbnail(
        self,
        prompt: str,
        output: Path,
        size: str = "1536x1024",
        reference_images: list[Path] | None = None,
    ) -> ProviderOutput:
        return self._create(
            prompt,
            output,
            size,
            reference_images,
            thumbnail=True,
        )


def is_moderation_block(exc: BaseException) -> bool:
    """True when the image API refused a picture on safety grounds (not a real failure:
    the prompt or the drawn result touched a safety filter, e.g. pressurised tanks
    read as a weapon). Callers retry with a calmer prompt, then fall back."""
    text = str(exc).lower()
    return "moderation_blocked" in text or "rejected by the safety system" in text


SAFE_RETRY = (" Keep it calm and everyday: ordinary objects only, no weapons, no explosions, no fire, "
              "no smoke, no tanks, no gas cylinders, no blasts, no damage, no people in danger.")


class OpenAILineArtProvider:
    """Scene illustrations for GOLIDE Black videos.

    Deliberately bypasses the older paper-cut/navy identity wrapper: these
    prompts already lock the black line-art style (see vector.illustrate).
    """

    def __init__(self, model: str = "gpt-image-2", quality: str = "medium"):
        self.model = model
        self.quality = quality

    STRUCTURE_RULE = (" REFERENCE IMAGES: they show how the objects are really built (a real product, or a "
                      "sketch of how a coin, banknote, bank, shelf, card or contract is made). Copy ONLY the "
                      "structure: the "
                      "silhouette, proportions, number of legs, wheels or arms, and its distinctive "
                      "parts, so the drawing is unmistakably THIS product. Ignore its colours, lighting, "
                      "materials, background, people, text and logos; draw it entirely in the line-art "
                      "style above.")

    def create(self, prompt: str, output: Path, size: str, reference=None) -> ProviderOutput:
        """reference (2026-10-25): a picture of the real product, or (2026-10-28) a list of code-drawn
        structure sketches of money and business objects; used for shape only."""
        refs = [Path(r) for r in (reference if isinstance(reference, (list, tuple)) else [reference])
                if r is not None and Path(r).is_file()]
        if refs:
            from contextlib import ExitStack
            with ExitStack() as stack:
                handles = [stack.enter_context(r.open("rb")) for r in refs[:3]]
                response = client().images.edit(model=self.model, image=handles,
                                                prompt=prompt + self.STRUCTURE_RULE, size=size,
                                                quality=self.quality)
        else:
            response = client().images.generate(model=self.model, prompt=prompt, size=size, quality=self.quality)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(base64.b64decode(response.data[0].b64_json))
        return ProviderOutput(output, getattr(response, "id", None))


PRODUCT_SHOT_RULES = (
    "A photorealistic product render of the REAL product, like the maker's own launch "
    "pictures: exact shape, proportions, materials, colours, buttons, cameras and seams of "
    "THIS model (use the reference image for its true structure). One product only, whole and "
    "centred, a clear three-quarter view, soft studio light with gentle reflections, crisp "
    "edges. If it has a screen, the screen is on and shows a plain colourful wallpaper. No "
    "text, no words, no logos, no hands, no people, no props, no floor, no shadow, nothing "
    "else in the picture: a fully transparent background."
)


def cut_out(path: Path) -> None:
    """Make sure the product sits on a clear background: when the model returned an opaque
    picture, the flat background colour seen at the corners is keyed out."""
    img = Image.open(path).convert("RGBA")
    if img.getchannel("A").getextrema()[0] < 10:
        return                                  # already transparent (the usual case)
    import numpy as np
    from scipy import ndimage

    a = np.asarray(img).astype(np.int32)
    rgb = a[..., :3]
    corners = np.concatenate([rgb[:8, :8].reshape(-1, 3), rgb[:8, -8:].reshape(-1, 3),
                              rgb[-8:, :8].reshape(-1, 3), rgb[-8:, -8:].reshape(-1, 3)])
    bg = np.median(corners, axis=0)
    near = np.abs(rgb - bg).sum(axis=2) < 40
    labels, _ = ndimage.label(near)
    edge = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))) - {0}
    background = np.isin(labels, list(edge))
    alpha = np.where(background, 0, 255).astype(np.float32)
    alpha = ndimage.gaussian_filter(alpha, 1.0)
    out = np.dstack([rgb, alpha]).clip(0, 255).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(path)


class OpenAIProductProvider:
    """Full-colour real-product pictures (owner direction 2026-10-31: "the real product
    showing its action"), shown whole by the renderer as plates (vector.illustrate.load_plate)."""

    def __init__(self, model: str = "gpt-image-2", quality: str = "medium"):
        self.model = model
        self.quality = quality

    def create(self, prompt: str, output: Path, size: str, reference=None) -> ProviderOutput:
        import json

        full = prompt.strip() + " " + PRODUCT_SHOT_RULES
        refs = [Path(r) for r in (reference if isinstance(reference, (list, tuple)) else [reference])
                if r is not None and Path(r).is_file()]
        kwargs = dict(model=self.model, prompt=full, size=size, quality=self.quality)
        with ExitStack() as stack:
            if refs:
                kwargs["image"] = [stack.enter_context(r.open("rb")) for r in refs[:3]]
            call = client().images.edit if refs else client().images.generate
            try:
                response = call(**kwargs, background="transparent", output_format="png")
            except Exception as exc:  # a model without transparent output: cut it out ourselves
                if "background" not in str(exc) and "output_format" not in str(exc):
                    raise
                response = call(**kwargs)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(base64.b64decode(response.data[0].b64_json))
        cut_out(output)
        output.with_suffix(".plate.json").write_text(json.dumps({"kind": "product"}) + "\n", encoding="utf-8")
        return ProviderOutput(output, getattr(response, "id", None))


class OpenAIVoiceProvider:
    def __init__(self, model: str = "gpt-4o-mini-tts", voice: str = "cedar", instructions: str = ""):
        self.model = model
        self.voice = voice
        self.instructions = instructions

    def synthesize(self, script: str, output: Path) -> ProviderOutput:
        output.parent.mkdir(parents=True, exist_ok=True)
        with client().audio.speech.with_streaming_response.create(
            model=self.model, voice=self.voice, input=script,
            instructions=self.instructions, response_format="wav",
        ) as response:
            response.stream_to_file(output)
        return ProviderOutput(output, None)


class OpenAICaptionProvider:
    def __init__(self, model: str = "whisper-1"):
        self.model = model

    def transcribe_words(self, audio: Path, prompt: str = "") -> ProviderOutput:
        """2026-12-01 (owner: OpenAI stops on 12 December): when OpenAI cannot answer, the words and their times are
        read on the machine itself with Whisper (faster-whisper, free), the same shape out."""
        try:
            return self._openai_words(audio, prompt)
        except Exception as error:  # noqa: BLE001
            import json
            print(json.dumps({"status": "captions_fallback", "to": "local whisper", "error": str(error)[:160]}))
            return local_words(audio, prompt)

    def _openai_words(self, audio: Path, prompt: str = "") -> ProviderOutput:
        # The prompt teaches the transcriber how to spell names it would otherwise
        # guess (GOLIDE, product and company names from the script).
        extra = {"prompt": prompt[:900]} if prompt.strip() else {}
        # The API refuses files over 25 MB (2026-10-10: a 5:09 WAV was 26.2 MB and
        # the long video failed). Speech-to-text only needs a small mono copy;
        # timing is identical, and the original is still what the video uses.
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            small = Path(tmp) / "speech.mp3"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio), "-vn", "-ac", "1",
                            "-ar", "16000", "-b:a", "48k", str(small)], check=True)
            with small.open("rb") as handle:
                response = client().audio.transcriptions.create(
                    model=self.model, file=handle, response_format="verbose_json",
                    timestamp_granularities=["word"], **extra,
                )
        words = [
            {"word": item.word, "start": float(item.start), "end": float(item.end)}
            for item in response.words
        ]
        return ProviderOutput(words, getattr(response, "id", None))


def local_words(audio: Path, prompt: str = "") -> ProviderOutput:
    """Word timings from faster-whisper on the render machine (CPU, int8; installed on first use)."""
    import subprocess
    import sys
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper>=1.0"], check=True)
        from faster_whisper import WhisperModel
    import numpy as np
    model = WhisperModel("small.en", device="cpu", compute_type="int8")
    # decoded here with ffmpeg (16 kHz mono): the av package pinned for the video tools cannot open it for whisper
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    samples = np.frombuffer(pcm, dtype=np.float32).copy()
    segments, _info = model.transcribe(samples, word_timestamps=True, initial_prompt=(prompt[:900] or None),
                                       vad_filter=False, beam_size=5)
    words = [{"word": w.word.strip(), "start": float(w.start), "end": float(w.end)}
             for seg in segments for w in (seg.words or []) if w.word.strip()]
    if not words:
        raise RuntimeError("local whisper heard no words")
    return ProviderOutput(words, None)
