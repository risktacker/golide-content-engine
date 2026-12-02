# Thumbnail scene (owner 2026-12-02: "Goli is too small... you are making the cheap budget of these thumbnails instead of
# making better ones than them"). Run inside goli3d/model.py (exec, its globals) when the spec has "scene": Goli is posed
# in the model thumbnail's action and lit in ONE Blender scene with the story's real objects (app tiles with their real
# logos, a glass jar, a crown, phone cards, a laptop), the model's coloured lights falling on him, the camera close so
# he is as big as the person he replaces. Words are laid on top afterwards (vector/thumb3d.py).
SCN = SPEC["scene"]

# the plain cut-out set-up of model.py is replaced: no shadow catcher, no default lights, a real background
for o in list(sc.collection.objects):
    if o.type == "LIGHT" or (o.type == "MESH" and getattr(o, "is_shadow_catcher", False)):
        bpy.data.objects.remove(o, do_unlink=True)
sc.render.film_transparent = False
world.node_tree.nodes["Background"].inputs[0].default_value = (*rgb(SCN.get("world", "#0b1233")), 1)
world.node_tree.nodes["Background"].inputs[1].default_value = SCN.get("world_strength", 1.0)

for i, L in enumerate(SCN.get("lights", [])):
    light(f"L{i}", tuple(L["loc"]), L.get("energy", 400), L.get("size", 2), tuple(rgb(L.get("color", "#ffffff"))))

camspec = SCN.get("camera", {})
for c in list(co.constraints):
    co.constraints.remove(c)
co.location = Vector(camspec.get("loc", (0.3, -4.2, 1.5)))
target.location = Vector(camspec.get("target", (0, 0, 1.5)))
cam.lens = camspec.get("lens", 40)
tr = co.constraints.new("TRACK_TO"); tr.target = target


def _at(spec_):
    a = spec_.get("at", (0, -0.6, 1.2))
    base = HANDS.get(a.replace("_hand", ""), Vector((0, -0.6, 1.2))) if isinstance(a, str) else Vector(a)
    return base + Vector(spec_.get("offset", (0, 0, 0)))


def _facing(loc, rot=(0, 0, 0)):
    """An empty at `loc` turned to the camera; children are built in its local frame (front = -Y)."""
    e = bpy.data.objects.new("pivot", None); sc.collection.objects.link(e); e.location = loc
    t = e.constraints.new("TRACK_TO"); t.target = co; t.track_axis = "TRACK_NEGATIVE_Y"; t.up_axis = "UP_Z"
    inner = bpy.data.objects.new("tilt", None); sc.collection.objects.link(inner); inner.parent = e
    inner.rotation_euler = tuple(math.radians(v) for v in rot)
    return inner


def _child(o, parent):
    o.parent = parent
    return o


def _image_mat(path, emit=1.0, alpha=True):
    m = bpy.data.materials.new("img"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(path)
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = emit
    if alpha:
        nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    return m


def _rounded_box(size, depth, m, parent, loc=(0, 0, 0), bevel=0.22):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object; o.scale = (size, depth, size)
    bpy.ops.object.transform_apply(scale=True)
    bv = o.modifiers.new("bevel", "BEVEL"); bv.width = size * bevel; bv.segments = 8
    o.data.materials.append(m); shade(o)
    return _child(o, parent)


def _plane(w, h, m, parent, loc=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc, rotation=(math.pi / 2, 0, 0))
    o = bpy.context.object; o.scale = (w, h, 1)
    o.data.materials.append(m)
    return _child(o, parent)


def tile(t, parent=None):
    piv = parent or _facing(_at(t), t.get("rot", (0, 0, 0)))
    s, d = t.get("size", 0.42), t.get("size", 0.42) * 0.3
    body = mat("tile", t.get("color", "#E2562A"), 0.25, coat=1.0, emit=t.get("emit", 0.35))
    if t.get("halo_png"):                  # its light spilling behind it (a soft lit disc), dark or light set alike
        _plane(s * t.get("halo", 2.6), s * t.get("halo", 2.6), _image_mat(t["halo_png"], t.get("halo_emit", 2.5)), piv,
               (0, d * 0.6, 0))
    _rounded_box(s, d, body, piv)
    if t.get("logo_png"):
        _plane(s * 0.62, s * 0.62, _image_mat(t["logo_png"], t.get("glyph_emit", 2.0)), piv, (0, -d / 2 - 0.004, 0))
    return piv


def crown(c):
    piv = _facing(_at(c), c.get("rot", (0, 0, 0)))
    r = c.get("size", 0.22)
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=r * 0.5, vertices=48, location=(0, 0, 0))
    band = bpy.context.object; band.rotation_euler = (0, 0, 0); band.data.materials.append(GOLD); shade(band)
    _child(band, piv)
    for k in range(5):
        a = 2 * math.pi * k / 5
        bpy.ops.mesh.primitive_cone_add(radius1=r * 0.28, radius2=0.0, depth=r * 0.9,
                                        location=(math.cos(a) * r * 0.82, math.sin(a) * r * 0.82, r * 0.62))
        cone = bpy.context.object; cone.data.materials.append(GOLD); shade(cone); _child(cone, piv)
        sphere((math.cos(a) * r * 0.82, math.sin(a) * r * 0.82, r * 1.1), (r * .1, r * .1, r * .1), GOLD)
        _child(bpy.context.object, piv)
    ruby = mat("ruby", "#E0203A", 0.1, coat=1, emit=0.4)
    sphere((0, -r * 1.0, 0), (r * .16, r * .08, r * .16), ruby); _child(bpy.context.object, piv)


