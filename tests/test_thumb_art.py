from golide_engine.vector import thumb_art as A


def test_schema_lists_every_pose_and_reaction():
    g = A.DESIGN["properties"]["goli"]["properties"]
    assert set(g["pose"]["enum"]) == set(A.POSES) and "smug" in g["expression"]["enum"]


def test_items_draw_to_html_without_a_browser():
    a = A.Art("t", icons={}, pages=[])
    assert A._item({"kind": "text", "text": "LIMIT HIT", "x": 10, "y": 10, "w": 500, "size": 150,
                    "color": "#ffffff", "style": "outline"}, a).count('data-qa="title"') == 1
    assert A._item({"kind": "logo", "name": "Nope"}, a) == ""          # never a made-up logo
    assert A._item({"kind": "page", "index": 3}, a) == ""              # never a page we do not have
    assert "marker-end" in A._item({"kind": "arrow", "x": 0, "y": 0, "x2": 100, "y2": 100, "color": "#ff0000"}, a)


def test_a_logo_on_goli_face_moves_off_it():
    from PIL import Image
    cut = Image.new("RGBA", (400, 800), (0, 0, 0, 0))
    cut.paste((200, 100, 50, 255), (100, 40, 300, 300))          # his head
    items = A._clear_face([{"kind": "logo", "x": 800, "y": 100, "size": 150}], cut, 900, 800)
    x = items[0]["x"]
    assert x + 150 <= 900 - 200 + 100 - 14 or x >= 900 - 200 + 300 + 14


def test_bad_news_never_gets_a_happy_face():
    d = {"feeling": "frustrated", "goli": {"pose": "shock", "expression": "astonished"},
         "items": [{"kind": "text", "text": "LIMIT HIT"}]}
    assert A.match_face(d, "Unfortunately, Claude Code Limits Are Too Easy to Hit")["goli"]["expression"] == "disappointed"
    good = {"goli": {"pose": "thumbs_up", "expression": "excited"}, "items": [{"kind": "text", "text": "IT'S FREE"}]}
    assert A.match_face(good, "Claude Code is now free")["goli"]["expression"] == "excited"


def test_weak_words_refuse_bare_number_and_filler():
    from golide_engine.vector import thumb_art as A
    d = {"items": [{"kind": "text", "text": "0"}, {"kind": "text", "text": "CODE?"}]}
    assert any("bare number" in w for w in A.weak_words(d))
    assert A.weak_words({"items": [{"kind": "text", "text": "HOW?"}]})
    assert not A.weak_words({"items": [{"kind": "change", "text": "GIANT", "old": "LAB"},
                                       {"kind": "text", "text": "IN 5 YEARS"}]})


def test_good_news_gets_a_face_that_shows_it():
    from golide_engine.vector import thumb_art as A
    d = {"feeling": "amazed at the rise", "goli": {"expression": "sleepy", "pose": "point"}, "items": []}
    assert A.match_face(d, "The Rise of Anthropic")["goli"]["expression"] == "astonished"
