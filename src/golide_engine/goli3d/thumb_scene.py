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
# the set is drawn alone on a transparent film: the background, its haze and the words are laid by vector/thumb3d.py,
# so the colours are exact and the words can sit behind Goli's head like the model's
sc.render.film_transparent = SCN.get("transparent", True)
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


exec(open(__file__.replace("model.py", "thumb_props.py")).read())
for ob in SCN.get("objects", []):
    BUILD[ob["kind"]](ob)
