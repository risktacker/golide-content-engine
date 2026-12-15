"""Numbers with Manim, things with Blender (through MCP for Blender), in the Lemo Opuscar Dark Tech Keynote look
(owner 2026-12-15: "finish everything"; the repos' own tools, no model call, the per-video cost unchanged).

- stat_counter scenes -> a Manim clip: Manim's own ValueTracker + an always-redrawn Text, the number counting up.
- object3d scenes -> a Blender clip: MCP for Blender's own commands (Poly Haven search by the thing's name, download,
  then a turntable rendered in Cycles), run by tools/blender_mcp_run.py on the machine's Blender (bpy, Python 3.13).
- The look follows Lemo Opuscar's dark-keynote style guide, read as instructions (its CC BY-NC text is never copied
  into what we publish): near-black cool stage with a lift at the upper centre, a hairline grid on a 48 px module (white
  ~3 %, every 4th line ~6 %), cool neutral greys, ONE accent (our gold) kept for the key number or the hero thing,
  the big number on its own screen, a mono label under it.
A scene that cannot be made keeps the engine's own block (never an empty frame).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
ACCENT = "#E9C46A"           # GOLIDE gold: the one accent
STAGE = "#0A0C10"
SIZES = {"long": (1920, 1080), "short": (1080, 1080)}

MANIM_SCENE = '''
from manim import *
import numpy as np

W, H = {w}, {h}
config.pixel_width, config.pixel_height, config.frame_rate = W, H, 30
config.background_color = "{bg}"
config.frame_height = 8.0
config.frame_width = 8.0 * W / H
PX = config.frame_height / H          # scene units per pixel

class Number(Scene):
    def construct(self):
        fw, fh = config.frame_width, config.frame_height
        # stage: radial lift at the upper centre, then the hairline grid on a 48 px module
        for i, r in enumerate(np.linspace(fw * 0.62, fw * 0.12, 14)):
            self.add(Circle(radius=r, stroke_width=0, fill_color="{lift}", fill_opacity={lift_op}).move_to(UP * fh * 0.22))
        step = 48 * PX
        n = 0
        x = -fw / 2
        while x <= fw / 2:
            self.add(Line([x, -fh / 2, 0], [x, fh / 2, 0], stroke_width=1, color="{grid}",
                          stroke_opacity={g2} if n % 4 == 0 else {g1})); x += step; n += 1
        n = 0
        y = -fh / 2
        while y <= fh / 2:
            self.add(Line([-fw / 2, y, 0], [fw / 2, y, 0], stroke_width=1, color="{grid}",
                          stroke_opacity={g2} if n % 4 == 0 else {g1})); y += step; n += 1
        v = ValueTracker(0)
        target = {value}
        def number():
            t = Text("{prefix}" + f"{{v.get_value():,.{decimals}f}}" + "{suffix}", font="{font}", weight=BOLD,
                     color="{number}")
            t.scale_to_fit_height(min(fh * 0.24, fw * 0.8 / max(1, len(t.text)) * 1.6))
            return t.move_to(UP * 0.35)
        num = always_redraw(number)
        glow = VGroup(*[Circle(radius=fh * r, stroke_width=0, fill_color="{accent}", fill_opacity=0.009).move_to(UP * 0.35)
                        for r in np.linspace(0.42, 0.06, 12)])        # a soft accent glow, no hard edge
        label = Text({label!r}, font="{mono}", color="{ink2}").scale_to_fit_height(fh * 0.045)
        if label.width > fw * 0.8:
            label.scale_to_fit_width(fw * 0.8)
        label.next_to(num, DOWN, buff=fh * 0.07)
        self.add(glow, num)
        self.wait(0.35)
        self.play(v.animate.set_value(target), run_time=0.9, rate_func=rate_functions.ease_out_cubic)
        self.play(FadeIn(label, shift=UP * 0.15), run_time=0.4)
        self.wait(max(0.1, {dur} - 1.65))
'''


DARK = {"bg": STAGE, "lift": "#9fb4ff", "lift_op": 0.006, "grid": "#FFFFFF", "g1": 0.03, "g2": 0.06,
        "number": ACCENT, "accent": ACCENT, "ink2": "#9AA3B2"}


def scheme_colors(scheme: str | None) -> dict[str, Any]:
    """The video's look (edit/shotcraft.SCHEMES); the dark keynote stage when none is set."""
    from .shotcraft import SCHEMES
    sc = SCHEMES.get(str(scheme or ""))
    if not sc:
        return DARK
    return {"bg": sc["bg"], "lift": "#ffffff", "lift_op": 0.05, "grid": sc["ink"], "g1": 0.035, "g2": 0.07,
            "number": sc["number"], "accent": sc["accent"], "ink2": sc["ink2"]}


