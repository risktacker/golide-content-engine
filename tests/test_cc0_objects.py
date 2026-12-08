"""Owner 2026-12-08: a 3D block for a named thing uses a real free CC0 model when one exists, else its parts."""
from pathlib import Path

from golide_engine.edit import compose


def test_named_object_uses_cc0_model(tmp_path, monkeypatch):
    folder = tmp_path / "armchair"
    folder.mkdir()
    (folder / "armchair.gltf").write_text("{}")
    monkeypatch.setattr(compose, "cc0_model", lambda name: ("armchair", folder) if "chair" in name else None)
    c = compose.Composer("long")
    c.object3d(0.0, 3.0, {"object": "armchair", "label": "Comfort", "parts": [], "at": 1.0})
    html = "".join(c.parts)
    assert "hero3d.js" in html and "cc0/armchair/armchair.gltf" in html
    assert c.cc0 == {"armchair": folder}


def test_glass_devices_and_misses_keep_their_own_look(tmp_path, monkeypatch):
    monkeypatch.setattr(compose, "cc0_model", lambda name: None)
    c = compose.Composer("long")
    c.object3d(0.0, 3.0, {"object": "slot machine", "parts": [], "at": 1.0})
    assert "glass3d" in "".join(c.parts)
    called = []
    monkeypatch.setattr(compose, "cc0_model", lambda name: called.append(name))
    compose.Composer("long").object3d(0.0, 3.0, {"object": "laptop", "parts": [], "at": 1.0})
    assert not called
