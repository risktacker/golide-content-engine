"""CHECK (free): one Manim number and one Blender thing (Poly Haven via MCP for Blender), stills to a branch."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.edit import repo_scenes as rs  # noqa: E402

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
rs.manim_number({"value": 79600, "suffix": "+", "label": "stars on GitHub"}, 3.0, "long", out / "number")
rs.blender_thing(sys.argv[2] if len(sys.argv) > 2 else "chair", 3.0, "long", out / "thing")
