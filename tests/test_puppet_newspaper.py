"""Owner 2026-12-07: the newspaper puppet shot only on lines about news; a table shot shows what the line names."""
from golide_engine.stickman import scene

CAST = {"a": {"skin": 1}}


def table(items=None):
    shot = {"kind": "table", "chars": [{"id": "a"}]}
    if items is not None:
        shot["items"] = items
    return {"cast": CAST, "shot": shot}


def test_unrelated_line_is_sent_back():
    try:
        scene.shot_from(table(), "Some end up in your lab in St Petersburg.")
    except ValueError as e:
        assert "names no newspaper" in str(e)
    else:
        raise AssertionError("an unrelated line kept its table shot")


def test_news_line_keeps_newspaper():
    _, shot = scene.shot_from(table(), "The story made headlines in every paper.")
    assert shot["items"] == [{"type": "newspaper"}]


def test_newspaper_swapped_for_what_is_named():
    _, shot = scene.shot_from(table([{"type": "newspaper"}]), "and the player's phone buzzes a quarter second before")
    assert shot["items"][0]["type"] == "phone"


def test_without_text_nothing_changes():
    _, shot = scene.shot_from(table())
    assert "items" not in shot
