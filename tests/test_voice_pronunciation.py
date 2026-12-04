"""golidee.com said one fixed way (owner 2026-12-03: the AI voice said it two ways in two videos)."""
from golide_engine.providers.elevenlabs import ElevenLabsVoiceProvider as V


def test_the_written_word_is_read_as_the_fixed_spelling_and_timed_as_the_written_word():
    text = "These 3D blocks are free on golidee.com, link in the description. Golidee is ours."
    said = V.spoken_form(text)
    assert "golidee" not in said.lower() and "Go-lie-dee dot com," in said and said.endswith("Go-lie-dee is ours.")
    words = [{"word": w, "start": float(i), "end": i + 0.5} for i, w in enumerate(said.split())]
    back = V.written_words(words)
    assert [w["word"].lower() for w in back] == text.lower().split()
    i = [w["word"] for w in back].index("golidee.com,")
    assert back[i]["start"] == 6.0 and back[i]["end"] == 8.5      # "Go-lie-dee" at 6, "com," ends 8.5
