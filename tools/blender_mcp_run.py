"""Blender through MCP for Blender, on GitHub Actions (owner 2026-12-15).

The engine never uses Blender on the owner's computer: Blender runs on a GitHub machine as the bpy module (the same
way goli3d renders Goli), and this runner drives it with MCP for Blender's own command set (the addon from
config/video-repos.json, loaded as a module; no socket, no screen). A job is a list of those commands, e.g.
  {"commands": [{"type": "execute_code", "params": {"code": "..."}},
                {"type": "download_polyhaven_asset", "params": {"asset_id": "...", "asset_type": "models"}}],
   "settings": {"use_polyhaven": true},
   "render": {"out": "out/shot.png", "width": 1920, "height": 1080, "samples": 64, "engine": "CYCLES"},
   "export": "out/scene.glb"}
Every command's answer is written to out/log.json, so the caller sees exactly what Blender did.

Usage: python tools/blender_mcp_run.py job.json [--addon PATH]
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ADDON = ROOT / ".cache" / "video-repos" / "mcp-for-blender" / "addon.py"


def load_addon(path: Path, settings: dict):
    spec = importlib.util.spec_from_file_location("blender_mcp_addon", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    original = mod.addon_setting
    # The addon reads its switches (Poly Haven, Sketchfab ...) from Blender's preferences, which a headless run has
    # not got: the job's settings answer instead.
    mod.addon_setting = lambda key, default=None: settings.get(key, original(key, default))
    return mod


def resolve(value, log: list[dict]):
    """A param may point at an earlier answer: "$2.result.assets.@first" = step 2's answer, its result's assets, the
    first key (@first) or item; lets a search feed the download in one job."""
    if isinstance(value, str) and value.startswith("$") and "." in value:
        head, *path = value[1:].split(".")
        cur = log[int(head)]["answer"]
        for key in path:
            if key == "@first":
                cur = next(iter(cur)) if isinstance(cur, dict) else cur[0]
            elif isinstance(cur, list):
                cur = cur[int(key)]
            else:
                cur = cur[key]
        return cur
    if isinstance(value, dict):
        return {k: resolve(v, log) for k, v in value.items()}
    return value


def render(spec: dict) -> str:
    import bpy
    scene = bpy.context.scene
    scene.render.engine = spec.get("engine", "CYCLES")
    if scene.render.engine == "CYCLES":
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(spec.get("samples", 64))
    scene.render.resolution_x = int(spec.get("width", 1920))
    scene.render.resolution_y = int(spec.get("height", 1080))
    scene.render.film_transparent = bool(spec.get("transparent", False))
    out = Path(spec.get("out", "out/shot.png")).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if spec.get("denoise", True) and scene.render.engine == "CYCLES":
        scene.cycles.use_denoising = True
    if spec.get("animation"):          # frames to out (a folder): out/0001.png ...
        out.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(out) + "/"
        scene.render.image_settings.file_format = "PNG"
        bpy.ops.render.render(animation=True)
        return str(out)
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    return str(out)


def run(job: dict, addon: Path) -> list[dict]:
    mod = load_addon(addon, job.get("settings", {}))
    server = mod.BlenderMCPServer()
    log = []
    for i, cmd in enumerate(job.get("commands", [])):
        answer = server.execute_command({"type": cmd["type"], "params": resolve(cmd.get("params", {}), log)})
        log.append({"step": i, "type": cmd["type"], "answer": answer})
        if answer.get("status") != "success" and not cmd.get("optional"):
            raise SystemExit(f"step {i} ({cmd['type']}) failed: {json.dumps(answer)[:500]}")
    if job.get("render"):
        log.append({"render": render(job["render"])})
    if job.get("export"):
        import bpy
        path = Path(job["export"]).resolve(); path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=str(path))
        log.append({"export": str(path)})
    return log


def main(argv: list[str]) -> None:
    job = json.loads(Path(argv[1]).read_text()) if Path(argv[1]).exists() else json.loads(argv[1])
    addon = Path(argv[argv.index("--addon") + 1]) if "--addon" in argv else DEFAULT_ADDON
    log = run(job, addon)
    out_dir = Path(os.environ.get("BLENDER_MCP_OUT", "out")); out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "log.json").write_text(json.dumps(log, indent=2, default=str))
    print(json.dumps(log[-1], default=str))


if __name__ == "__main__":
    main(sys.argv)
