"""Icons and logo tiles for the thumbnails, real 3D objects made in Blender (owner 2026-12-23).

Two finishes, never mixed in one thumbnail (owner: "if they are glass, they are glass. If they are molten, they are molten"):
  molten   a solid, soft, rounded Blender mesh with a satin shine, like the icons on Nate Herk's "Grok Bot, 25 concepts"
  glass    see-through coloured glass with light bending at its edges

usage: python thumb_icons.py <molten|glass> <#colour> <out folder> <size> <samples> [--build my_icons.py] name ...
  names: NAMES below, logo:<file.svg>:<#tile>:<#mark> (the brand's real mark as a tile of the same finish),
  text:<7¢> (a key number, price or symbol as an object of the same finish), or a function
  written in my_icons.py with the same helpers (prism, tube, caps, add + sph/cyl, rrect, fuse; BODY, DEEPM, WHITE). x is
  left-right, z is up, the viewer looks along +y, so details sit at y < 0; keep an icon inside x and z = -1.3 .. 1.3.
"""
import bpy, sys, math, random
from pathlib import Path
from mathutils import Vector
argv = sys.argv[1:]; extra = None
if '--build' in argv:
    k = argv.index('--build'); extra = argv[k + 1]; del argv[k:k + 2]
finish, colour, out, size, samples, names = argv[0], argv[1], argv[2], int(argv[3]), int(argv[4]), argv[5:]
assert finish in ('molten', 'glass'), 'finish is molten or glass'