def manim_number(data: dict[str, Any], dur: float, fmt: str, out: Path, scheme: str | None = None) -> Path:
    w, h = SIZES.get(fmt, SIZES["long"])
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    src = out / "number_scene.py"
    src.write_text(MANIM_SCENE.format(w=w, h=h, **scheme_colors(scheme), value=float(data["value"]),
                                      decimals=int(data.get("decimals", 0)), prefix=str(data.get("prefix", "")).replace('"', ""),
                                      suffix=str(data.get("suffix", "")).replace('"', ""), label=str(data.get("label", ""))[:60],
                                      font="Inter Display", mono="JetBrains Mono", dur=round(float(dur), 3)))
    subprocess.run(["manim", "render", "--disable_caching", "--format", "mp4", "--media_dir", str(out / "media"),
                    "-o", "number", str(src), "Number", "--progress_bar", "none"], check=True, timeout=900, cwd=out)
    found = next((out / "media").rglob("number.mp4"))
    clip = out / "clip.mp4"
    shutil.copyfile(found, clip)
    return clip


def blender_job(name: str, dur: float, fmt: str, frames_dir: Path) -> dict[str, Any]:
    """MCP for Blender's own commands: find the thing on Poly Haven by its name, bring it in, light and turn it."""
    w, h = SIZES.get(fmt, SIZES["long"])
    fps = 12                                   # rendered at 12 and filled to 30 (a slow turn needs no more): CPU time
    frames = max(15, int(round(dur * fps)))
    setup = textwrap.dedent(f'''
        import bpy, math, mathutils
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        if not objs:
            raise RuntimeError("nothing imported")
        lo = mathutils.Vector((1e9,) * 3); hi = mathutils.Vector((-1e9,) * 3)
        for o in objs:
            for c in o.bound_box:
                p = o.matrix_world @ mathutils.Vector(c)
                lo = mathutils.Vector(map(min, lo, p)); hi = mathutils.Vector(map(max, hi, p))
        size = max(hi - lo); centre = (lo + hi) / 2
        pivot = bpy.data.objects.new("pivot", None); bpy.context.scene.collection.objects.link(pivot)
        for o in objs:
            if o.parent is None:
                o.parent = pivot
        pivot.location = (-centre.x / size, -centre.y / size, -lo.z / size)
        pivot.scale = (1 / size,) * 3
        for o in objs:
            if o.parent is pivot:
                o.location = o.location        # keep
        root = bpy.data.objects.new("turn", None); bpy.context.scene.collection.objects.link(root)
        pivot.parent = root
        sc = bpy.context.scene
        sc.render.fps = {fps}; sc.frame_start = 1; sc.frame_end = {frames}
        root.rotation_euler = (0, 0, math.radians(-20)); root.keyframe_insert("rotation_euler", frame=1)
        root.rotation_euler = (0, 0, math.radians(70)); root.keyframe_insert("rotation_euler", frame={frames})
        for fc in root.animation_data.action.fcurves if hasattr(root.animation_data.action, "fcurves") else []:
            for k in fc.keyframe_points:
                k.interpolation = "BEZIER"
        # Lemo dark-keynote stage: near-black cool world, soft cool key, one warm (gold) rim for the hero
        world = sc.world or bpy.data.worlds.new("w"); sc.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background"); bg.inputs[0].default_value = (0.010, 0.012, 0.018, 1); bg.inputs[1].default_value = 1.0
        def light(name, kind, loc, energy, color, size=2.0):
            d = bpy.data.lights.new(name, kind); d.energy = energy; d.color = color
            if kind == "AREA": d.size = size
            o = bpy.data.objects.new(name, d); o.location = loc; sc.collection.objects.link(o)
            o.rotation_euler = (mathutils.Vector((0, 0, 0.45)) - mathutils.Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        light("key", "AREA", (2.2, -2.4, 2.6), 260, (0.86, 0.92, 1.0), 2.5)
        light("fill", "AREA", (-2.6, -1.2, 1.2), 90, (0.80, 0.86, 1.0), 3.0)
        light("rim", "AREA", (-1.2, 2.6, 2.0), 520, (1.0, 0.78, 0.40), 1.2)
        bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
        floor = bpy.context.active_object
        mat = bpy.data.materials.new("floor"); mat.use_nodes = True
        b = mat.node_tree.nodes.get("Principled BSDF"); b.inputs["Base Color"].default_value = (0.012, 0.014, 0.02, 1)
        b.inputs["Roughness"].default_value = 0.55; floor.data.materials.append(mat)
        cam_d = bpy.data.cameras.new("cam"); cam_d.lens = 50
        cam = bpy.data.objects.new("cam", cam_d); sc.collection.objects.link(cam); sc.camera = cam
        cam.location = (0, -3.2, 1.25)
        cam.rotation_euler = (mathutils.Vector((0, 0, 0.42)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.view_settings.view_transform = "AgX"
    ''')
    clear = "import bpy\nfor o in list(bpy.data.objects):\n    bpy.data.objects.remove(o, do_unlink=True)\n"
    return {"settings": {"use_polyhaven": True},
            "commands": [{"type": "execute_code", "params": {"code": clear}},
                         {"type": "search_polyhaven_assets", "params": {"asset_type": "models", "query": name, "limit": 3}},
                         {"type": "download_polyhaven_asset",
                          "params": {"asset_id": "$1.result.assets.0.id", "asset_type": "models", "resolution": "1k"}},
                         {"type": "execute_code", "params": {"code": setup}}],
            "render": {"out": str(frames_dir), "animation": True, "width": w * 2 // 3, "height": h * 2 // 3, "samples": 12,
                       "engine": "CYCLES"}}


