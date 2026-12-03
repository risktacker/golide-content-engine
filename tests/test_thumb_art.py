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
