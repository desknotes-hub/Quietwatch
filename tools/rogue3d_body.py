#!/usr/bin/env python3
"""The watcher, modelled rather than approximated.

v1 and v2 of this pipeline were a cone and a dome, which is why they looked like a bell with eyes.
This builds a body: a lofted torso from hips to neck, shoulder masses, arms with elbows, a neck, and a
hood lofted as a cowl with a real opening cut in the front and the rim pulled forward over the brow.
The cloak is a lofted skirt with drape folds pressed into it, and one red stitch of an idea: the cloak
is open at the front, so the chest reads.

Every garment surface carries a woven bump, so the rim light breaks across it.

    LD_LIBRARY_PATH=/home/agent/3dlibs/usr/lib/x86_64-linux-gnu \
      /home/agent/.venv-3d/bin/python tools/rogue3d_body.py b1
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

TAG = sys.argv[1] if len(sys.argv) > 1 else "b1"
RES = (760, 980)
SAMPLES = 72
FOG = 0.017
EYE_POWER = 16.0
KEY_POWER = 380.0
FILL_POWER = 26.0

TAU = math.tau


# ------------------------------------------------------------------ geometry helpers
def loft(rings, segments=48, close_top=False, close_bottom=False, skip_front=None):
    """rings: [(z, rx, ry, oy)]. skip_front: (z_lo, z_hi, half_angle_deg) removes faces on the
    front of the garment, which is how a cloak opens and how a hood gets a face."""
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
            zc = 0.5 * (rings[i][0] + rings[i + 1][0])
            a_mid = TAU * (j + 0.5) / segments
            if skip_front:
                z_lo, z_hi, half = skip_front
                deg = math.degrees((a_mid + math.pi) % TAU - math.pi)
                # the front of the figure is -y, which is angle -90 degrees
                if z_lo <= zc <= z_hi and abs(deg + 90.0) < half:
                    continue
            if abs(a_mid - (-math.pi / 2)) < 1e-6:
                pass
            bm.faces.new((grid[i][j], grid[i][j2], grid[i + 1][j2], grid[i + 1][j]))
    if close_top:
        bm.faces.new(tuple(reversed(grid[-1])))
    if close_bottom:
        bm.faces.new(grid[0])
    return bm


def drape(bm, folds=9, amp=0.020, phase=0.0, oy=0.0):
    """Press vertical folds into a lofted garment. Cloth hangs in folds; a smooth loft looks like
    pottery. Each vertex is pushed in or out on a sine of its angle, modulated by height."""
    for v in bm.verts:
        a = math.atan2(v.co.y - oy, v.co.x)
        k = 1.0 + amp * math.sin(folds * a + phase) * (1.0 + 0.35 * math.sin(v.co.z * 7.0))
        v.co.x *= k
        v.co.y = (v.co.y - oy) * k + oy


def fabric(name, base=(0.011, 0.013, 0.017, 1), sheen=0.55, rough=0.88, bump=0.30, scale=52):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n = m.node_tree.nodes
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = base
    b.inputs["Roughness"].default_value = rough
    if "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = sheen
        b.inputs["Sheen Roughness"].default_value = 0.45
    tex = n.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = scale
    tex.inputs["Detail"].default_value = 8
    tex.inputs["Roughness"].default_value = 0.7
    bmp = n.new("ShaderNodeBump")
    bmp.inputs["Strength"].default_value = bump
    m.node_tree.links.new(tex.outputs["Fac"], bmp.inputs["Height"])
    m.node_tree.links.new(bmp.outputs["Normal"], b.inputs["Normal"])
    return m


def add(name, bm, mat, subdiv=2, thick=0.018, smooth=True):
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
    if smooth:
        for p in ob.data.polygons:
            p.use_smooth = True
    return ob


def add_capsule(name, mat, p0, p1, r0, r1, segs=20):
    """A limb segment. Cheap, and it reads as an arm inside a sleeve at this distance."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r0, radius2=r1, depth=1.0)
    ob = add(name, bm, mat, subdiv=1, thick=0)
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    ob.location = v0 + d * 0.5
    ob.scale = (1, 1, d.length)
    rot = d.to_track_quat("Z", "Y").to_euler()
    ob.rotation_euler = rot
    return ob


