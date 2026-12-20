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
RES = (760, 980)
SAMPLES = 96
FOG = 0.014
EYE_POWER = 4.0
TAU = math.tau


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


def fabric(name, base=(0.006, 0.007, 0.010, 1), sheen=0.6, rough=0.92, bump=0.55, scale=64):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = base
    b.inputs["Roughness"].default_value = rough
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
    sc.frame_start, sc.frame_end = 1, 1

    cloak_mat = fabric("cloak")
    tunic_mat = fabric("tunic", base=(0.013, 0.016, 0.021, 1), sheen=0.4, bump=0.2, scale=70)
    hood_mat = fabric("hood", base=(0.011, 0.013, 0.018, 1), sheen=0.8, bump=0.4)
    void_mat = fabric("void", base=(0.0004, 0.0005, 0.0008, 1), sheen=0.0, rough=1.0, bump=0.0)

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
        z = 1.34 - t * 1.42
        r = 0.60 + 0.44 * t ** 0.85
        coat_rings.append((z, r, r * 0.72, 0.0))
    bm, _ = cape(coat_rings, 96, folds=7.0, amp=0.115, hem=0.085,
                 skip=lambda z, d: z > 0.55 and d < 26.0 + 16.0 * clamp((1.34 - z) / 0.8), twist=2.4)
    add("coat", bm, cloak_mat, subdiv=2, thick=0.020)

    # ---------------- the cowl fallen on the shoulders: a low collar, folds spilling over the seam
    bun_rings = []
    for i in range(18):
        t = i / 17
        z = 1.00 + t * 0.28
        r = 0.510 - 0.245 * t ** 1.4
        bun_rings.append((z, r, r * 0.84, 0.015))
    bm, _ = cape(bun_rings, 96, folds=8.0, amp=0.042, hem=0.0, twist=-1.2)
    for v in bm.verts:
        t = clamp((v.co.z - 1.00) / 0.28)
        a = math.atan2(v.co.y, v.co.x)
        # sag towards the back and the sides, lift at the throat
        v.co.z -= 0.115 * (1.0 - t) ** 1.5 * (0.7 + 0.3 * math.sin(2.4 * a + 1.2))
        v.co.y *= 1.0 + 0.18 * (1.0 - t)
    add("bunch", bm, hood_mat, subdiv=2, thick=0.024)

    # ---------------- hood: closed shell, leaning back, its front band turned to shadow
    hood_rings = [
        (1.20, 0.375, 0.385, 0.00),
        (1.32, 0.370, 0.380, 0.01),
        (1.43, 0.352, 0.362, 0.02),
        (1.53, 0.322, 0.336, 0.04),
        (1.62, 0.282, 0.298, 0.07),
        (1.70, 0.220, 0.238, 0.11),
        (1.76, 0.145, 0.160, 0.15),
        (1.80, 0.052, 0.070, 0.18),
    ]
    bm, grid = loft(hood_rings, segments=96)
    for v in bm.verts:
        a = math.atan2(v.co.y, v.co.x)
        t = clamp((v.co.z - 1.20) / 0.60)
        k = 1.0 + 0.024 * math.sin(5.0 * a + 1.4) * (0.35 + 0.65 * t)
        k += 0.012 * math.sin(9.0 * a - 0.8) * t
        v.co.x *= k
        v.co.y *= k
    hood = add("hood", bm, hood_mat, subdiv=2, thick=0.030)
    bev = hood.modifiers.new("bev", "BEVEL")
    bev.width = 0.014
    bev.segments = 3

    # the shadowed face: a black surface laid on the cowl front, scaled a hair out from it
    def hood_rad(z):
        for i in range(len(hood_rings) - 1):
            z0, x0, y0, o0 = hood_rings[i]
            z1, x1, y1, o1 = hood_rings[i + 1]
            if z0 <= z <= z1:
                f = (z - z0) / (z1 - z0)
                return x0 + f * (x1 - x0), y0 + f * (y1 - y0), o0 + f * (o1 - o0)
        return hood_rings[-1][1], hood_rings[-1][2], hood_rings[-1][3]

    bm = bmesh.new()
    nu, nv = 20, 26
    rows = []
    for i in range(nu + 1):
        u = i / nu
        z = 1.300 + u * 0.330
        rx, ry, oy = hood_rad(z)
        # the mask tapers at brow and jaw like an opening would
        half = math.radians(34.0 * math.sin(math.pi * (0.18 + 0.82 * u)) ** 0.5)
        row = []
        for j in range(nv + 1):
            a = -math.pi / 2 - half + (2 * half) * j / nv
            k = 1.145
            row.append(bm.verts.new((rx * k * math.cos(a), ry * k * math.sin(a) + oy, z)))
        rows.append(row)
    for i in range(nu):
        for j in range(nv):
            bm.faces.new((rows[i][j], rows[i][j + 1], rows[i + 1][j + 1], rows[i + 1][j]))
    add("mask", bm, void_mat, subdiv=1, thick=0)

    # ---------------- eyes: small, uneven, deep
    eye_mat = bpy.data.materials.new("eye")
    eye_mat.use_nodes = True
    nt = eye_mat.node_tree
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.50, 0.26, 1)
    em.inputs["Strength"].default_value = EYE_POWER
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    for (x, y, z, r) in ((-0.048, -0.396, 1.496, 0.0110), (0.046, -0.402, 1.503, 0.0098)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=(x, y, z))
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
    area((-2.8, -2.2, 2.1), (-0.10, 0.30, 0.85),
         190.0, (0.66, 0.78, 1.0), 0.7)
    # cold rim from behind his right: the moon doing the silhouette
    area((3.4, 3.6, 3.2), (0.15, 0.10, 1.20),
         760.0, (0.55, 0.72, 1.0), 3.0)
    # a whisper of sky from above-front, just enough to keep the hood crown from going flat
    area((0.4, -3.2, 4.4), (0.0, 0.0, 1.10),
         14.0, (0.60, 0.72, 0.92), 4.0)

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
    bpy.context.object.data.materials.append(fm)

    # ---------------- camera: waist up, off centre, hem below frame
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 122
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    cam.location = (0.26, -7.8, 1.12)
    cam.rotation_euler = (math.radians(90), 0, 0)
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
