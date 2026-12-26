"""The shot library (owner 2026-12-26): every shot in the catalogue is made, every made shot is in the catalogue and is looked at on the stand-in."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "remotion/library"
CATALOG = {k: v for k, v in json.loads((ROOT / "catalog.json").read_text(encoding="utf-8")).items() if not k.startswith("_")}


def test_catalogue_and_shots_are_the_same():
    table = (ROOT / "Library.tsx").read_text(encoding="utf-8").split("export const SHOTS", 1)[1].split("};", 1)[0]
    made = set(re.findall(r"(\w+): (?:footage|number|name|versus)\.", table))
    assert made - {"plain"} == set(CATALOG)


def test_every_shot_is_checked_on_the_stand_in():
    kinds = (ROOT.parents[1] / "tools/library_stills.py").read_text(encoding="utf-8").split("KIND = ", 1)[1].split("FACES", 1)[0]
    assert all(f'"{name}"' in kinds for name in CATALOG)


def test_every_kind_has_a_shot_that_needs_no_face():
    kinds = {k for v in CATALOG.values() for k in v["kinds"]}
    assert {"phrase", "number", "percent", "logo", "photo", "versus", "change"} <= kinds
    for kind in kinds:
        assert any(kind in v["kinds"] and v.get("needs") != "face" for v in CATALOG.values()), kind


def test_shots_name_their_recipe_and_length():
    assert all(v["least"] >= 1.2 and "/" in v["from"] for v in CATALOG.values())
