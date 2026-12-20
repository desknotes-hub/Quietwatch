#!/usr/bin/env python3
"""The watcher, d-series: folds cut into the geometry, and light that crosses them.

Why the change from c-series:
  - the cloth sim gave a flat grey box. With a single pinned row and no wind it just fell straight and
    smoothed itself out. Folds are now built into the cape as angular displacement that grows toward the
    hem and drifts in phase as it falls, so the ribs curve instead of running dead vertical.
  - the c-series key light was behind him, so every surface facing the camera was flat unlit grey. The
    key is now a raking light that crosses the cloak from the left, nearly parallel to the surface, which
    is the only way a fold shows up as a value change instead of a stroke.
  - the hood opening is almond shaped, narrow at the jaw and at the brow, and the whole hood leans back
    6 degrees so the peak droops behind the shoulders instead of standing up like a helmet.
  - eyes are small, unequal and set deep in the well, with a compositor glow so they read as embers.

    LD_LIBRARY_PATH=/home/agent/3dlibs/usr/lib/x86_64-linux-gnu \
      /home/agent/.venv-3d/bin/python tools/rogue3d_cloth.py d1
"""
import math
import os
import sys
import time

import bpy
import bmesh
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "renders")
os.makedirs(OUT, exist_ok=True)

TAG = sys.argv[1] if len(sys.argv) > 1 else "d1"
RES = tuple(int(x) for x in os.environ.get("RES", "760,980").split(","))
SAMPLES = int(os.environ.get("SAMPLES", 96))
FOG = 0.021
EYE_POWER = 3.6
TAU = math.tau


def smooth(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def loft(rings, segments=64, close_top=False, skip=None):
    """rings: (z, rx, ry, oy). skip: fn(z, deg_from_front) -> True to drop the face."""
    bm = bmesh.new()
    grid = []
    for (z, rx, ry, oy) in rings:
        row = []
        for j in range(segments):
            a = TAU * j / segments
            row.append(bm.verts.new((rx * math.cos(a), ry * math.sin(a) + oy, z)))
        grid.append(row)
    bm.verts.ensure_lookup_table()
    for i in range(len(grid) - 1):
        for j in range(segments):
            j2 = (j + 1) % segments
            if skip:
                zc = 0.5 * (rings[i][0] + rings[i + 1][0])
                a_mid = TAU * (j + 0.5) / segments
                deg = math.degrees((a_mid + math.pi) % TAU - math.pi)
                if skip(zc, abs(deg + 90.0)):
                    continue
            bm.faces.new((grid[i][j], grid[i][j2], grid[i + 1][j2], grid[i + 1][j]))
    if close_top:
        bm.faces.new(tuple(reversed(grid[-1])))
    return bm, grid


def fabric(name, base=(0.0035, 0.0042, 0.0060, 1), sheen=0.6, rough=0.92, bump=0.55, scale=64, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = base
    b.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = spec
    if "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Roughness"].default_value = 0.55
    tex = n.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = 8
    tex.inputs["Roughness"].default_value = 0.68
    bmp = n.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump
    m.node_tree.links.new(tex.outputs["Fac"], bmp.inputs["Height"])
    m.node_tree.links.new(bmp.outputs["Normal"], b.inputs["Normal"])
    return m


def add(name, bm, mat, subdiv=2, thick=0.018):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    if thick:
        s = ob.modifiers.new("solid", "SOLIDIFY")
        s.thickness = thick
        s.offset = 0.0
    if subdiv:
        sub = ob.modifiers.new("sub", "SUBSURF")
        sub.levels = subdiv
        sub.render_levels = subdiv
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def capsule(name, mat, p0, p1, r0, r1, segs=20):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r0, radius2=r1, depth=1.0)
    ob = add(name, bm, mat, subdiv=1, thick=0)
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    ob.location = v0 + d * 0.5
    ob.scale = (1, 1, d.length)
    ob.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    return ob