def jar(j):
    loc = _at(j)
    piv = bpy.data.objects.new("jar", None); sc.collection.objects.link(piv); piv.location = loc
    r, h = j.get("r", 0.45), j.get("h", 1.4)
    glass = mat("jarglass", "#E8FFE8", 0.04, trans=1.0)
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, vertices=64, location=(0, 0, 0))
    o = bpy.context.object; o.data.materials.append(glass); shade(o); _child(o, piv)
    liquid = mat("liquid", j.get("glow", "#4DFF6A"), 0.2, alpha=0.45, emit=j.get("emit", 3.0))
    bpy.ops.mesh.primitive_cylinder_add(radius=r * 0.93, depth=h * 0.94, vertices=64, location=(0, 0, 0))
    o = bpy.context.object; o.data.materials.append(liquid); shade(o); _child(o, piv)
    metal = mat("cap", "#1E2126", 0.35, metal=0.9)
    for z, hh in ((h / 2 + 0.06, 0.14), (-h / 2 - 0.1, 0.22)):
        bpy.ops.mesh.primitive_cylinder_add(radius=r * 1.08, depth=hh, vertices=64, location=(0, 0, z))
        o = bpy.context.object; o.data.materials.append(metal); shade(o); _child(o, piv)
    bub = mat("bubble", "#EFFFEF", 0.05, trans=0.6, emit=0.6)
    for k in range(26):
        a, zz = k * 2.399, -h * 0.42 + (k * 0.618 % 1.0) * h * 0.84
        rr = r * (0.25 + 0.6 * ((k * 0.37) % 1.0))
        sphere((math.cos(a) * rr, math.sin(a) * rr - 0.0, zz), (0.025 + (k % 3) * 0.012,) * 3, bub)
        _child(bpy.context.object, piv)
    if j.get("inside"):
        inner = bpy.data.objects.new("in", None); sc.collection.objects.link(inner); inner.parent = piv
        t = inner.constraints.new("TRACK_TO"); t.target = co; t.track_axis = "TRACK_NEGATIVE_Y"; t.up_axis = "UP_Z"
        tile(dict(j["inside"]), inner)


def card(c):
    piv = _facing(_at(c), c.get("rot", (0, 0, 0)))
    w, h = c.get("w", 0.6), c.get("h", 1.05)
    _plane(w + 0.05, h + 0.05, mat("cardrim", "#FFFFFF", 0.3, emit=0.6), piv, (0, 0.004, 0))
    _plane(w, h, _image_mat(c["png"], c.get("emit", 0.9), alpha=False), piv)


def laptop(l):
    piv = _facing(_at(l), l.get("rot", (0, 0, 0)))
    w = l.get("w", 1.1)
    alu = mat("alu", "#8A8D94", 0.3, metal=0.85)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
    o = bpy.context.object; o.scale = (w, 0.03, w * 0.66); bpy.ops.object.transform_apply(scale=True)
    bv = o.modifiers.new("b", "BEVEL"); bv.width = 0.04; bv.segments = 6
    o.data.materials.append(alu); shade(o); _child(o, piv)
    if l.get("logo_png"):
        _plane(w * 0.16, w * 0.16, _image_mat(l["logo_png"], 0.2), piv, (0, -0.02, w * 0.05))


def glow(g):
    """A big soft light behind the set (the model's blue haze behind the person)."""
    piv = _facing(_at(g))
    _plane(g.get("w", 4.0), g.get("h", 3.0), _image_mat(g["png"], g.get("emit", 1.5)), piv)


BUILD = {"glow": glow, "tile": tile, "crown": crown, "jar": jar, "card": card, "laptop": laptop}
for ob in SCN.get("objects", []):
    BUILD[ob["kind"]](ob)
