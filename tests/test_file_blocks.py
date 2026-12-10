from types import SimpleNamespace as N

from golide_engine.edit.editor import _glued_pairs, file_of


def test_file_like_object_becomes_a_real_file():
    doc = file_of("Project CLAUDE.md", [{"name": "project rule"}, {"name": "page"}], "Project CLAUDE.md", "")
    assert doc["name"] == "CLAUDE.md" and "- Project rule" in doc["lines"]
    assert file_of("habit tracker folder", [], "", "") is None
    assert file_of("battery", [], "", "") is None


def test_glued_caption_words_split_on_script_words():
    pairs = _glued_pairs([N(text="Claude reads it at the start")])
    assert pairs["claudereads"] == ("Claude", "reads")
    assert "claude" not in pairs
