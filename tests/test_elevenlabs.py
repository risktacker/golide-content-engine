import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from golide_engine.providers.elevenlabs import ElevenLabsVoiceProvider, alignment_to_words


class _Headers(dict):
    pass


class _Response:
    def __init__(self, payload):
        self.payload = payload
        self.headers = _Headers({"request-id": "req-1"})

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class ElevenLabsProviderTests(unittest.TestCase):
    def test_character_alignment_becomes_word_alignment(self):
        alignment = {
            "characters": list("One bit."),
            "character_start_times_seconds": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7],
            "character_end_times_seconds": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8],
        }
        self.assertEqual(
            [
                {"word": "One", "start": 0.0, "end": 0.3},
                {"word": "bit.", "start": 0.4, "end": 0.8},
            ],
            alignment_to_words(alignment),
        )

    def test_synthesis_writes_audio_and_returns_native_words(self):
        text = (
            "Your USB port looks harmless. Five volts sounds tiny, but that number matters more "
            "than it seems. So what changes when the wrong device answers back?"
        )
        characters = list(text)
        starts = [round(index * 0.01, 4) for index in range(len(characters))]
        ends = [round((index + 1) * 0.01, 4) for index in range(len(characters))]
        alignment = {
            "characters": characters,
            "character_start_times_seconds": starts,
            "character_end_times_seconds": ends,
        }
        response = {
            "audio_base64": base64.b64encode(b"audio").decode("ascii"),
            "normalized_alignment": alignment,
        }
        provider = ElevenLabsVoiceProvider("eleven_multilingual_v2", "voice-id")
        with tempfile.TemporaryDirectory() as temp, patch.dict(
            os.environ, {"ELEVENLABS_API_KEY": "test-key"}
        ), patch(
            "golide_engine.providers.elevenlabs.urlopen", return_value=_Response(response)
        ):
            output = Path(temp) / "narration.mp3"
            result = provider.synthesize(text, output)
            self.assertEqual(b"audio", output.read_bytes())
            self.assertEqual("Your", result.details["words"][0]["word"])
            self.assertEqual(len(text), result.details["characters"])
            self.assertEqual("req-1", result.request_id)

    def test_openrouter_key_sends_the_read_there(self):
        """Owner 2027-01-02: the same voice through OpenRouter; its words keep their times and no cue is left in them."""
        text = ("[excited] Your USB port looks harmless. Five volts sounds tiny, but that number matters more "
                "than it seems. So what changes when the wrong device answers back?")
        words = [{"text": w, "start": i * 0.3, "end": i * 0.3 + 0.2} for i, w in enumerate(text.split())]
        sent = []

        def answer(request, timeout=0):
            sent.append(request)
            return _Response({"audio": base64.b64encode(b"audio").decode("ascii"), "words": words})

        provider = ElevenLabsVoiceProvider("eleven_v4", "voice-id", voice_settings={"stability": 0.5})
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"OPENROUTER_API_KEY": "or-key"}), patch(
                "golide_engine.providers.elevenlabs.urlopen", side_effect=answer):
            result = provider.synthesize(text, Path(temp) / "narration.mp3")
        body = json.loads(sent[0].data)
        self.assertEqual(1, len(sent))
        self.assertEqual("https://openrouter.ai/api/v1/audio/speech", sent[0].full_url)
        self.assertEqual(("elevenlabs/eleven-v4", "voice-id"), (body["model"], body["voice"]))
        self.assertEqual(0.5, body["provider"]["options"]["elevenlabs"]["voice_settings"]["stability"])
        self.assertEqual("Your", result.details["words"][0]["word"])
        self.assertEqual("openrouter", result.details["route"])

    def test_out_of_credit_the_other_door_reads(self):
        """Owner 2027-01-02: OpenRouter and ElevenLabs stand in for each other; any other failure is never sent twice."""
        import io
        from urllib.error import HTTPError
        text = ("Your USB port looks harmless. Five volts sounds tiny, but that number matters more "
                "than it seems. So what changes when the wrong device answers back?")
        n = len(text)
        native = {"audio_base64": base64.b64encode(b"audio").decode("ascii"), "alignment": {
            "characters": list(text), "character_start_times_seconds": [i * 0.01 for i in range(n)],
            "character_end_times_seconds": [(i + 1) * 0.01 for i in range(n)]}}
        for code, reads in ((402, 2), (502, 1)):
            asked = []

            def answer(request, timeout=0):
                asked.append(request.full_url)
                if "openrouter" in request.full_url:
                    raise HTTPError(request.full_url, code, "no", {}, io.BytesIO(b"{}"))
                return _Response(native)

            provider = ElevenLabsVoiceProvider("eleven_v4", "voice-id")
            with tempfile.TemporaryDirectory() as temp, patch.dict(
                    os.environ, {"OPENROUTER_API_KEY": "a", "ELEVENLABS_API_KEY": "b"}), patch(
                    "golide_engine.providers.elevenlabs.urlopen", side_effect=answer):
                if code == 402:
                    self.assertEqual("elevenlabs", provider.synthesize(text, Path(temp) / "n.mp3").details["route"])
                else:
                    with self.assertRaises(Exception):
                        provider.synthesize(text, Path(temp) / "n.mp3")
            self.assertEqual(reads, len(asked))

    def test_production_direction_is_blocked_before_network(self):
        provider = ElevenLabsVoiceProvider("eleven_multilingual_v2", "voice-id")
        bad = (
            "Narrator: This line should never be spoken. Visual: show the circuit. "
            "The remaining words make this deliberately long enough to look like a real narration payload."
        )
        with tempfile.TemporaryDirectory() as temp, patch(
            "golide_engine.providers.elevenlabs.urlopen"
        ) as network:
            with self.assertRaises(ValueError):
                provider.synthesize(bad, Path(temp) / "narration.mp3")
            network.assert_not_called()

    def test_request_character_ceiling_fails_before_network(self):
        provider = ElevenLabsVoiceProvider(
            "eleven_multilingual_v2", "voice-id", max_characters_per_request=3
        )
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                provider.synthesize("Four", Path(temp) / "narration.mp3")


if __name__ == "__main__":
    unittest.main()
