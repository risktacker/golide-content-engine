"""Owner 2026-12-12: read one hand-written script with the house AI voice (Mark, Eleven v4, one read) and save the
voice and its word timings. Used for videos made outside the schedule (the Fiverr gig showreel)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from golide_engine.providers.elevenlabs import ElevenLabsVoiceProvider  # noqa: E402


def main(script_path: str, out_dir: str) -> None:
    cfg = json.loads((ROOT / "config" / "providers.json").read_text(encoding="utf-8"))["voice"]
    voice = ElevenLabsVoiceProvider(model=cfg["model"], voice_id=cfg["voice_id"],
                               voice_settings=cfg.get("voice_settings"),
                               max_characters_per_request=cfg.get("max_characters_per_request", 9800),
                               monthly_character_limit=cfg.get("monthly_character_limit", 115000), hook_takes=1)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    result = voice.synthesize(Path(script_path).read_text(encoding="utf-8"), out / "voice.mp3")
    d = result.details
    (out / "words.json").write_text(json.dumps(d["words"], indent=1), encoding="utf-8")
    print(f"READ: {d['characters']} characters, {d['duration_seconds']:.1f} s, {len(d['words'])} words")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
