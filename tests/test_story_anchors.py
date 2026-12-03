from golide_engine.engine.source_capture import off_story, story_anchors


def test_opus_in_a_claude_story_needs_claude_on_the_page():
    names = ["Claude Code", "Anthropic", "Opus", "Sonnet"]
    a = story_anchors(names, "Opus")
    assert a == ["Claude Code", "Anthropic"]
    assert off_story("vitajte v opus hudba cd vinyl", a)
    assert off_story("claude opus 5.5 by anthropic", a) is None


def test_the_lead_subject_is_not_checked():
    assert story_anchors(["Higgsfield", "Nano Banana"], "Higgsfield") == []