def lin(h):
    v = [int(h.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v)
def mix(a, b, t): return tuple(x + (y - x) * t for x, y in zip(a, b))
C = lin(colour); LIGHT = mix(C, (1, 1, 1), .42); DEEP = tuple(x * .3 for x in C)
bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene

def mat(name, top, low, white=False):
    m = bpy.data.materials.new(name); m.use_nodes = True; n = m.node_tree; b = n.nodes['Principled BSDF']; I = b.inputs
    if finish == 'glass':
        I['Base Color'].default_value = (*top, 1); I['Roughness'].default_value = .16 if white else .04; I['IOR'].default_value = 1.45
        I['Transmission Weight'].default_value = .3 if white else 1; I['Coat Weight'].default_value = 1; I['Coat Roughness'].default_value = .02
        I['Emission Color'].default_value = (*top, 1); I['Emission Strength'].default_value = .32 if white else .03
        return m
    # molten: solid, lighter at the top than at the bottom, soft satin shine, light held just under the surface
    g = n.nodes.new('ShaderNodeNewGeometry'); sep = n.nodes.new('ShaderNodeSeparateXYZ'); mr = n.nodes.new('ShaderNodeMapRange'); r = n.nodes.new('ShaderNodeValToRGB')
    mr.inputs[1].default_value = -1.05; mr.inputs[2].default_value = 1.05
    n.links.new(g.outputs['Position'], sep.inputs[0]); n.links.new(sep.outputs['Z'], mr.inputs[0]); n.links.new(mr.outputs[0], r.inputs[0])
    r.color_ramp.elements[0].color = (*low, 1); r.color_ramp.elements[1].color = (*top, 1)
    n.links.new(r.outputs[0], I['Base Color']); n.links.new(r.outputs[0], I['Emission Color']); I['Emission Strength'].default_value = .16
    I['Roughness'].default_value = .3; I['Coat Weight'].default_value = .8; I['Coat Roughness'].default_value = .1
    I['Subsurface Weight'].default_value = .22; I['Subsurface Radius'].default_value = (.3, .3, .3); I['Subsurface Scale'].default_value = .25
    return m
BODY = mat('body', mix(C, LIGHT, .55) if finish == 'molten' else mix(C, LIGHT, .3), mix(C, DEEP, .3))
DEEPM = mat('deep', C, mix(C, DEEP, .6)); WHITE = mat('white', mix(LIGHT, (1, 1, 1), .85), mix(LIGHT, (1, 1, 1), .5), True)

def add(fn, m, rot=(0,0,0), sc=(1,1,1), **k):
    fn(**k); o = bpy.context.object; o.rotation_euler = rot; o.scale = sc; o.data.materials.append(m); return o
def tube(pts, r, m, cyclic=False):
    cu = bpy.data.curves.new('t', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 10; cu.use_fill_caps = True; cu.resolution_u = 24
    sp = cu.splines.new('BEZIER'); sp.bezier_points.add(len(pts)-1); sp.use_cyclic_u = cyclic
    for p, c in zip(sp.bezier_points, pts):
        p.co = c; p.handle_left_type = p.handle_right_type = 'AUTO'
    o = bpy.data.objects.new('t', cu); S.collection.objects.link(o); cu.materials.append(m)
    bpy.context.view_layer.objects.active = o; bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.ops.object.convert(target='MESH'); return bpy.context.object
def caps(a, b, r, m):
    t = tube([a, tuple((x+y)/2 for x, y in zip(a, b)), b], r, m); L = [t]
    for p in (a, b): L.append(add(bpy.ops.mesh.primitive_uv_sphere_add, m, location=p, radius=r, segments=40, ring_count=24))
    return L
def slab(w, h, d, r, m, loc=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.scale = (w, d, h); bpy.ops.object.transform_apply(location=False, scale=True)
    b = o.modifiers.new('b', 'BEVEL'); b.width = min(r, d*.49); b.segments = 10
    o.data.materials.append(m); return o
def prism(poly, d, bev, m, y=0):
    if finish == 'molten': d *= 1.5
    cu = bpy.data.curves.new('p', 'CURVE'); cu.dimensions = '2D'; cu.fill_mode = 'BOTH'; cu.extrude = d/2; cu.bevel_depth = bev; cu.bevel_resolution = 8
    sp = cu.splines.new('POLY'); sp.points.add(len(poly)-1); sp.use_cyclic_u = True
    for p, (x, z) in zip(sp.points, poly): p.co = (x, z, 0, 1)
    o = bpy.data.objects.new('p', cu); S.collection.objects.link(o); o.rotation_euler = (math.pi/2, 0, 0); o.location = (0, y, 0); cu.materials.append(m)
    bpy.context.view_layer.objects.active = o; bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.ops.object.convert(target='MESH'); return bpy.context.object
def fuse(objs, vox=.022, smooth=14):
    objs = [o for x in objs for o in (x if isinstance(x, list) else [x])]
    for o in objs:
        bpy.context.view_layer.objects.active = o; bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.ops.object.convert(target='MESH')
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]; bpy.ops.object.transform_apply(); 
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.object; r = o.modifiers.new('r', 'REMESH'); r.mode = 'VOXEL'; r.voxel_size = vox
    s = o.modifiers.new('s', 'SMOOTH'); s.factor = .5; s.iterations = smooth if finish == 'glass' else int(smooth*2.2)
    bpy.ops.object.convert(target='MESH'); bpy.ops.object.shade_smooth(); return bpy.context.object
sph = bpy.ops.mesh.primitive_uv_sphere_add; cyl = bpy.ops.mesh.primitive_cylinder_add
def almond(w, h, n=60):
    P = [(-w+2*w*i/n, h*math.cos((-1+2*i/n)*math.pi/2)**.85) for i in range(n+1)]; return P + [(x, -z) for x, z in reversed(P[1:-1])]
def rrect(w, h, r, cx=0, cz=0, n=14):
    out = []
    for sx, sz, a in ((1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)):
        for i in range(n+1):
            t = math.radians(a+90*i/n); out.append((cx+sx*(w/2-r)+r*math.cos(t), cz+sz*(h/2-r)+r*math.sin(t)))
    return out
F = 0 if finish == 'glass' else -.08
def eye():
    fuse([prism(almond(1.22,.74), .2, .1, BODY)]); fuse([add(sph, WHITE, location=(0,-.2+F,0), radius=.5, segments=64, ring_count=40, sc=(1,.5,1))])
    fuse([add(sph, DEEPM, location=(0,-.4+F,0), radius=.33, segments=64, ring_count=40, sc=(1,.5,1))]); fuse([add(sph, WHITE, location=(.12,-.58+F,.12), radius=.09)], .012, 4)
def headphones():
    arc = [(-.92*math.cos(math.radians(a)), 0, .02+.98*math.sin(math.radians(a))) for a in (0, 30, 60, 90, 120, 150, 180)]
    fuse([tube(arc, .13, BODY)])
    for s in (-1, 1):
        fuse([add(cyl, DEEPM, location=(s*.86,0,-.32), radius=.43, depth=.24, vertices=96, rot=(0,math.pi/2,0))]); fuse([add(cyl, WHITE, location=(s*.66,0,-.32), radius=.36, depth=.2, vertices=96, rot=(0,math.pi/2,0))])
        fuse(caps((s*.93,0,.1),(s*.93,0,-.1),.12,BODY))
def bubble():
    tail = [(-.62,-.45),(-.12,-.45),(-.72,-1.02)]
    fuse([prism(rrect(2.1,1.46,.42,0,.17), .26, .1, BODY), prism(tail, .26, .1, BODY)], .022, 22)
    for i, h in enumerate((.16,.38,.24,.44,.18)): fuse(caps(((i-2)*.33,-.3+F,.17-h),((i-2)*.33,-.3+F,.17+h),.085,WHITE), .016, 5)
def dumbbell():
    fuse(caps((-.6,0,0),(.6,0,0),.12,WHITE))
    for s in (-1, 1):
        fuse([add(cyl, BODY, location=(s*.55,0,0), radius=.62, depth=.26, vertices=96, rot=(0,math.pi/2,0))]); fuse([add(cyl, DEEPM, location=(s*.88,0,0), radius=.44, depth=.24, vertices=96, rot=(0,math.pi/2,0))]); fuse(caps((s*1.0,0,0),(s*1.14,0,0),.12,WHITE))
def camera():
    fuse([prism(rrect(1.75,1.3,.32,-.28,0), .34, .1, BODY)]); fuse([prism([(.72,-.22),(1.22,-.52),(1.22,.52),(.72,.22)], .26, .09, DEEPM)])
    fuse([add(cyl, WHITE, location=(-.28,-.26+F,0), radius=.42, depth=.18, vertices=96, rot=(math.pi/2,0,0))]); fuse([add(sph, DEEPM, location=(-.28,-.38+F,0), radius=.29, sc=(1,.5,1))])
def wave():
    for i, h in enumerate((.12,.36,.2,.52,.3,.4,.14)): fuse(caps(((i-3)*.38,0,-h),((i-3)*.38,0,h),.135,(BODY,WHITE)[i==3]), .018, 6)
def doc():
    fuse([prism([(-.85,-1.1),(.85,-1.1),(.85,.6),(.35,1.1),(-.85,1.1)], .2, .1, BODY)]); fuse([prism([(.36,.62),(.84,.62),(.36,1.1)], .1, .05, WHITE, -.16+F)], .016, 5)
    for k, w in enumerate((.42, 1.05, 1.05, .7)): fuse(caps((-.5,-.24+F,.55-k*.38),(-.5+w,-.24+F,.55-k*.38),.075,WHITE), .016, 5)
def bolt(): fuse([prism([(.15,1.05),(-.68,-.12),(-.08,-.12),(-.2,-1.05),(.68,.2),(.08,.2)], .3, .12, BODY)])
def gear():
    P = []
    for i in range(8):
        for d, r in ((-13,.86),(-8,1.14),(8,1.14),(13,.86)): t = math.radians(i*45+d); P.append((r*math.cos(t), r*math.sin(t)))
    fuse([prism(P, .3, .1, BODY)]); fuse([add(cyl, DEEPM, location=(0,-.2+F,0), radius=.56, depth=.2, vertices=96, rot=(math.pi/2,0,0))]); fuse([add(cyl, WHITE, location=(0,-.3+F,0), radius=.32, depth=.18, vertices=96, rot=(math.pi/2,0,0))])
def chart():
    for i, h in enumerate((.7, 1.2, 1.7, 2.3)): fuse([prism(rrect(.42, h, .12, -.93+i*.62, -1.15+h/2), .3, .08, (DEEPM, BODY, BODY, WHITE)[i])], .02, 8)
def coin():
    fuse([add(cyl, BODY, location=(0,0,0), radius=1.1, depth=.34, vertices=128, rot=(math.pi/2,0,0))]); fuse([add(cyl, DEEPM, location=(0,-.16+F,0), radius=.84, depth=.14, vertices=128, rot=(math.pi/2,0,0))])
    bpy.ops.object.text_add(); o = bpy.context.object; o.data.body = '$'; o.data.align_x = 'CENTER'; o.data.align_y = 'CENTER'; o.data.size = 1.35; o.data.extrude = .06; o.data.bevel_depth = .045; o.data.bevel_resolution = 5
    o.rotation_euler = (math.pi/2,0,0); o.location = (0,-.3+F,0); o.data.materials.append(WHITE)
def lock():
    fuse([prism(rrect(1.6,1.25,.28,0,-.45), .42, .1, BODY)]); fuse([tube([(-.5,0,.1),(-.5,0,.55),(-.35,0,.95),(0,0,1.1),(.35,0,.95),(.5,0,.55),(.5,0,.1)], .14, WHITE)]); fuse([add(sph, DEEPM, location=(0,-.32+F,-.4), radius=.2, sc=(1,.6,1))]); fuse(caps((0,-.32+F,-.45),(0,-.32+F,-.72),.08,DEEPM))
def glow(name, c, emit, rough, fade=False):
    """A solid colour that holds its own light; fade = lighter at the foot, as light gathers in the bottom of a glass block."""
    m = bpy.data.materials.new(name); m.use_nodes = True; n = m.node_tree; I = n.nodes['Principled BSDF'].inputs
    I['Base Color'].default_value = (*c, 1); I['Emission Color'].default_value = (*c, 1); I['Roughness'].default_value = rough; I['Emission Strength'].default_value = emit
    if fade:
        g = n.nodes.new('ShaderNodeNewGeometry'); sep = n.nodes.new('ShaderNodeSeparateXYZ'); mr = n.nodes.new('ShaderNodeMapRange'); r = n.nodes.new('ShaderNodeValToRGB')
        mr.inputs[1].default_value = -.9; mr.inputs[2].default_value = .9; n.links.new(g.outputs['Position'], sep.inputs[0]); n.links.new(sep.outputs['Z'], mr.inputs[0]); n.links.new(mr.outputs[0], r.inputs[0])
        r.color_ramp.elements[0].color = (*mix(c, (1,1,1), .1), 1); r.color_ramp.elements[1].color = (*mix(c, (0,0,0), .12), 1); n.links.new(r.outputs[0], I['Base Color']); n.links.new(r.outputs[0], I['Emission Color'])
    return m
def shell_glass(c):
    m = bpy.data.materials.new('shell'); m.use_nodes = True; I = m.node_tree.nodes['Principled BSDF'].inputs
    I['Base Color'].default_value = (*mix(c, (1,1,1), .74), 1); I['Roughness'].default_value = .015; I['IOR'].default_value = 1.42; I['Transmission Weight'].default_value = 1
    I['Coat Weight'].default_value = 1; I['Coat Roughness'].default_value = .01
    return m
def logo(svg, tile, mark):
    """The brand's own mark (its real outline, never redrawn), raised on a tile of the same finish."""
    global C, LIGHT, DEEP                       # the light around it is the brand's own colour, or glass turns it into another one
    C = mix(lin(tile), (.35, .35, .38), .25) if sum(lin(tile)) < .2 else lin(tile); LIGHT, DEEP = mix(C, (1, 1, 1), .42), tuple(x * .3 for x in C)
    pale = sum(lin(tile)) > 2.2; light = sum(lin(mark)) > 2.2
    if finish == 'glass':                       # as Cash Kali's row (owner 2026-12-24): a coloured heart inside a thick clear shell, light caught in its edge
        t, k = shell_glass(lin(tile)), glow('mark', lin(mark) if light else tuple(x * .72 for x in lin(mark)), .6 if light else .1, .5)
        fuse([prism(rrect(2.1,2.1,.54), .3, .13, t)], .02, 6); fuse([prism(rrect(1.9,1.9,.46), .34, .05, glow('heart', lin(tile), .95 if pale else .5, .3, True))], .018, 5)
    else:                                       # as Nate Herk's Claude tiles: the brand's own colour, satin, not shiny
        t = mat('tile', mix(lin(tile), (1,1,1), .03), mix(lin(tile), (0,0,0), .12), pale); k = mat('mark', lin(mark) if light else mix(lin(mark), (1,1,1), .05), lin(mark), light)
        I = t.node_tree.nodes['Principled BSDF'].inputs; I['Roughness'].default_value = .42; I['Coat Weight'].default_value = .35; I['Coat Roughness'].default_value = .25; I['Emission Strength'].default_value = .08
        k.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = .35 if light else 0
        fuse([prism(rrect(2.1,2.1,.5), .34, .12, t)], .024, 10)
    old = set(bpy.data.objects); bpy.ops.import_curve.svg(filepath=str(Path(svg).resolve())); new = [o for o in bpy.data.objects if o not in old and o.type == 'CURVE']
    bpy.context.view_layer.update(); P = [o.matrix_world @ Vector(c) for o in new for c in o.bound_box]
    x0, x1, y0, y1 = min(p.x for p in P), max(p.x for p in P), min(p.y for p in P), max(p.y for p in P); f = 1.42 / max(x1-x0, y1-y0)
    e = bpy.data.objects.new('mark', None); S.collection.objects.link(e)
    for o in new:
        o.data.dimensions = '2D'; o.data.fill_mode = 'BOTH'; o.data.extrude = .085 / f; o.data.bevel_depth = 0; o.data.materials.clear(); o.data.materials.append(k)
        o.location.x -= (x0+x1)/2; o.location.y -= (y0+y1)/2; o.parent = e
    e.scale = (f, f, f); e.rotation_euler = (math.pi/2, 0, 0); e.location = (0, -.34 if finish == 'molten' else -.35, 0); bpy.context.view_layer.update()
    for o in new:                               # out of the holder, then melted like everything else: thick, with soft edges
        m = o.matrix_world.copy(); o.parent = None; o.matrix_world = m
    fuse(new, .0095, 7)
def text(value, letter_gap='1.17'):
    """A key number, price or symbol ("7¢", "$0", "10x", "+") as one thick object of the finish; letters never touch."""
    here = Path(__file__).resolve().parent
    font = next((f for f in (here / 'public/InterDisplay-Black.otf', here.parent / 'assets/fonts/thumb/InterDisplay-Black.otf') if f.exists()), None)
    bpy.ops.object.text_add(); o = bpy.context.object; o.data.body = value; o.data.align_x = 'CENTER'; o.data.align_y = 'CENTER'
    if font: o.data.font = bpy.data.fonts.load(str(font))
    o.data.space_character = float(letter_gap); o.data.extrude = .1; o.data.bevel_depth = .024; o.data.bevel_resolution = 6; o.data.offset = -.026
    bpy.context.view_layer.update(); f = min(2.45 / o.dimensions.x, 2.1 / o.dimensions.y); o.data.materials.append(BODY)
    bpy.context.view_layer.objects.active = o; bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.ops.object.convert(target='MESH'); o = bpy.context.object
    o.scale = (f, f, f * .9); o.rotation_euler = (math.pi/2, 0, 0); bpy.context.view_layer.update()
    P = [o.matrix_world @ Vector(c) for c in o.bound_box]; o.location = (-(min(p.x for p in P)+max(p.x for p in P))/2, 0, -(min(p.z for p in P)+max(p.z for p in P))/2)
    fuse([o], .014, 5)
NAMES = ('eye', 'headphones', 'bubble', 'dumbbell', 'camera', 'doc', 'bolt', 'gear', 'chart', 'coin', 'lock', 'wave')
VIEW = {'headphones': (.35,-.12), 'dumbbell': (.5,-.5), 'eye': (.22,-.24), 'bubble': (.2,-.3), 'logo': (.1,-.16), 'text': (.1,-.2), 'coin': (.2,-.45)}

def area(loc, sx, sy, power, col=(1,1,1), seen=True):
    l = bpy.data.lights.new('a', 'AREA'); l.shape = 'RECTANGLE'; l.size = sx; l.size_y = sy; l.energy = power; l.color = col
    o = bpy.data.objects.new('a', l); o.location = loc; o.rotation_euler = (Vector((0,0,0))-Vector(loc)).to_track_quat('-Z','Y').to_euler(); o.visible_transmission = seen; S.collection.objects.link(o)
def stage():
    w = bpy.data.worlds.new('w'); S.world = w; w.use_nodes = True; n = w.node_tree; bg = n.nodes['Background']
    tc = n.nodes.new('ShaderNodeTexCoord'); sep = n.nodes.new('ShaderNodeSeparateXYZ'); ramp = n.nodes.new('ShaderNodeValToRGB'); mr = n.nodes.new('ShaderNodeMapRange')
    mr.inputs[1].default_value = -.34; mr.inputs[2].default_value = .34; mr.interpolation_type = 'SMOOTHERSTEP'
    n.links.new(tc.outputs['Generated'], sep.inputs[0]); n.links.new(sep.outputs['Z'], mr.inputs[0]); n.links.new(mr.outputs[0], ramp.inputs[0]); n.links.new(ramp.outputs[0], bg.inputs[0])
    e = ramp.color_ramp.elements; e[0].color = (*[d*.5 for d in DEEP],1); e[1].color = (*[.25*c+.75*l for c, l in zip(C, LIGHT)],1); m = e.new(.5); m.color = (*[c*.8 for c in C],1); bg.inputs[1].default_value = 1.05
    if finish == 'glass':
        area((-3.6,-2.2,2.6), .7, 4.5, 260); area((3.8,-1.6,1.2), .6, 4.5, 210); area((0,-2.5,4.6), 4.5, .9, 260); area((0,3.6,1.2), 3.5, 3, 420, LIGHT, False)
        area((-2.6,2.6,2.6), .5, 5, 300, LIGHT); area((2.4,2.8,-2.2), .5, 5, 220, LIGHT)
    else:                                       # one big soft light above, a weak fill, and a bright edge from behind
        bg.inputs[1].default_value = .32
        area((-2.2,-3.4,4.2), 3.2, 3.2, 330); area((3.8,-3,.4), 2, 3, 70); area((3,2.8,2.4), .8, 4, 420, LIGHT); area((-3,2.8,.6), .8, 4, 260, LIGHT)
    c = bpy.data.cameras.new('c'); c.lens = 85; o = bpy.data.objects.new('c', c); o.location = (0,-7.2,.3); o.rotation_euler = (Vector((0,0,0))-o.location).to_track_quat('-Z','Y').to_euler(); S.collection.objects.link(o); S.camera = o

if extra: exec(compile(Path(extra).read_text(), extra, 'exec'))
Path(out).mkdir(parents=True, exist_ok=True)
for spec in names:
    name, *args = spec.split(':'); C = lin(colour); LIGHT = mix(C, (1, 1, 1), .42); DEEP = tuple(x * .3 for x in C)
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    globals()[name](*args); rx, rz = VIEW.get(name, (.2, -.3)); bpy.context.view_layer.update()
    e = bpy.data.objects.new('e', None); S.collection.objects.link(e)
    for o in [o for o in S.objects if o.parent is None and o is not e]: o.parent = e
    e.rotation_euler = (-rx*.4, 0, rz); stage()
    S.render.engine = 'CYCLES'; S.cycles.samples = samples; S.cycles.use_denoising = True; S.cycles.max_bounces = 14; S.cycles.transmission_bounces = 12; S.cycles.caustics_refractive = False; S.cycles.caustics_reflective = False
    S.render.film_transparent = True; S.render.resolution_x = S.render.resolution_y = size; S.view_settings.view_transform = 'Khronos PBR Neutral'; S.view_settings.exposure = .1
    S.render.image_settings.file_format = 'PNG'; S.render.image_settings.color_mode = 'RGBA'
    label = {'logo': lambda: 'logo-' + Path(args[0]).stem, 'text': lambda: 'text-' + ''.join(c if c.isalnum() else {'¢': 'c', '$': 'usd', '%': 'pct', '+': 'plus'}.get(c, '-') for c in args[0]).lower()}.get(name, lambda: name)()
    S.render.filepath = str(Path(out).resolve() / f'{label}-{finish}-{colour.lstrip("#").lower()}.png'); bpy.ops.render.render(write_still=True)