def blender_thing(name: str, dur: float, fmt: str, out: Path) -> Path:
    w, h = SIZES.get(fmt, SIZES["long"])
    out = Path(out).resolve(); out.mkdir(parents=True, exist_ok=True)
    job = out / "job.json"
    job.write_text(json.dumps(blender_job(name, dur, fmt, out / "frames")))
    py = os.environ.get("GOLIDE_BLENDER_PY") or "python3"
    subprocess.run([py, str(ROOT / "tools" / "blender_mcp_run.py"), str(job)], check=True, timeout=1800,
                   env={**os.environ, "BLENDER_MCP_OUT": str(out)})
    clip = out / "clip.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "12", "-i", str(out / "frames" / "%04d.png"),
                    "-vf", f"scale={w}:{h}:flags=lanczos,fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "18", str(clip)], check=True)
    return clip


def poly_haven_has(answer_log: Path) -> bool:
    try:
        log = json.loads(answer_log.read_text())
        return bool(((log[1]["answer"].get("result") or {}).get("assets")))
    except Exception:  # noqa: BLE001
        return False


def apply_to_edit(edit: dict[str, Any], folder: Path, fmt: str, most3d: int = 4) -> dict[str, int]:
    """Numbers -> Manim, named things -> Blender; each becomes a clip in the frame recipe clips use."""
    work = Path(folder) / "repo-scenes"
    from .shotcraft import pick_look
    edit.setdefault("look_scheme", pick_look(edit))
    made = {"manim": 0, "blender": 0}
    size = list(SIZES.get(fmt, SIZES["long"]))
    for k, sc in enumerate(s for s in edit["scenes"] if s["type"] == "stat_counter"):
        try:
            clip = manim_number(sc["data"], float(sc["duration"]), fmt, work / f"number{k}", edit.get("look_scheme"))
        except Exception as error:  # noqa: BLE001 - the engine's own counter stays
            print(json.dumps({"status": "manim_failed", "error": str(error)[:300]}))
            continue
        sc["type"] = "recipe_clip"
        from .shotcraft import SCHEMES
        sc["data"] = {"video": str(clip), "size": size, "events": [{"what": "part", "t": 1.25}], "made_with": "manim",
                      **({"frame": SCHEMES[edit["look_scheme"]]} if edit.get("look_scheme") in SCHEMES else {})}
        made["manim"] += 1
    # owner 2026-12-15: only the website's 3D objects; Blender things are off (most3d 0 in the config)
    things = [s for s in edit["scenes"] if s["type"] == "object3d" and str(s["data"].get("object", "custom")) != "custom"]
    for k, sc in enumerate(things[:most3d]):
        name = str(sc["data"]["object"]).replace("_", " ")
        try:
            clip = blender_thing(name, float(sc["duration"]), fmt, work / f"thing{k}")
        except Exception as error:  # noqa: BLE001 - no Poly Haven model of it: the engine's own 3D block stays
            print(json.dumps({"status": "blender_skipped", "thing": name, "why": str(error)[:300]}))
            continue
        sc["type"] = "recipe_clip"
        sc["data"] = {"video": str(clip), "size": size, "events": [], "made_with": "blender", "thing": name}
        made["blender"] += 1
    return made
