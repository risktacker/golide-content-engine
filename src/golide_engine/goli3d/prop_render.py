"""One thumbnail prop rendered alone on a transparent film (owner 2026-12-02: the thumbnail is assembled in layers like
Photoshop; each object is its own clean cut-out, lit like the model thumbnail).

python prop_render.py '<json spec>' out.png
spec: object (a thumb_props object: tile, jar, crown, laptop, card), lights [{loc, energy, size, color}],
      size [w, h], samples, view, look, exposure
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

SPEC = json.loads(sys.argv[-2])
OUT = sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def rgb(h):
    h = h.lstrip("#")
    return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))


def mat(name, color, rough=0.5, metal=0.0, coat=0.0, sheen=0.0, sss=0.0, alpha=1.0, trans=0.0, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb(color), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
        b.inputs["Coat Roughness"].default_value = 0.15
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
    if trans:
        b.inputs["Transmission Weight"].default_value = trans
        b.inputs["IOR"].default_value = 1.45
    if emit:
        b.inputs["Emission Color"].default_value = (*rgb(color), 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


def shade(o):
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def sphere(loc, scale, m, rot=(0, 0, 0), seg=48):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, location=loc, rotation=rot)
    o = bpy.context.object; o.scale = scale; o.data.materials.append(m)
    return shade(o)


GOLD = mat("gold", "#E8B84A", 0.25, metal=1.0)
HANDS = {}

target = bpy.data.objects.new("target", None); sc.collection.objects.link(target)
cam = bpy.data.cameras.new("cam"); cam.lens = SPEC.get("lens", 60)
co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co)
co.location = Vector(SPEC.get("camera", (0, -6, 0.2)))
tr = co.constraints.new("TRACK_TO"); tr.target = target
sc.camera = co


def light(name, loc, energy, size, color=(1, 1, 1)):
    d = bpy.data.lights.new(name, "AREA"); d.energy = energy; d.size = size; d.color = color
    o = bpy.data.objects.new(name, d); o.location = loc; sc.collection.objects.link(o)
    t = o.constraints.new("TRACK_TO"); t.target = target


world = bpy.data.worlds.new("w"); world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (*rgb(SPEC.get("world", "#202020")), 1)
world.node_tree.nodes["Background"].inputs[1].default_value = SPEC.get("world_strength", 0.6)
sc.world = world
for i, L in enumerate(SPEC.get("lights") or [{"loc": [-3, -4, 4], "energy": 600, "size": 3, "color": "#ffffff"},
                                             {"loc": [3, -3, 1], "energy": 200, "size": 3, "color": "#ffffff"},
                                             {"loc": [0, 3, 3], "energy": 500, "size": 2, "color": "#ffffff"}]):
    light(f"L{i}", tuple(L["loc"]), L.get("energy", 400), L.get("size", 2), tuple(rgb(L.get("color", "#ffffff"))))

exec(open(Path(__file__).with_name("thumb_props.py")).read())
ob = dict(SPEC["object"], at=[0, 0, 0])
BUILD[ob["kind"]](ob)

# frame the object tightly: aim at its centre, step the camera back until all of it sits inside with a margin
bpy.context.view_layer.update()
pts = [o.matrix_world @ Vector(c) for o in sc.objects if o.type == "MESH" for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
target.location = (lo + hi) / 2
direction = (co.location - target.location).normalized()
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402

sc.render.resolution_x, sc.render.resolution_y = SPEC.get("size", (900, 900))
for step in range(80):
    bpy.context.view_layer.update()
    uv = [world_to_camera_view(sc, co, p) for p in pts]
    if all(0.06 < u.x < 0.94 and 0.06 < u.y < 0.94 and u.z > 0 for u in uv):
        break
    co.location = target.location + direction * ((co.location - target.location).length * 1.08)

sc.render.film_transparent = True
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = SPEC.get("samples", 96)
sc.cycles.use_denoising = True
sc.render.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = SPEC.get("view", "Standard")
sc.view_settings.look = SPEC.get("look", "Medium High Contrast")
sc.view_settings.exposure = SPEC.get("exposure", -0.2)
sc.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("rendered", OUT)