# ------------------------------------------------------------------ scene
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

    cloak_mat = fabric("cloak")
    tunic_mat = fabric("tunic", base=(0.016, 0.019, 0.024, 1), sheen=0.4, bump=0.2, scale=70)
    hood_mat = fabric("hood", base=(0.013, 0.015, 0.020, 1), sheen=0.7, bump=0.4)
    void_mat = fabric("void", base=(0.0008, 0.0009, 0.0012, 1), sheen=0.0, rough=1.0, bump=0.0)

    # torso: hips to neck. The bottom is cropped by the frame, so it never needs to close.
    torso_rings = [
        (0.10, 0.60, 0.34, 0.0),
        (0.40, 0.57, 0.33, 0.0),
        (0.70, 0.55, 0.32, 0.0),
        (0.95, 0.56, 0.33, 0.0),
        (1.12, 0.58, 0.34, 0.0),
        (1.24, 0.52, 0.31, 0.0),
        (1.33, 0.43, 0.27, 0.0),
        (1.40, 0.24, 0.19, 0.0),
        (1.44, 0.15, 0.15, 0.0),
    ]
    bm = loft(torso_rings, segments=48)
    drape(bm, folds=6, amp=0.012)
    add("torso", bm, tunic_mat, subdiv=2, thick=0)

    # shoulders
    for i, x in enumerate((-0.44, 0.44)):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=0.155)
        ob = add(f"shoulder{i}", bm, tunic_mat, subdiv=1, thick=0)
        ob.location = (x, 0.0, 1.29)
        ob.scale = (1.0, 0.95, 0.92)

    # arms: upper, fore, and a hand. Slight bend at the elbow.
    for side, sx in ((-1, -1), (1, 1)):
        add_capsule(f"up{side}", cloak_mat, (sx * 0.40, 0.0, 1.26), (sx * 0.47, 0.03, 0.98), 0.125, 0.105)
        add_capsule(f"fore{side}", cloak_mat, (sx * 0.47, 0.03, 0.98), (sx * 0.50, 0.09, 0.64), 0.105, 0.09)
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=12, radius=0.10)
        hand = add(f"hand{side}", bm, cloak_mat, subdiv=1, thick=0)
        hand.location = (sx * 0.50, 0.10, 0.56)
        hand.scale = (1.0, 1.25, 1.35)

    # neck
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.125, radius2=0.115, depth=0.16)
    neck = add("neck", bm, tunic_mat, subdiv=1, thick=0)
    neck.location = (0, 0.01, 1.47)

    # inside the hood: a black well, not a head. a lit sphere in there read as a face-shaped patch
    bm = loft([(1.36, 0.20, 0.20, 0.05), (1.50, 0.22, 0.22, 0.06),
               (1.64, 0.20, 0.20, 0.06), (1.74, 0.12, 0.12, 0.06)],
              segments=32, close_top=True)
    add("well", bm, void_mat, subdiv=1, thick=0)

    # hood: a cowl lofted from the shoulders to a point, front cut away for the face
    hood_rings = [
        (1.30, 0.40, 0.42, 0.0),
        (1.38, 0.40, 0.42, 0.0),
        (1.48, 0.37, 0.39, 0.0),
        (1.58, 0.33, 0.35, 0.01),
        (1.68, 0.29, 0.31, 0.02),
        (1.77, 0.22, 0.24, 0.03),
        (1.84, 0.13, 0.15, 0.04),
        (1.88, 0.04, 0.05, 0.05),
    ]
    bm = loft(hood_rings, segments=56, skip_front=(1.40, 1.80, 34))
    drape(bm, folds=8, amp=0.026)
    add("hood", bm, hood_mat, subdiv=2, thick=0.016)

    # the cloak: open at the front, folding as it falls
    cloak_rings = [
        (1.34, 0.44, 0.32, 0.0),
        (1.22, 0.46, 0.34, 0.0),
        (1.02, 0.50, 0.37, 0.0),
        (0.78, 0.56, 0.41, 0.0),
        (0.52, 0.63, 0.46, 0.0),
        (0.28, 0.71, 0.52, 0.0),
        (0.06, 0.78, 0.58, 0.0),
    ]
    bm = loft(cloak_rings, segments=64, skip_front=(-1.0, 1.36, 46))
    drape(bm, folds=11, amp=0.055)
    add("cloak", bm, cloak_mat, subdiv=2, thick=0.02)

    # eyes
    eye_mat = bpy.data.materials.new("eye")
    eye_mat.use_nodes = True
    nt = eye_mat.node_tree
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (1.0, 0.55, 0.32, 1)
    em.inputs["Strength"].default_value = EYE_POWER
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    for i, x in enumerate((-0.062, 0.062)):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.022, location=(x, -0.205, 1.600 + i * 0.003))
        e = bpy.context.object
        e.data.materials.append(eye_mat)
        bpy.ops.object.shade_smooth()

    # ---- light
    def area(loc, rot, power, color, size=3.0):
        d = bpy.data.lights.new("L", "AREA")
        d.energy = power
        d.color = color
        d.size = size
        o = bpy.data.objects.new("L", d)
        sc.collection.objects.link(o)
        o.location = loc
        o.rotation_euler = rot

    area((3.4, 3.0, 3.4), (math.radians(-52), math.radians(38), math.radians(28)),
         KEY_POWER, (0.62, 0.76, 1.0), 4.0)
    area((-2.4, -1.6, 0.95), (math.radians(-108), math.radians(-30), 0),
         FILL_POWER, (1.0, 0.55, 0.34), 2.4)
    area((1.1, 4.2, 1.9), (math.radians(-120), math.radians(12), 0),
         220.0, (0.70, 0.82, 1.0), 2.0)

    # ---- fog
    fm = bpy.data.materials.new("fog")
    fm.use_nodes = True
    nt = fm.node_tree
    keep = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL").name
    for n in list(nt.nodes):
        if n.name != keep:
            nt.nodes.remove(n)
    # re-fetch: removing nodes invalidates python references into the collection
    out = nt.nodes[keep]
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = FOG
    vol.inputs["Anisotropy"].default_value = 0.45
    vol.inputs["Color"].default_value = (0.55, 0.66, 0.78, 1)
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    bpy.ops.mesh.primitive_cube_add(size=16, location=(0, 0, 2.0))
    bpy.context.object.data.materials.append(fm)

    # ---- camera
    cam_d = bpy.data.cameras.new("cam")
    cam_d.lens = 100
    cam = bpy.data.objects.new("cam", cam_d)
    sc.collection.objects.link(cam)
    cam.location = (0.55, -7.6, 1.40)
    cam.rotation_euler = (math.radians(90), 0, 0)
    sc.camera = cam

    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.007, 0.012, 1)
    sc.world = world

    sc.render.filepath = os.path.join(OUT, f"watcher-{TAG}.png")
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"rendered {sc.render.filepath} in {time.time()-t:.1f}s")


if __name__ == "__main__":
    main()