def cape(rings, segments, folds=9.0, amp=0.075, hem=0.09, skip=None, twist=2.2):
    """A loft whose radius is modulated by angle, so the folds are geometry with real shadow in them."""
    bm, grid = loft(rings, segments=segments, skip=skip)
    z_top = rings[0][0]
    z_bot = rings[-1][0]
    for v in bm.verts:
        t = clamp((z_top - v.co.z) / (z_top - z_bot))
        a = math.atan2(v.co.y, v.co.x)
        # folds deepen as they fall, and their phase drifts so the ribs curve
        k = 1.0 + (0.010 + amp * t ** 1.25) * math.sin(folds * a + twist * t * t)
        k += (0.006 + amp * 0.38 * t ** 1.4) * math.sin(5.0 * a - 2.6 * t + 0.7)
        v.co.x *= k
        v.co.y *= k
        if t > 0.55:  # uneven hem: sag and swing
            w = clamp((t - 0.55) / 0.45) ** 2
            v.co.z -= w * hem * (0.55 + 0.45 * math.sin(2.6 * a + 0.9))
            v.co.x += w * 0.035 * math.sin(1.9 * a + 2.1)
    return bm, grid


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = RES
    sc.view_settings.view_transform = "Filmic"
    sc.view_settings.look = "Medium High Contrast"
    sc.view_settings.exposure = -0.45
    sc.frame_start, sc.frame_end = 1, 1

    cloak_mat = fabric("cloak", bump=0.8, scale=120)
    tunic_mat = fabric("tunic", base=(0.0022, 0.0027, 0.0036, 1), sheen=0.25, bump=0.5, scale=110)
    hood_mat = fabric("hood", base=(0.0060, 0.0072, 0.0105, 1), sheen=0.38, rough=0.96, bump=1.0, scale=170)
    # the inside of the cowl: distance from the face centre drives the cloth to near black
    nt = hood_mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sub = nt.nodes.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = (0.0, -0.270, 1.460)
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.150
    mr.inputs["From Max"].default_value = 0.320
    mr.inputs["To Min"].default_value = 1.0
    mr.inputs["To Max"].default_value = 0.0
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.inputs[6].default_value = (0.0060, 0.0072, 0.0105, 1)
    mix.inputs[7].default_value = (0.0002, 0.0003, 0.0005, 1)
    nt.links.new(tc.outputs["Object"], sub.inputs[0])
    nt.links.new(sub.outputs["Vector"], ln.inputs[0])
    nt.links.new(ln.outputs["Value"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    void_mat = fabric("void", base=(0.0004, 0.0005, 0.0008, 1), sheen=0.0, rough=1.0, bump=0.0, spec=0.0)
    # pure diffuse black: no specular lobe at all, so the lining cannot catch a highlight
    liner_mat = bpy.data.materials.new("liner")
    liner_mat.use_nodes = True
    _nt = liner_mat.node_tree
    for _n in list(_nt.nodes):
        if _n.type != "OUTPUT_MATERIAL":
            _nt.nodes.remove(_n)
    _d = _nt.nodes.new("ShaderNodeBsdfDiffuse")
    _d.inputs["Color"].default_value = (0.0002, 0.00025, 0.00035, 1)
    _nt.links.new(_d.outputs["BSDF"], _nt.nodes["Material Output"].inputs["Surface"])

    # ---------------- body under the cloth
    bm, _ = loft([
        (0.00, 0.50, 0.30, 0.0),
        (0.45, 0.49, 0.29, 0.0),
        (0.80, 0.49, 0.30, 0.0),
        (1.02, 0.51, 0.31, 0.0),
        (1.16, 0.55, 0.33, 0.0),
        (1.28, 0.47, 0.29, 0.0),
        (1.36, 0.34, 0.23, 0.0),
        (1.44, 0.17, 0.16, 0.0),
    ], segments=48)
    add("torso", bm, tunic_mat, subdiv=2, thick=0)

    for i, x in enumerate((-0.375, 0.375)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=0.132)
        sh = add(f"sh{i}", bm, tunic_mat, subdiv=1, thick=0)
        sh.location = (x, 0.0, 1.21)
        sh.scale = (1.0, 0.95, 0.88)

    for sx in (-1, 1):
        capsule(f"up{sx}", tunic_mat, (sx * 0.41, 0, 1.24), (sx * 0.48, 0.04, 0.96), 0.13, 0.108)
        capsule(f"fo{sx}", tunic_mat, (sx * 0.48, 0.04, 0.96), (sx * 0.51, 0.10, 0.62), 0.108, 0.092)

    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.120, radius2=0.110, depth=0.16)
    neck = add("neck", bm, tunic_mat, subdiv=1, thick=0)
    neck.location = (0, 0.02, 1.40)

    # ---------------- the coat, open at the front, folds falling from the chest
    coat_rings = []
    steps = 26
    for i in range(steps):
        t = i / (steps - 1)
        z = 1.30 - t * 1.38
        r = 0.520 + 0.48 * t ** 0.80
        coat_rings.append((z, r, r * 0.72, 0.0))
    bm, _ = cape(coat_rings, 112, folds=9.0, amp=0.130, hem=0.090,
                 skip=lambda z, d: z > 0.72 and d < 20.0 + 14.0 * clamp((1.26 - z) / 0.5), twist=2.4)
    add("coat", bm, cloak_mat, subdiv=2, thick=0.020)

    # ---------------- one garment: the cowl runs from the shoulders up over the head
    hood_rings = [
        (0.26, 1.150, 0.760, 0.05),
        (0.46, 1.000, 0.680, 0.05),
        (0.64, 0.860, 0.610, 0.04),
        (0.80, 0.744, 0.548, 0.035),
        (0.94, 0.660, 0.505, 0.030),
        (1.06, 0.586, 0.465, 0.025),
        (1.16, 0.520, 0.432, 0.020),
        (1.23, 0.452, 0.408, 0.014),
        (1.32, 0.396, 0.386, 0.012),
        (1.44, 0.344, 0.352, 0.024),
        (1.52, 0.312, 0.326, 0.050),
        (1.60, 0.272, 0.288, 0.090),
        (1.67, 0.206, 0.224, 0.140),
        (1.72, 0.134, 0.154, 0.190),
        (1.75, 0.050, 0.072, 0.230),
    ]
    bm, grid = loft(hood_rings, segments=112,
                    skip=lambda z, d: ((d / 15.5) ** 2 + ((z - 1.462) / 0.126) ** 2) < 1.0)
    for v in bm.verts:
        a = math.atan2(v.co.y, v.co.x)
        # t = 0 at the cowl hem, 1 at the crown
        t = clamp((v.co.z - 0.26) / 1.52)
        # folds live on the shoulders and fade out over the brow
        w = clamp((1.28 - v.co.z) / 0.56)
        k = 1.0 + (0.072 * w + 0.024) * math.sin(8.0 * a + 1.1 + 2.4 * (1.0 - t)) * (0.30 + 0.70 * w)
        k += 0.030 * w * math.sin(13.0 * a - 0.6)
        k += 0.014 * math.sin(4.0 * a + 0.4) * (0.30 + 0.70 * (1.0 - t))
        wt = smooth(1.50, 1.74, v.co.z)
        v.co.z += 0.018 * wt
        v.co.y += 0.055 * wt
        v.co.x += 0.012 * wt
        # square the cheek section off rather than letting it bulge
        cheek = clamp((v.co.z - 1.28) / 0.30) * (1.0 - clamp((v.co.z - 1.58) / 0.22))
        v.co.x *= k * (1.0 - 0.09 * cheek - 0.20 * wt)
        v.co.y *= k * 1.02
        peak = clamp((v.co.z - 1.56) / 0.22) ** 2 * clamp((0.25 - v.co.y) / 0.55)
        v.co.z += 0.085 * peak
        v.co.y -= 0.045 * peak
        if w > 0.05:
            # the hem sags between the shoulders, heavier at the back
            v.co.z -= 0.130 * w ** 2.4 * (0.45 + 0.55 * math.sin(1.9 * a + 0.9))
        # the face sits inside the cowl, not on it: pull the cloth back into a shallow dish
        deg = abs(math.degrees((a + math.pi) % TAU - math.pi) + 90.0)
        wz = smooth(1.29, 1.37, v.co.z) * (1.0 - smooth(1.58, 1.70, v.co.z))
        wa = 1.0 - smooth(22.0, 46.0, deg)
        dish = wz * wa
        if dish > 0.0:
            v.co.y += 0.092 * dish
            v.co.x *= 1.0 - 0.10 * dish
            v.co.z += 0.010 * dish * (1.0 if v.co.z > 1.47 else -1.0)
    hood = add("hood", bm, hood_mat, subdiv=2, thick=0.030)
    # the inside of the cowl is its own, near-black surface: the shell the solidify builds
    hood.data.materials.append(liner_mat)
    for md in hood.modifiers:
        if md.type == "SOLIDIFY":
            md.material_offset = 1
            md.material_offset_rim = 1
    bev = hood.modifiers.new("bev", "BEVEL")
    bev.width = 0.014
    bev.segments = 3

    # the cowl's rolled edge: a tube swept round the opening. it gives the hood a lip to
    # sit under, which is the thing a smooth dome can never do.
    def hood_front_y(x, z):
        rx, ry, oy = 0.0, 0.0, 0.0
        for i in range(len(hood_rings) - 1):
            z0, x0, y0, o0 = hood_rings[i]
            z1, x1, y1, o1 = hood_rings[i + 1]
            if z0 <= z <= z1:
                f = (z - z0) / (z1 - z0)
                rx, ry, oy = x0 + f * (x1 - x0), y0 + f * (y1 - y0), o0 + f * (o1 - o0)
                break
        if rx == 0.0:
            rx, ry, oy = hood_rings[-1][1], hood_rings[-1][2], hood_rings[-1][3]
        k = max(0.0, 1.0 - (x / rx) ** 2)
        return -ry * math.sqrt(k) + oy

    bm = bmesh.new()
    N, M = 72, 12
    roll_r = 0.0235
    zc, ax, az = 1.452, 0.118, 0.262
    rings = []
    for i in range(N):
        t = TAU * i / N
        wob = 1.0 + 0.045 * math.sin(3.0 * t + 0.7) + 0.028 * math.sin(5.0 * t - 1.1)
        az_t = az * (0.86 if math.sin(t) > 0 else 1.06)
        # the brow comes to a point: narrow the top of the opening and let it dip
        brow = max(0.0, math.sin(t)) ** 1.5
        cx = ax * wob * math.cos(t) * (1.0 - 0.60 * brow)
        cz = az_t * wob * math.sin(t) * (1.0 - 0.14 * brow) - 0.038 * brow
        cz -= 0.030 * brow * math.cos(t)
        pz = zc + cz
        rr = roll_r * (0.52 + 0.70 * (0.5 - 0.5 * math.sin(t)))
        # sit the roll on the hood surface, a hair proud of it, and let it follow the curve
        py = hood_front_y(cx, pz) - 0.012 - 0.095 * max(0.0, math.sin(t)) ** 1.5
        radial = Vector((ax * math.cos(t), 0.0, az * math.sin(t)))
        if radial.length < 1e-6:
            radial = Vector((1, 0, 0))
        radial.normalize()
        depth = Vector((0, 1, 0))
        ring = []
        for j in range(M):
            ph = TAU * j / M
            off = radial * (rr * math.cos(ph)) + depth * (rr * math.sin(ph) * 1.30)
            ring.append(bm.verts.new((cx + off.x, py + off.y, pz + off.z)))
        rings.append(ring)
    for i in range(N):
        r0, r1 = rings[i], rings[(i + 1) % N]
        for j in range(M):
            j2 = (j + 1) % M
            bm.faces.new((r0[j], r0[j2], r1[j2], r1[j]))
    roll = add("cowl_edge", bm, hood_mat, subdiv=1, thick=0)
    for p_ in roll.data.polygons:
        p_.use_smooth = True

    # the dark behind the opening
    # a dark lining that follows the cowl just inside it: covers the opening, never exits it
    lin_rings = [(z, rx * 0.88, ry * 0.88, oy) for (z, rx, ry, oy) in hood_rings if z >= 0.90]
    bm, _ = loft(lin_rings, segments=64, close_top=True)
    add("lining", bm, liner_mat, subdiv=1, thick=0)

    # ---------------- eyes: small, uneven, deep
    eye_mat = bpy.data.materials.new("eye")
    eye_mat.use_nodes = True
    nt = eye_mat.node_tree
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.50, 0.26, 1)
    em.inputs["Strength"].default_value = EYE_POWER
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    for (x, y, z, r) in ((-0.036, -0.318, 1.456, 0.0076), (0.034, -0.322, 1.463, 0.0067)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=(x, y, z))
        bpy.context.object.scale = (1.45, 0.7, 0.52)
        bpy.context.object.rotation_euler = (0, math.radians(15.0 if x < 0 else -15.0), 0)
        bpy.context.object.data.materials.append(eye_mat)
        bpy.ops.object.shade_smooth()

    # ---------------- light
    def area(loc, target, power, color, size):
        d = bpy.data.lights.new("L", "AREA")
        d.energy = power
        d.color = color
        d.size = size
        o = bpy.data.objects.new("L", d)
        sc.collection.objects.link(o)
        o.location = loc
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

    # raking key: from his left, low and far round, so it crosses the cloak rather than facing it
    area((-3.9, 0.2, 2.9), (-0.10, 0.30, 1.15),
         68.0, (0.62, 0.76, 1.0), 1.0)
    # cold rim from behind his right: the moon doing the silhouette
    area((4.3, 2.7, 3.0), (0.15, 0.10, 1.20),
         600.0, (0.50, 0.68, 1.0), 2.0)
    # a whisper of sky from above-front, just enough to keep the hood crown from going flat
    area((0.4, -3.2, 4.4), (0.0, 0.0, 1.10),
         4.0, (0.58, 0.70, 0.92), 4.0)

    # ---------------- fog
    fm = bpy.data.materials.new("fog")
    fm.use_nodes = True
    nt = fm.node_tree
    keep = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL").name
    for n in list(nt.nodes):
        if n.name != keep:
            nt.nodes.remove(n)
    out = nt.nodes[keep]
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = FOG
    vol.inputs["Anisotropy"].default_value = 0.45
    vol.inputs["Color"].default_value = (0.52, 0.64, 0.78, 1)
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    bpy.ops.mesh.primitive_cube_add(size=18, location=(0, 0, 2.0))
    fogbox = bpy.context.object
    fogbox.data.materials.append(fm)
    # no fog inside the cowl: a sphere cut out of the volume keeps the opening actually black
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.62, location=(0, -0.05, 1.46))
    cutter = bpy.context.object
    boolm = fogbox.modifiers.new("cut", "BOOLEAN")
    boolm.operation = "DIFFERENCE"
    boolm.object = cutter
    bpy.context.view_layer.objects.active = fogbox
    bpy.ops.object.modifier_apply(modifier="cut")
    bpy.data.objects.remove(cutter, do_unlink=True)

    # ---------------- camera: waist up, off centre, hem below frame
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 315
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    cam.location = (0.0, -7.2, 1.47)
    cam.rotation_euler = (math.radians(89.0), 0, 0)
    sc.camera = cam

    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.003, 0.006, 0.011, 1)
    sc.world = world

    # ---------------- glow on the eyes only
    comp = bpy.data.node_groups.new("comp", "CompositorNodeTree")
    sc.compositing_node_group = comp
    cnt = comp
    cnt.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    rl = cnt.nodes.new("CompositorNodeRLayers")
    gl = cnt.nodes.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Fog Glow"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = 1.1
    gl.inputs["Size"].default_value = 0.6
    gl.inputs["Strength"].default_value = 0.45
    try:
        cp = cnt.nodes.new("CompositorNodeComposite")
        sink = cp.inputs["Image"]
    except RuntimeError:
        go = cnt.nodes.new("NodeGroupOutput")
        sink = go.inputs[0]
    cnt.links.new(rl.outputs["Image"], gl.inputs["Image"])
    cnt.links.new(gl.outputs["Image"], sink)

    sc.render.filepath = os.path.join(OUT, f"watcher-{TAG}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {sc.render.filepath} in {time.time()-t:.1f}s")


if __name__ == "__main__":
    main()
